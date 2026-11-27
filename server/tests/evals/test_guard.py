"""A guarda do eval do planejador (T-027): rede só quando é explícito.

O script de avaliação chama o LLM real e gasta crédito — desde o T-188 o
planner de produção é o Claude (API da Anthropic), com a Z.ai na reserva. Sem
``COACH_TESTES_REDE=1`` e sem as chaves que o YAML de aliases pede — no
ambiente ou no ``.env`` da raiz — ele explica e sai, sem planejar nada.
"""

from __future__ import annotations

import os
import runpy
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "evals" / "planner_eval.py"


def _repo_com_yaml(tmp_path: Path) -> Path:
    """Repo fictício com o YAML de aliases padrão (a guarda lê dele a chave, T-136)."""
    config = tmp_path / "config"
    config.mkdir()
    (config / "litellm.yaml").write_text(
        "model_list:\n"
        "  - model_name: planner\n"
        "    litellm_params:\n"
        "      model: ficticio/planner-padrao\n"
        "      api_base: https://exemplo.invalid/v1\n"
        "      api_key: os.environ/ZAI_API_KEY\n",
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture
def modulo() -> dict[str, Any]:
    # run_path devolve uma CÓPIA do namespace: monkeypatch nela não chega ao
    # script. O __globals__ das funções é o namespace vivo da execução.
    namespace = runpy.run_path(str(SCRIPT))
    return namespace["main"].__globals__


def _plano_ok(modulo: dict[str, Any]) -> Any:
    return modulo["PlanningOutcome"](
        index=1,
        ok=True,
        attempts=1,
        violations=[[]],
        tokens_input=10,
        tokens_output=5,
        cost_usd=None,
        model="modelo-ficticio",
        latency_s=1.0,
        copied_example_uuids=[],
    )


def _proibir_planejamento(modulo: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """Faz o teste falhar se o script chegar a planejar."""

    def proibido(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("o script não devia chamar o LLM com a guarda fechada")

    monkeypatch.setitem(modulo, "run_round", proibido)


def test_sem_coach_testes_rede_explica_e_nao_planeja(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setitem(modulo, "REPO", _repo_com_yaml(tmp_path))
    monkeypatch.delenv("COACH_TESTES_REDE", raising=False)
    monkeypatch.delenv("ZAI_API_KEY", raising=False)
    _proibir_planejamento(modulo, monkeypatch)

    codigo = modulo["main"](["--n", "1"])

    assert codigo != 0
    saida = capsys.readouterr().out
    assert "COACH_TESTES_REDE=1" in saida
    assert "ZAI_API_KEY" in saida


def test_com_rede_mas_sem_chave_explica_e_nao_planeja(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setitem(modulo, "REPO", _repo_com_yaml(tmp_path))  # repo sem .env
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.delenv("ZAI_API_KEY", raising=False)
    _proibir_planejamento(modulo, monkeypatch)

    codigo = modulo["main"](["--n", "1"])

    assert codigo != 0
    saida = capsys.readouterr().out
    assert "ZAI_API_KEY" in saida
    assert ".env" in saida


def test_com_rede_e_chave_no_ambiente_planeja(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setitem(modulo, "REPO", _repo_com_yaml(tmp_path))
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ZAI_API_KEY", "chave-ficticia")
    chamadas: list[int] = []

    def run_round_falsa(n: int, **kwargs: Any) -> list[Any]:
        chamadas.append(n)
        return [_plano_ok(modulo)]

    monkeypatch.setitem(modulo, "run_round", run_round_falsa)

    codigo = modulo["main"](["--n", "1"], out_dir=tmp_path)

    assert codigo == 0
    assert chamadas == [1], "com a guarda aberta, o script roda a avaliação"


def test_main_promove_chave_do_env_file_sobre_ambiente_vazio(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """``ZAI_API_KEY`` vazia no ambiente não pode vencer a chave do ``.env``.

    A guarda abre com a chave do arquivo, mas a rodada inteira viraria falha de
    autenticação se a promoção mantivesse a string vazia (retorno do revisor,
    exigência 2). ``run_round`` interceptada: nada de rede aqui.
    """
    monkeypatch.setitem(modulo, "REPO", _repo_com_yaml(tmp_path))
    (tmp_path / ".env").write_text("ZAI_API_KEY=chave-do-arquivo\n", encoding="utf-8")
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ZAI_API_KEY", "")
    chave_efetiva: dict[str, str | None] = {}

    def run_round_falsa(n: int, **kwargs: Any) -> list[Any]:
        chave_efetiva["valor"] = os.environ.get("ZAI_API_KEY")
        return [_plano_ok(modulo)]

    monkeypatch.setitem(modulo, "run_round", run_round_falsa)

    codigo = modulo["main"](["--n", "1"], out_dir=tmp_path)

    assert codigo == 0
    assert chave_efetiva["valor"] == "chave-do-arquivo"


def test_main_mantem_chave_do_ambiente_sobre_a_do_env_file(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Guarda: chave não vazia no ambiente tem precedência sobre a do ``.env``."""
    monkeypatch.setitem(modulo, "REPO", _repo_com_yaml(tmp_path))
    (tmp_path / ".env").write_text("ZAI_API_KEY=chave-do-arquivo\n", encoding="utf-8")
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ZAI_API_KEY", "chave-do-ambiente")
    chave_efetiva: dict[str, str | None] = {}

    def run_round_falsa(n: int, **kwargs: Any) -> list[Any]:
        chave_efetiva["valor"] = os.environ.get("ZAI_API_KEY")
        return [_plano_ok(modulo)]

    monkeypatch.setitem(modulo, "run_round", run_round_falsa)

    codigo = modulo["main"](["--n", "1"], out_dir=tmp_path)

    assert codigo == 0
    assert chave_efetiva["valor"] == "chave-do-ambiente"


def test_check_guard_aceita_chave_do_env_file_da_raiz(
    modulo: dict[str, Any], tmp_path: Path
) -> None:
    repo = _repo_com_yaml(tmp_path)
    (tmp_path / ".env").write_text("ZAI_API_KEY=chave-do-arquivo\n", encoding="utf-8")

    aviso = modulo["check_guard"]({"COACH_TESTES_REDE": "1"}, repo)

    assert aviso is None, "chave no .env da raiz também abre a guarda"


def test_check_guard_sem_rede_devolve_explicacao(modulo: dict[str, Any], tmp_path: Path) -> None:
    repo = _repo_com_yaml(tmp_path)
    (tmp_path / ".env").write_text("ZAI_API_KEY=chave-do-arquivo\n", encoding="utf-8")

    aviso = modulo["check_guard"]({}, repo)

    assert aviso is not None
    assert "COACH_TESTES_REDE=1" in aviso


def test_guard_exige_as_chaves_de_toda_a_cadeia_de_reserva(
    modulo: dict[str, Any], tmp_path: Path
) -> None:
    """T-188: a guarda exige as chaves dos dois elos da cadeia, não só a do primeiro.

    Nasce verde e deve continuar verde: a guarda já lê a cadeia inteira
    (T-136); o YAML de produção do T-188 (Claude no planner, GLM na reserva)
    é o primeiro que pede duas chaves. Guarda de documentação: o README diz
    as duas.
    """
    config = tmp_path / "config"
    config.mkdir()
    (config / "litellm.yaml").write_text(
        "model_list:\n"
        "  - model_name: planner\n"
        "    litellm_params:\n"
        "      model: ficticio/planner-padrao\n"
        "      api_base: https://exemplo.invalid/v1\n"
        "      api_key: os.environ/ANTHROPIC_API_KEY\n"
        "    fallbacks:\n"
        "      - planner-fallback\n"
        "  - model_name: planner-fallback\n"
        "    litellm_params:\n"
        "      model: ficticio/reserva\n"
        "      api_base: https://exemplo.invalid/v2\n"
        "      api_key: os.environ/ZAI_API_KEY\n",
        encoding="utf-8",
    )

    aviso = modulo["check_guard"](
        {"COACH_TESTES_REDE": "1", "ANTHROPIC_API_KEY": "chave-ficticia"}, tmp_path
    )

    assert aviso is not None, "sem a chave da reserva a guarda não abre"
    assert "ZAI_API_KEY" in aviso
    assert "ANTHROPIC_API_KEY" not in aviso  # só a chave que falta aparece


def test_readme_explica_como_rodar_a_guarda_e_o_custo() -> None:
    """Guarda de documentação: o README nasce com o comando, a guarda e o custo."""
    texto = (ROOT / "evals" / "README.md").read_text(encoding="utf-8")

    assert "uv run python evals/planner_eval.py" in texto
    assert "COACH_TESTES_REDE=1" in texto
    assert "ZAI_API_KEY" in texto
    assert "tokens" in texto.lower()
    assert "resultados" in texto
