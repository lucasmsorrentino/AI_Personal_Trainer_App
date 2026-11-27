"""Perfil fictício do avaliador e a opção ``--sem-bloqueio`` (T-060).

O fictício precisa acompanhar o ``profile.example.yaml`` (a região e o
``bloqueia`` de cada restrição), a rodada padrão bloqueia só o ombro e a opção
``--sem-bloqueio`` roda o mesmo perfil sem nada bloqueado, dizendo no JSON e no
resumo qual perfil rodou. Ninguém chama LLM nem abre rede: ``plan`` é espiã e
``run_round`` é trocada nos testes de ``main``.
"""

from __future__ import annotations

import json
import runpy
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from coach.llm.client import LlmClient
from coach.llm.records import LlmCallRecord
from coach.planner.planner import PlanResult
from coach.profile.loader import load_profile
from coach.validation.catalog_check import blocking_regions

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
EXAMPLE_PROFILE_YAML = ROOT / "profile.example.yaml"
TIMEZONE = ZoneInfo("America/Sao_Paulo")


@pytest.fixture
def module() -> dict[str, Any]:
    """O script carregado como módulo, no mesmo molde dos outros testes de ``evals/``."""
    namespace = runpy.run_path(str(SCRIPT))
    return namespace["main"].__globals__


def test_perfil_ficticio_igual_ao_exemplo_em_regiao_e_bloqueio(
    module: dict[str, Any],
) -> None:
    """O fictício acompanha o ``profile.example.yaml``: mesma região e mesmo
    ``bloqueia`` em cada restrição, para os dois não se separarem de novo."""
    example_profile = load_profile(EXAMPLE_PROFILE_YAML)
    fictional_profile = module["AthleteProfile"].model_validate(
        module["EXAMPLE_PROFILE"]
    )

    assert [(r.regiao, r.bloqueia) for r in fictional_profile.restricoes] == [
        (r.regiao, r.bloqueia) for r in example_profile.restricoes
    ]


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
        finished_at=datetime(2026, 11, 8, 19, 0, tzinfo=TIMEZONE),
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
        seen["catalog"] = catalog
        seen["llm"] = llm
        return result

    return fake_plan


def test_run_round_padrao_bloca_somente_o_ombro(
    module: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem a opção, o joelho (``bloqueia: false`` no exemplo) não bloqueia: só o ombro."""
    seen: dict[str, Any] = {}
    monkeypatch.setitem(module, "plan", _spy_plan(seen, _plan_result([_call()])))

    module["run_round"](1, llm=object())

    assert blocking_regions(seen["profile"].restricoes) == ("ombro",)


def test_run_round_sem_bloqueio_nao_bloca_regiao_nenhuma(
    module: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Com a opção, o mesmo perfil roda com todas as restrições em ``bloqueia=False``.

    E o ``EXAMPLE_PROFILE`` não pode ser mutado pela rodada: depois dela, o
    perfil padrão continua bloqueando só o ombro.
    """
    seen: dict[str, Any] = {}
    monkeypatch.setitem(module, "plan", _spy_plan(seen, _plan_result([_call()])))

    module["run_round"](1, no_blocking=True, llm=object())

    assert blocking_regions(seen["profile"].restricoes) == ()
    default_profile = module["AthleteProfile"].model_validate(module["EXAMPLE_PROFILE"])
    assert blocking_regions(default_profile.restricoes) == ("ombro",)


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


def test_main_marca_o_perfil_padrao_no_json_e_no_resumo(
    module: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    captured = _fake_round(module, monkeypatch, tmp_path)

    assert module["main"](["--n", "1"], out_dir=tmp_path) == 0
    data, summary_md = _read_output(tmp_path)

    assert captured["n"] == 1
    assert captured["no_blocking"] is False
    assert captured["minutes"] == 50, "o padrão roda com bloqueio"
    assert isinstance(captured["llm"], LlmClient), "a main entrega o client do YAML indicado"
    assert data["perfil"] == "fictício"
    assert "Perfil fictício" in summary_md


def test_main_sem_bloqueio_marca_o_perfil_no_json_e_no_resumo(
    module: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    captured = _fake_round(module, monkeypatch, tmp_path)

    assert module["main"](["--sem-bloqueio", "--n", "1"], out_dir=tmp_path) == 0
    data, summary_md = _read_output(tmp_path)

    assert captured["n"] == 1
    assert captured["no_blocking"] is True
    assert captured["minutes"] == 50, "a opção chega à rodada"
    assert isinstance(captured["llm"], LlmClient)
    assert data["perfil"] == "fictício sem bloqueio"
    assert "Perfil fictício sem bloqueio" in summary_md
