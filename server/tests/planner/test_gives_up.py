"""Planejador (T-023): 3 respostas inválidas — desiste, mantém o plano anterior e avisa."""

from collections.abc import Callable
from typing import Any

from coach.catalog import Catalog
from coach.domain.plan import MesocyclePlan, example_plan
from coach.planner.planner import MAX_ATTEMPTS, plan
from coach.profile.model import AthleteProfile

INVALIDAS = ("viola_joelho_quadril", "lixo", "viola_joelho_quadril")


def _previous() -> MesocyclePlan:
    return example_plan().model_copy(update={"progression_weeks": 4})


def test_three_attempts_in_total() -> None:
    assert MAX_ATTEMPTS == 3


def test_three_invalid_answers_keep_previous_plan_untouched(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    previous = _previous()
    snapshot = previous.model_dump()
    spy = llm(*INVALIDAS)
    result = plan(perfil, catalogo, previous, llm=spy)
    assert result.ok is False
    assert result.plan is previous
    assert previous.model_dump() == snapshot
    assert result.attempts == 3
    assert len(result.calls) == 3
    assert len(spy.calls) == 3


def test_violations_of_each_attempt_are_kept(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    result = plan(perfil, catalogo, _previous(), llm=llm(*INVALIDAS))
    codes = [[violation.code for violation in attempt] for attempt in result.violations]
    assert codes == [["regra.joelho_quadril"], ["schema.json_invalido"], ["regra.joelho_quadril"]]


def test_each_retry_prompt_carries_the_errors_of_the_attempt_before(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm(*INVALIDAS)
    result = plan(perfil, catalogo, _previous(), llm=spy)
    assert len(result.violations) >= 2
    balance_message = result.violations[0][0].message
    schema_message = result.violations[1][0].message
    assert balance_message in spy.texts(1)
    assert schema_message in spy.texts(2)
    assert balance_message not in spy.texts(2)


def test_giving_up_warns_in_portuguese(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    result = plan(perfil, catalogo, _previous(), llm=llm(*INVALIDAS))
    assert result.warning is not None
    assert "3 tentativas" in result.warning
    assert "plano anterior" in result.warning


def test_giving_up_without_previous_plan_returns_no_plan(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    result = plan(perfil, catalogo, llm=llm(*INVALIDAS))
    assert result.ok is False
    assert result.plan is None
    assert result.warning is not None
