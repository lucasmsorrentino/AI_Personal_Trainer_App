"""O plano em vigor que usa um exercício retirado do catálogo do planejador (T-187).

O T-175 tirou a caminhada unilateral com halter do catálogo do planejador, mas o plano em vigor
do Lucas (aprovado em 16/11/2026) ainda a prescreve. O progresso lê esse plano pelo mesmo catálogo
e não pode quebrar. O catálogo é o real (`catalog/exercises.yaml`); o oráculo é a UUID da caminhada.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from uuid import UUID

from coach.catalog import load_catalog
from coach.domain.plan import DayPlan, ExercisePrescription, MesocyclePlan
from coach.domain.vocab import (
    Block,
    Laterality,
    MovementPattern,
    ProgressionMethod,
    Side,
    Unit,
    Weekday,
    WorkoutVersion,
)
from coach.progress import ActivePlanVersion, build_progress
from tests.progress.conftest import ROUTINE_ID, at, log, session

REPO = Path(__file__).resolve().parents[2]
CATALOGO = REPO / "catalog" / "exercises.yaml"

CAMINHADA_UNILATERAL = UUID("b6c19c36-34be-4d9f-8c07-8bdf9ab3ba1a")  # Suitcase Carry no wger
CAMINHADA_ID = 905  # id local do wger, inventado
DAY_ID = 19
START = date(2026, 11, 16)


def _plan_with_the_retired_walk() -> MesocyclePlan:
    walk = ExercisePrescription(
        exercise_id=CAMINHADA_UNILATERAL,
        block=Block.STRENGTH,
        pattern=MovementPattern.CARRY,
        laterality=Laterality.UNILATERAL,
        starting_side=Side.LEFT,
        method=ProgressionMethod.DOUBLE_PROGRESSION,
        unit=Unit.SECONDS,
        sets=3,
        range_min=30,
        range_max=45,
        target_rir=2,
        rest_seconds=60,
        superset_group="",
        notes="",
        version=WorkoutVersion.FULL,
    )
    return MesocyclePlan(
        progression_weeks=5,
        days=(DayPlan(weekday=Weekday.MONDAY, exercises=(walk,)),),
        rationale="Plano aprovado em 16/11/2026, escrito à mão.",
    )


def test_the_progress_of_a_plan_with_a_retired_exercise_names_it() -> None:
    plan = _plan_with_the_retired_walk()
    treino = session(DAY_ID, at(START))
    logs = [log(treino.id, CAMINHADA_ID, when=treino.datetime_start, reps=40, rir=2, unit=2)]

    summary = build_progress(
        ActivePlanVersion(plan=plan, wger_routine_id=ROUTINE_ID, start=START),
        [treino],
        logs,
        load_catalog(CATALOGO),
        START,
        wger_exercise_ids={CAMINHADA_ID: CAMINHADA_UNILATERAL},
        day_plans={DAY_ID: plan.days[0]},
    )

    assert [e.name for e in summary.exercises] == ["Caminhada unilateral com um halter"]
