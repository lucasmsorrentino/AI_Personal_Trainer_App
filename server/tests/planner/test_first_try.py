"""Planejador (T-023): resposta válida de primeira — 1 tentativa, 1 registro."""

from collections.abc import Callable
from typing import Any

from coach.catalog import Catalog
from coach.domain.plan import MesocyclePlan, example_plan
from coach.planner.planner import USER_MESSAGE, PlanResult, plan
from coach.profile.model import AthleteProfile


def test_valid_first_answer_is_accepted_with_one_attempt_and_one_record(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    result = plan(perfil, catalogo, llm=spy)
    assert isinstance(result, PlanResult)
    assert result.ok is True
    assert result.plan == example_plan()
    assert result.attempts == 1
    assert result.violations == [[]]
    assert len(result.calls) == 1
    assert len(spy.calls) == 1
    assert result.warning is None


def test_result_carries_prompt_version_alias_and_real_model(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    result = plan(perfil, catalogo, llm=llm("valido"))
    assert result.prompt_version == "v10"
    assert result.alias == "planner"
    assert result.model == "zai/glm-5.3"  # o modelo que a resposta gravada diz ter atendido


def test_call_record_mirrors_the_response(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    result = plan(perfil, catalogo, llm=llm("valido"))
    assert len(result.calls) == 1
    record = result.calls[0]
    assert record.alias == "planner"
    assert record.model == "zai/glm-5.3"
    assert record.ok is True
    assert record.error is None
    assert (record.tokens_input, record.tokens_output) == (8803, 5356)
    assert record.text is not None
    assert record.finished_at.tzinfo is not None


def test_calls_alias_planner_with_strict_plan_schema(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy)
    assert len(spy.calls) == 1
    call = spy.calls[0]
    assert call["alias"] == "planner"
    assert call["schema"] == MesocyclePlan.model_json_schema()


def test_first_prompt_has_no_previous_errors(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy)
    sent = spy.texts(0)
    assert "$erros_anteriores" not in sent
    messages = spy.calls[0]["messages"]
    assert [message["role"] for message in messages] == ["system", "user"]
    assert messages[1]["content"] == USER_MESSAGE  # a 1ª tentativa não leva erro nenhum
