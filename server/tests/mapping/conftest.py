"""Fixtures do mapeamento: o plano de exemplo do T-014 e um mapa UUID → id local determinístico."""

from datetime import date
from uuid import UUID

import pytest

from coach.domain.plan import MesocyclePlan, example_plan

EXAMPLE_START = date(2026, 11, 9)
"""Segunda-feira: o golden começa numa segunda, como o exemplo (seg, qua, sex)."""

FIRST_LOCAL_ID = 101


@pytest.fixture
def plan() -> MesocyclePlan:
    """O plano de exemplo do T-014 (3 dias, 5 semanas de progressão)."""
    return example_plan()


@pytest.fixture
def exercise_ids(plan: MesocyclePlan) -> dict[UUID, int]:
    """UUID → id local, a partir de 101: os exercícios do plano na ordem da primeira aparição, e
    depois as alternativas, também na ordem da primeira aparição (125 em diante no exemplo)."""
    ids: dict[UUID, int] = {}
    for day in plan.days:
        for exercise in day.exercises:
            ids.setdefault(exercise.exercise_id, FIRST_LOCAL_ID + len(ids))
    for day in plan.days:
        for exercise in day.exercises:
            for alternative in exercise.alternatives:
                ids.setdefault(alternative, FIRST_LOCAL_ID + len(ids))
    return ids


@pytest.fixture
def start() -> date:
    return EXAMPLE_START
