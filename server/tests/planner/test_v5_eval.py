"""O avaliador do planejador na medida do v5 (T-073), sem rede.

O perfil fictício passa a ter 5 dias por semana (o plano de 3 dias escondeu o corte
de 16 mil tokens, T-069); a rodada escolhe a versão do prompt e pode levar o progresso
fictício de 3 semanas (um exercício estagnado e uma sessão sempre na versão curta);
cada planejamento registra a justificativa e o bloco de força para a contagem à mão.
Quem roda de verdade é o ``COACH_TESTES_REDE=1``; aqui o ``plan`` é um dublê.
"""

from __future__ import annotations

import json
import runpy
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from coach.catalog import Catalog, load_catalog
from coach.domain.plan import example_plan
from coach.llm.client import LlmClient
from coach.llm.records import LlmCallRecord
from coach.planner.planner import PlanResult
from coach.progress import NO_HISTORY_TEXT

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
CATALOG_MINI = ROOT / "tests" / "fixtures" / "catalog_mini.yaml"
TIMEZONE = ZoneInfo("America/Sao_Paulo")


@pytest.fixture
def module() -> dict[str, Any]:
    namespace = runpy.run_path(str(SCRIPT))
    return namespace["main"].__globals__


@pytest.fixture
def mini_catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


def _result(plan_: Any = None, *, version: str = "v5") -> PlanResult:
    call = LlmCallRecord(
        alias="planner",
        model="modelo-ficticio",
        ok=True,
        latency_s=1.0,
        tokens_input=100,
        tokens_output=50,
        cost_usd=0.001,
        text="{}",
        finished_at=datetime(2026, 11, 12, 20, 0, tzinfo=TIMEZONE),
    )
    return PlanResult(
        plan=plan_,
        ok=plan_ is not None,
        attempts=1,
        violations=[[]],
        prompt_version=version,
        alias="planner",
        model="modelo-ficticio",
        calls=[call],
    )


def _spy(seen: dict[str, Any], result: PlanResult) -> Any:
    def fake_plan(profile: Any, catalog: Any, previous: Any = None, **kwargs: Any) -> PlanResult:
        seen["profile"] = profile
        seen["kwargs"] = kwargs
        return result

    return fake_plan


def test_the_fictional_profile_trains_five_days_a_week(module: dict[str, Any]) -> None:
    profile = module["AthleteProfile"].model_validate(module["EXAMPLE_PROFILE"])
    assert profile.treinos_por_semana == 5


def test_the_fictional_progress_has_a_stagnated_exercise_and_a_session_always_short(
    module: dict[str, Any],
) -> None:
    text = module["fictional_progress_text"]()
    assert text != NO_HISTORY_TEXT
    assert "estagnado" in text
    assert text.count("versão curta") >= 3  # a mesma sessão, curta, nas 3 semanas
    assert "volta 3" in text


def test_the_fictional_progress_names_only_real_catalog_exercises(
    module: dict[str, Any],
) -> None:
    catalog = load_catalog(ROOT / "catalog" / "exercises.yaml")
    names = {entry.name for entry in catalog}
    stagnated = module["FICTIONAL_STAGNATED_EXERCISE"]
    assert stagnated in names
    assert f"{stagnated}:" in module["fictional_progress_text"]()


def test_a_default_round_calls_plan_exactly_as_before(
    module: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setitem(module, "plan", _spy(seen, _result()))
    module["run_round"](1, llm=object())
    assert seen["kwargs"] == {"llm": seen["kwargs"]["llm"]}  # nada de kwargs novos


def test_the_round_asks_the_planner_for_the_chosen_prompt_version_and_progress(
    module: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setitem(module, "plan", _spy(seen, _result()))
    module["run_round"](1, llm=object(), prompt_version="v5", progress="texto do progresso")
    assert seen["kwargs"]["prompt_version"] == "v5"
    assert seen["kwargs"]["progress"] == "texto do progresso"


def test_each_planning_records_the_rationale_and_the_strength_block(
    module: dict[str, Any], monkeypatch: pytest.MonkeyPatch, mini_catalog: Catalog
) -> None:
    monkeypatch.setitem(module, "plan", _spy({}, _result(example_plan())))
    [outcome] = module["run_round"](1, llm=object(), catalog=mini_catalog)
    assert outcome.rationale == example_plan().rationale
    assert outcome.strength_block, "o bloco de força do exemplo não é vazio"
    assert all("–" in item for item in outcome.strength_block)  # «Nome (3–6)»


def test_a_grip_limited_exercise_in_the_strength_block_is_counted(
    module: dict[str, Any],
) -> None:
    outcome = module["PlanningOutcome"](
        index=1,
        ok=True,
        attempts=1,
        violations=[[]],
        tokens_input=1,
        tokens_output=1,
        cost_usd=None,
        model="m",
        latency_s=1.0,
        copied_example_uuids=[],
        strength_block=["Agachamento taça com halter (3–6)", "Supino reto com barra (3–6)"],
    )
    clean = module["PlanningOutcome"](
        index=2,
        ok=True,
        attempts=1,
        violations=[[]],
        tokens_input=1,
        tokens_output=1,
        cost_usd=None,
        model="m",
        latency_s=1.0,
        copied_example_uuids=[],
        strength_block=["Agachamento taça com halter (8–12)"],
    )
    assert module["summarize"]([outcome, clean]).grip_limited_in_strength == 1


def test_a_grip_limited_exercise_counts_for_any_range_inside_3_to_6(module: dict[str, Any]) -> None:
    """O bloco de força aceito traz faixas como 4–6: a faixa de 3–6 é o intervalo, não o texto."""
    inside = module["PlanningOutcome"](
        index=1,
        ok=True,
        attempts=1,
        violations=[[]],
        tokens_input=1,
        tokens_output=1,
        cost_usd=None,
        model="m",
        latency_s=1.0,
        copied_example_uuids=[],
        strength_block=["Agachamento taça com halter (4–6)"],
    )
    assert module["summarize"]([inside]).grip_limited_in_strength == 1


def test_main_passes_the_options_to_the_round_and_marks_version_and_progress(
    module: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: dict[str, Any] = {}

    def fake_run_round(n: int, **kwargs: Any) -> list[Any]:
        captured["n"] = n
        captured.update(kwargs)
        return [
            module["PlanningOutcome"](
                index=1,
                ok=True,
                attempts=1,
                violations=[[]],
                tokens_input=10,
                tokens_output=20,
                cost_usd=None,
                model="m",
                latency_s=1.0,
                copied_example_uuids=[],
            )
        ]

    monkeypatch.setitem(module, "REPO", _repo_com_yaml(tmp_path))
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ZAI_API_KEY", "chave-ficticia")
    monkeypatch.setitem(module, "run_round", fake_run_round)

    code = module["main"](
        ["--n", "1", "--versao", "v5", "--progresso-ficticio"], out_dir=tmp_path
    )

    assert code == 0
    assert captured["prompt_version"] == "v5"
    assert captured["progress"] == module["fictional_progress_text"]()
    data = json.loads(next(tmp_path.glob("*.json")).read_text(encoding="utf-8"))
    assert data["prompt_version"] == "v5"
    assert data["progresso"] == "fictício de 3 semanas"
    assert "`v5`" in next(tmp_path.glob("*.md")).read_text(encoding="utf-8")


def test_main_without_options_keeps_the_calls_of_before(
    module: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: dict[str, Any] = {}

    def fake_run_round(n: int, **kwargs: Any) -> list[Any]:
        captured["n"] = n
        captured.update(kwargs)
        return []

    monkeypatch.setitem(module, "REPO", _repo_com_yaml(tmp_path))
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ZAI_API_KEY", "chave-ficticia")
    monkeypatch.setitem(module, "run_round", fake_run_round)
    with pytest.raises(ValueError):  # sem planejamentos, o resumo recusa — não importa aqui
        module["main"](["--n", "1"], out_dir=tmp_path)
    assert captured["n"] == 1
    assert captured["no_blocking"] is False
    assert captured["minutes"] == 50
    assert isinstance(captured["llm"], LlmClient)
