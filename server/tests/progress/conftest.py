"""Fábricas do resumo de progresso (T-071): plano, sessões e logs falsos.

Os ids numéricos do wger são inventados (o catálogo mini já é fictício); as
datas usam o fuso do projeto, ``America/Sao_Paulo``. Os casos de serviço e de
CLI carregam as fixtures reais do T-008 quando a forma importa.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest

from coach.catalog import Catalog, load_catalog
from coach.domain.plan import DayPlan, ExercisePrescription, MesocyclePlan
from coach.domain.vocab import Block, Laterality, Side, Weekday, WorkoutVersion
from coach.wger.models import WorkoutLog, WorkoutSession

REPO = Path(__file__).resolve().parents[2]
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"
TZ = ZoneInfo("America/Sao_Paulo")

ROUTINE_ID = 7

#: UUIDs do catálogo mini que os testes prescrevem.
SQUAT = UUID("ba481fe3-f2f7-4165-979f-c7d6bddd3c61")  # Agachamento livre com barra
DEADLIFT = UUID("c38c6191-de07-4038-a12c-89ac7736b0c3")  # Terra romeno com barra
BENCH = UUID("3717d144-7815-4a97-9a56-956fb889c996")  # Supino reto com barra
PULLUP = UUID("16a40257-71f2-400e-a414-34b5f0346328")  # Barra fixa pronada
PLANK = UUID("b43d6239-db1e-42e2-9506-70af449fa356")  # Prancha frontal (segundos)
DEADBUG = UUID("d4db2355-4c99-4d80-a179-6aeced7c7fed")  # Dead bug (fora do plano)

#: ids locais do wger para cada exercício de teste.
SQUAT_ID, DEADLIFT_ID, BENCH_ID, PULLUP_ID, PLANK_ID, DEADBUG_ID = 615, 627, 687, 689, 458, 701

#: Mapa id local do wger → UUID do catálogo (o inverso de exercise_ids_by_uuid()).
WGER_IDS = {
    SQUAT_ID: SQUAT,
    DEADLIFT_ID: DEADLIFT,
    BENCH_ID: BENCH,
    PULLUP_ID: PULLUP,
    PLANK_ID: PLANK,
    DEADBUG_ID: DEADBUG,
}

#: Dias do wger da rotina começando numa segunda: 19 = segunda, 21 = quarta,
#: 23 = sexta; 25 e 27 servem de terça e quinta nas sequências de 4 e 5 treinos.
DAY_SEG, DAY_QUA, DAY_SEX = 19, 21, 23
DAY_TER, DAY_QUI = 25, 27


@pytest.fixture
def catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


def prescription(
    catalog: Catalog,
    exercise_id: UUID,
    *,
    version: WorkoutVersion = WorkoutVersion.FULL,
    sets: int = 3,
    range_min: int = 8,
    range_max: int = 12,
    target_rir: int = 2,
) -> ExercisePrescription:
    """Prescrição mínima válida, com padrão e lateralidade vindos do catálogo."""
    entry = catalog.get(exercise_id)
    return ExercisePrescription(
        exercise_id=exercise_id,
        block=Block.STRENGTH,
        pattern=entry.pattern,
        laterality=entry.laterality,
        starting_side=Side.BOTH if entry.laterality == Laterality.BILATERAL else Side.LEFT,
        method=entry.allowed_methods[0],
        unit=entry.unit,
        sets=sets,
        range_min=range_min,
        range_max=range_max,
        target_rir=target_rir,
        rest_seconds=90,
        superset_group="",
        notes="",
        version=version,
    )


def day(weekday: Weekday, *exercises: ExercisePrescription) -> DayPlan:
    return DayPlan(weekday=weekday, exercises=exercises)


def plan(*days: DayPlan, weeks: int = 5) -> MesocyclePlan:
    return MesocyclePlan(progression_weeks=weeks, days=days, rationale="plano de teste")


def at(a_date: date, hour: int = 19) -> datetime:
    return datetime.combine(a_date, time(hour, 0), tzinfo=TZ)


def session(
    day_id: int,
    start: datetime,
    *,
    impression: str = "3",
    notes: str = "",
) -> WorkoutSession:
    return WorkoutSession(
        id=uuid4(),
        routine=ROUTINE_ID,
        day=day_id,
        datetime_start=start,
        datetime_end=start + timedelta(hours=1),
        impression=impression,
        notes=notes,
    )


def log(
    session_id: UUID,
    wger_exercise_id: int,
    *,
    when: datetime,
    reps: int | str | None = None,
    rir: int | str | None = None,
    weight: int | str | None = None,
    weight_text: str | None = None,
    unit: int = 1,
    iteration: int = 1,
    routine: int | None = ROUTINE_ID,
    slot_entry: int | None = 25,
    weight_unit: int = 1,
) -> WorkoutLog:
    """Série registrada; por padrão vinculada à rotina e à entrada 25."""
    return WorkoutLog(
        id=uuid4(),
        session=session_id,
        exercise=wger_exercise_id,
        routine=routine,
        slot_entry=slot_entry,
        iteration=iteration,
        date=when,
        repetitions=None if reps is None else Decimal(str(reps)),
        repetitions_unit=unit if reps is not None else 1,
        weight=None if weight is None else Decimal(str(weight)),
        weight_text=weight_text,
        weight_unit=weight_unit,
        rir=None if rir is None else Decimal(str(rir)),
    )


def serie(
    reps: int | str | None = None,
    rir: int | str | None = None,
    weight: int | str | None = None,
    iteration: int | None = None,
) -> dict[str, Any]:
    """Uma série para ``logs_for``: só o que interessa, curta."""
    payload: dict[str, Any] = {}
    if reps is not None:
        payload["reps"] = reps
    if rir is not None:
        payload["rir"] = rir
    if weight is not None:
        payload["weight"] = weight
    if iteration is not None:
        payload["iteration"] = iteration
    return payload


def logs_for(
    a_session: WorkoutSession,
    wger_exercise_id: int,
    sets: list[dict[str, Any]],
) -> list[WorkoutLog]:
    """Séries de um exercício numa sessão: ``[serie(…), …]``."""
    return [
        log(a_session.id, wger_exercise_id, when=a_session.datetime_start, **one_set)
        for one_set in sets
    ]
