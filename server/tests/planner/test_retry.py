"""Planejador (T-023): regra de equilíbrio furada volta ao LLM com o erro, e a 2ª passa."""

from collections.abc import Callable
from typing import Any

from coach.catalog import Catalog
from coach.domain.plan import example_plan
from coach.planner.planner import plan
from coach.profile.model import AthleteProfile


def test_balance_violation_is_retried_and_second_answer_wins(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("viola_joelho_quadril", "valido")
    result = plan(perfil, catalogo, llm=spy)
    assert result.ok is True
    assert result.plan == example_plan()
    assert result.attempts == 2
    assert len(result.calls) == 2
    assert [violation.code for violation in result.violations[0]] == ["regra.joelho_quadril"]
    assert result.violations[1] == []


def test_second_prompt_carries_the_violation_message(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("viola_joelho_quadril", "valido")
    result = plan(perfil, catalogo, llm=spy)
    assert len(result.violations) >= 2
    message = result.violations[0][0].message
    assert message not in spy.texts(0)
    assert message in spy.texts(1)
