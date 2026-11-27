"""Minutos por sessão do perfil fictício do avaliador (T-085).

A medida do T-073 ficou otimista: com 60 minutos por sessão o plano cabe com
folga, e o perfil real treina com 50 — onde ``regra.duracao`` aparece. O padrão
do avaliador passa a ser 50, a opção ``--minutos`` troca na rodada e o relatório
diz os minutos usados. Ninguém chama LLM nem abre rede: ``plan`` é espiã e
``run_round`` é trocada nos testes que passam por ``main``.
"""

from __future__ import annotations

import json
import runpy
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from coach.llm.records import LlmCallRecord
from coach.planner.planner import PlanResult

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
TIMEZONE = ZoneInfo("America/Sao_Paulo")


@pytest.fixture
def module() -> dict[str, Any]:
    """O script carregado como módulo, no mesmo molde dos outros testes de ``evals/``."""
    namespace = runpy.run_path(str(SCRIPT))
    return namespace["main"].__globals__


def _call(text: str = '{"days": []}', **overrides: Any) -> LlmCallRecord:
    values: dict[str, Any] = dict(
        alias="planner",
        model="modelo-ficticio",
        ok=True,
        latency_s=1.0,
        tokens_input=100,
        tokens_output=50,
        cost_usd=0.001,
        text=text,
        finished_at=datetime(2026, 11, 13, 13, 0, tzinfo=TIMEZONE),
    )
    values.update(overrides)
    return LlmCallRecord(**values)


def _plan_result(calls: list[LlmCallRecord], *, ok: bool = True, attempts: int = 1) -> PlanResult:
    return PlanResult(
        plan=None,
        ok=ok,
        attempts=attempts,
        violations=[[]] * attempts,
        prompt_version="v1",
        alias="planner",
        model="modelo-ficticio",
        calls=calls,
    )


def _spy_plan(seen: dict[str, Any], result: PlanResult) -> Any:
    def fake_plan(
        profile: Any, catalog: Any, previous: Any = None, *, llm: Any = None
    ) -> PlanResult:
        seen["profile"] = profile
        return result

    return fake_plan


def _outcome(module: dict[str, Any]) -> Any:
    return module["PlanningOutcome"](
        index=1,
        ok=True,
        attempts=1,
        violations=[[]],
        tokens_input=1000,
        tokens_output=2000,
        cost_usd=None,
        model="modelo-ficticio",
        latency_s=12.5,
        copied_example_uuids=[],
    )


def _fake_round(
    module: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> dict[str, Any]:
    """``main`` com a guarda aberta e ``run_round`` trocada; devolve o pedido a ela."""
    captured: dict[str, Any] = {}

    def fake_run_round(n: int, **kwargs: Any) -> list[Any]:
        captured["n"] = n
        captured.update(kwargs)
        return [_outcome(module)]

    monkeypatch.setitem(module, "REPO", _repo_com_yaml(tmp_path))
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ZAI_API_KEY", "chave-ficticia")
    monkeypatch.setitem(module, "run_round", fake_run_round)
    return captured


def _read_output(tmp_path: Path) -> tuple[dict[str, Any], str]:
    generated = sorted(
        path.name for path in tmp_path.iterdir() if path.name != "config"
    )
    assert len(generated) == 2, "uma rodada gera exatamente o .json e o .md"
    json_path = tmp_path / generated[0]
    md_path = tmp_path / generated[1]
    assert json_path.suffix == ".json"
    assert md_path.suffix == ".md"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return data, md_path.read_text(encoding="utf-8")


def test_default_profile_has_50_minutes(
    module: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem opção, a rodada monta o perfil fictício com 50 minutos por sessão: o do
    perfil real (T-085). Com 60 a medida fica otimista — o plano cabe com folga."""
    seen: dict[str, Any] = {}
    monkeypatch.setitem(module, "plan", _spy_plan(seen, _plan_result([_call()])))

    module["run_round"](1, llm=object())

    assert seen["profile"].minutos_por_sessao == 50


def test_minutes_option_overrides_the_profile(
    module: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """``--minutos 60`` leva 60 ao perfil que a rodada monta."""
    seen: dict[str, Any] = {}
    monkeypatch.setitem(module, "plan", _spy_plan(seen, _plan_result([_call()])))
    # Sem patch de REPO: a rodada usa o catálogo real, como nos testes de run_round;
    # a chave no ambiente mantém a guarda aberta e evita ler o .env da raiz.
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ZAI_API_KEY", "chave-ficticia")

    assert module["main"](["--minutos", "60", "--n", "1"], out_dir=tmp_path) == 0

    assert seen["profile"].minutos_por_sessao == 60, "--minutos troca o perfil da rodada"


def test_minutes_option_rejects_zero_and_negative(
    module: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``--minutos 0`` e ``--minutos -5`` saem com erro de argumento, sem rodar."""

    def proibido(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("argumento inválido não pode chegar à rodada")

    monkeypatch.setitem(module, "REPO", tmp_path)
    monkeypatch.setitem(module, "run_round", proibido)

    for minutes in ("0", "-5"):
        with pytest.raises(SystemExit) as exc:
            module["main"](["--minutos", minutes, "--n", "1"], out_dir=tmp_path)
        err = capsys.readouterr().err
        assert exc.value.code == 2
        assert "--minutos" in err
        assert "esperado um inteiro maior que zero" in err
    assert list(tmp_path.iterdir()) == [], "nada é gravado sem rodada"


def test_report_says_the_minutes(
    module: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """O relatório da rodada (``.json`` e ``.md``) diz os minutos por sessão usados."""
    captured = _fake_round(module, monkeypatch, tmp_path)

    assert module["main"](["--n", "1"], out_dir=tmp_path) == 0
    data, summary_md = _read_output(tmp_path)
    assert captured.get("minutes") == 50, "o padrão de 50 chega à rodada"
    assert data.get("minutos_por_sessao") == 50
    assert "50 minutos por sessão" in summary_md

    for path in tmp_path.iterdir():
        if path.is_dir():
            continue  # arranjo do repo fictício (config/), não é saída da rodada
        path.unlink()

    assert module["main"](["--minutos", "60", "--n", "1"], out_dir=tmp_path) == 0
    data, summary_md = _read_output(tmp_path)
    assert data.get("minutos_por_sessao") == 60
    assert "60 minutos por sessão" in summary_md
