"""O eval usa o arquivo de configuração indicado e a chave que esse arquivo pede (T-136).

A medida do Claude roda com ``--config config/litellm-claude.yaml``: a chave
exigida pela guarda passa a ser a do YAML indicado (``ANTHROPIC_API_KEY``),
não a da Z.ai. Sem a chave certa, o script diz qual falta e não chama a rede.
"""

from __future__ import annotations

import os
import runpy
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "evals" / "planner_eval.py"


@pytest.fixture
def modulo() -> dict[str, Any]:
    # run_path devolve uma CÓPIA do namespace: monkeypatch nela não chega ao
    # script. O __globals__ das funções é o namespace vivo da execução.
    namespace = runpy.run_path(str(SCRIPT))
    return namespace["main"].__globals__


def _yaml_de_medida(tmp_path: Path, *, chave: str = "ANTHROPIC_API_KEY") -> Path:
    """Um YAML de alias para a medida: modelo fictício, chave própria, sem reserva."""
    yaml_medida = tmp_path / "litellm-medida.yaml"
    yaml_medida.write_text(
        "model_list:\n"
        "  - model_name: planner\n"
        "    litellm_params:\n"
        "      model: ficticio/planner-de-medida\n"
        f"      api_base: https://exemplo.invalid/v1\n"
        f"      api_key: os.environ/{chave}\n"
        "      structured_output: output_config\n",
        encoding="utf-8",
    )
    return yaml_medida


def _plano_ok(modulo: dict[str, Any]) -> Any:
    return modulo["PlanningOutcome"](
        index=1,
        ok=True,
        attempts=1,
        violations=[[]],
        tokens_input=10,
        tokens_output=5,
        cost_usd=None,
        model="ficticio/planner-de-medida",
        latency_s=1.0,
        copied_example_uuids=[],
    )


def _trocar_client_e_round(
    modulo: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> dict[str, Any]:
    """Fábrica espiã de LlmClient e run_round falsa; devolve o que foi capturado."""

    capturado: dict[str, Any] = {"configs": [], "respostas": []}

    class FabricaDeClient:
        def __init__(self, config_path: Any = None, **kwargs: Any) -> None:
            capturado["configs"].append(config_path)

    def run_round_falsa(n: int, **kwargs: Any) -> list[Any]:
        capturado["respostas"].append(kwargs)
        return [_plano_ok(modulo)]

    monkeypatch.setitem(modulo, "LlmClient", FabricaDeClient)
    monkeypatch.setitem(modulo, "run_round", run_round_falsa)
    return capturado


def test_the_eval_uses_the_config_file_it_is_given(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    yaml_medida = _yaml_de_medida(tmp_path)
    monkeypatch.setitem(modulo, "REPO", tmp_path)
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-ficticia")
    capturado = _trocar_client_e_round(modulo, monkeypatch)

    codigo = modulo["main"](["--n", "1", "--config", str(yaml_medida)], out_dir=tmp_path)

    assert codigo == 0
    assert capturado["configs"] == [yaml_medida], "o client nasce com o YAML indicado"


def test_a_missing_config_file_stops_the_eval_without_network(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """T-184: ``--config`` que aponta para arquivo que não existe para o eval.

    A guarda de rede está aberta (``COACH_TESTES_REDE=1``) e a chave que o
    YAML indicaria está no ambiente: só o arquivo falta. O eval para com o
    caminho na mensagem e o client nem nasce.
    """
    inexistente = tmp_path / "config" / "nao-existe.yaml"
    monkeypatch.setitem(modulo, "REPO", tmp_path)
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-ficticia")
    capturado = _trocar_client_e_round(modulo, monkeypatch)

    codigo = modulo["main"](["--n", "1", "--config", str(inexistente)], out_dir=tmp_path)

    assert codigo != 0
    saida = capsys.readouterr().out
    assert str(inexistente) in saida, "a mensagem diz o caminho que não existe"
    assert capturado["configs"] == [], "sem arquivo, o client nem nasce"


def test_the_eval_names_the_missing_key_and_does_not_call_the_network(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    yaml_medida = _yaml_de_medida(tmp_path, chave="ANTHROPIC_API_KEY")
    monkeypatch.setitem(modulo, "REPO", tmp_path)  # repo sem .env
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    capturado = _trocar_client_e_round(modulo, monkeypatch)

    def proibido(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a guarda fechada não devia criar client nem rodar a rodada")

    monkeypatch.setitem(modulo, "run_round", proibido)

    codigo = modulo["main"](["--n", "1", "--config", str(yaml_medida)], out_dir=tmp_path)

    assert codigo != 0
    saida = capsys.readouterr().out
    assert "ANTHROPIC_API_KEY" in saida
    assert ".env" in saida
    assert capturado["configs"] == [], "sem a chave, o client nem nasce"


def test_the_eval_promotes_the_key_the_config_asks_for_from_the_env_file(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    yaml_medida = _yaml_de_medida(tmp_path, chave="ANTHROPIC_API_KEY")
    monkeypatch.setitem(modulo, "REPO", tmp_path)
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=chave-do-arquivo\n", encoding="utf-8")
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    chave_efetiva: dict[str, str | None] = {}

    def run_round_falsa(n: int, **kwargs: Any) -> list[Any]:
        chave_efetiva["valor"] = os.environ.get("ANTHROPIC_API_KEY")
        return [_plano_ok(modulo)]

    monkeypatch.setitem(modulo, "run_round", run_round_falsa)

    codigo = modulo["main"](["--n", "1", "--config", str(yaml_medida)], out_dir=tmp_path)

    assert codigo == 0
    assert chave_efetiva["valor"] == "chave-do-arquivo"


def test_the_run_records_the_config_file_it_used(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """T-184: o ``.json`` e o resumo gravam o YAML que a rodada usou.

    O caminho sai relativo à raiz do repo: com ``--config`` relativo, o
    relativo indicado; sem ``--config``, o padrão de produção
    (``config/litellm.yaml``).
    """
    yaml_medida = _yaml_de_medida(tmp_path)
    (tmp_path / "config").mkdir()
    relativo = tmp_path / "config" / "litellm-medida.yaml"
    relativo.write_text(yaml_medida.read_text(encoding="utf-8"), encoding="utf-8")
    padrao = tmp_path / "config" / "litellm.yaml"
    padrao.write_text(yaml_medida.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setitem(modulo, "REPO", tmp_path)
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-ficticia")
    _trocar_client_e_round(modulo, monkeypatch)
    destino = tmp_path / "saida"
    destino.mkdir()

    codigo = modulo["main"](
        ["--n", "1", "--config", "config/litellm-medida.yaml"], out_dir=destino
    )

    assert codigo == 0
    detalhe = next(destino.glob("*.json")).read_text(encoding="utf-8")
    assert '"config": "config/litellm-medida.yaml"' in detalhe
    resumo = next(destino.glob("*.md")).read_text(encoding="utf-8")
    assert "`config/litellm-medida.yaml`" in resumo

    destino_padrao = tmp_path / "saida-padrao"
    destino_padrao.mkdir()

    codigo = modulo["main"](["--n", "1"], out_dir=destino_padrao)

    assert codigo == 0
    detalhe = next(destino_padrao.glob("*.json")).read_text(encoding="utf-8")
    assert '"config": "config/litellm.yaml"' in detalhe
    resumo = next(destino_padrao.glob("*.md")).read_text(encoding="utf-8")
    assert "`config/litellm.yaml`" in resumo


def test_the_summary_says_real_cost_when_the_given_config_has_prices(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """T-136: preço no YAML indicado (rodada Claude) ⇒ o resumo diz custo real."""
    yaml_com_preco = _yaml_de_medida(tmp_path)
    destino = tmp_path / "saida"
    destino.mkdir()
    yaml_com_preco.write_text(
        yaml_com_preco.read_text(encoding="utf-8")
        + "      input_cost_per_token: 0.000004\n"
        + "      output_cost_per_token: 0.00002\n",
        encoding="utf-8",
    )
    monkeypatch.setitem(modulo, "REPO", tmp_path)
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-ficticia")

    def run_round_falsa(n: int, **kwargs: Any) -> list[Any]:
        return [
            modulo["PlanningOutcome"](
                index=1,
                ok=True,
                attempts=1,
                violations=[[]],
                tokens_input=65_000,
                tokens_output=25_000,
                cost_usd=0.76,
                model="ficticio/planner-de-medida",
                latency_s=1.0,
                copied_example_uuids=[],
            )
        ]

    monkeypatch.setitem(modulo, "run_round", run_round_falsa)

    codigo = modulo["main"](["--n", "1", "--config", str(yaml_com_preco)], out_dir=destino)

    assert codigo == 0
    resumo = next(destino.glob("*.md")).read_text(encoding="utf-8")
    assert "custo real" in resumo
    assert "plano Z.ai" not in resumo
    detalhe = next(destino.glob("*.json")).read_text(encoding="utf-8")
    assert '"modelos"' in detalhe
    assert '"cost_usd": 0.76' in detalhe
    assert '"tokens_input": 65000' in detalhe
    assert '"tokens_output": 25000' in detalhe
