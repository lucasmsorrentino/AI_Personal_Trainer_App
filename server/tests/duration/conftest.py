"""Fábricas do medidor de duração (T-172): plano, sessões e checks com horas à mão.

O oráculo é de papel: as contas vêm do próprio cenário, feitas à mão. Os
ids numéricos do wger são inventados (o catálogo mini já é fictício); as
horas usam o fuso do projeto, ``America/Sao_Paulo``.
"""

from __future__ import annotations

from datetime import date, datetime, time
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest

from coach.catalog import Catalog, load_catalog
from coach.domain.plan import DayPlan, ExercisePrescription, MesocyclePlan
from coach.domain.vocab import Block, Laterality, Side, Weekday, WorkoutVersion
from coach.wger.models import WorkoutLog, WorkoutSession
from tests.progress.conftest import (
    CATALOG_MINI,
    PLANK,
    PLANK_ID,
    ROUTINE_ID,
    SQUAT,
    SQUAT_ID,
)

TZ = ZoneInfo("America/Sao_Paulo")

#: UUIDs do catálogo mini que os testes prescrevem.
MOBILITY = UUID("60ae88f3-581a-40cc-aa41-da7cf52cab1a")  # Mobilidade de tornozelo à parede
BULGARIAN = UUID("a3f53507-f032-406d-a75f-e1b06a31901e")  # Agachamento búlgaro com halteres

MOBILITY_ID, BULGARIAN_ID = 411, 433

#: Mapa id local do wger → UUID do catálogo (o inverso de exercise_ids_by_uuid()).
WGER_IDS: dict[int, UUID] = {
    SQUAT_ID: SQUAT,
    MOBILITY_ID: MOBILITY,
    BULGARIAN_ID: BULGARIAN,
    PLANK_ID: PLANK,
}

#: O dia de treino do wger que vale como segunda-feira na rotina da fixture.
DAY_SEGUNDA = 19

#: O dia de treino do wger que vale como quarta-feira na rotina da fixture.
DAY_QUARTA = 21


@pytest.fixture
def catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


def prescription(
    catalog: Catalog,
    exercise_id: UUID,
    *,
    block: Block = Block.STRENGTH,
    version: WorkoutVersion = WorkoutVersion.FULL,
    sets: int = 3,
    range_min: int = 8,
    range_max: int = 12,
    rest_seconds: int = 90,
) -> ExercisePrescription:
    """Prescrição mínima válida, com bloco, versão e descanso sob controle."""
    entry = catalog.get(exercise_id)
    return ExercisePrescription(
        exercise_id=exercise_id,
        block=block,
        pattern=entry.pattern,
        laterality=entry.laterality,
        starting_side=Side.BOTH if entry.laterality == Laterality.BILATERAL else Side.LEFT,
        method=entry.allowed_methods[0],
        unit=entry.unit,
        sets=sets,
        range_min=range_min,
        range_max=range_max,
        target_rir=2,
        rest_seconds=rest_seconds,
        superset_group="",
        notes="",
        version=version,
    )


def day(weekday: Weekday, *exercises: ExercisePrescription) -> DayPlan:
    return DayPlan(weekday=weekday, exercises=exercises)


def plan(*days: DayPlan, weeks: int = 5) -> MesocyclePlan:
    return MesocyclePlan(progression_weeks=weeks, days=days, rationale="plano de teste")


def at(a_date: date, hour: int = 19, minute: int = 0, second: int = 0) -> datetime:
    return datetime.combine(a_date, time(hour, minute, second), tzinfo=TZ)


def workout(day_id: int, start: datetime, end: datetime | None) -> WorkoutSession:
    """Sessão com início e fim explícitos; ``end=None`` é a sessão sem fim."""
    return WorkoutSession(
        id=uuid4(),
        routine=ROUTINE_ID,
        day=day_id,
        datetime_start=start,
        datetime_end=end,
        impression="3",
        notes="",
    )


def check(
    a_workout: WorkoutSession,
    wger_exercise_id: int,
    when: datetime,
    *,
    slot_entry: int = 25,
) -> WorkoutLog:
    """Um check: a série registrada na hora em que foi marcada."""
    return WorkoutLog(
        id=uuid4(),
        date=when,
        session=a_workout.id,
        exercise=wger_exercise_id,
        routine=ROUTINE_ID,
        slot_entry=slot_entry,
        iteration=1,
        repetitions_unit=1,
        weight_unit=1,
    )
