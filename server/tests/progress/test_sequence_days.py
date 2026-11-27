"""O progresso liga o dia do wger ao treino pela posição na sequência (T-171, volta 2).

O k-ésimo dia de treino da rotina, na ordem (``order``), sem os dias de descanso, é o k-ésimo
treino do plano: Treino A, B, C, … Vale para a rotina nova, só com os dias de treino, e para o
mesociclo atual, de segunda a sexta com dois dias de descanso no fim. A volta de cada sessão sai
da posição do treino na sequência. Os esperados são literais trabalhados à mão.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from coach.catalog import Catalog
from coach.domain.plan import DayPlan, MesocyclePlan
from coach.domain.vocab import Weekday
from coach.progress.build import session_turns
from coach.progress.service import day_plan_by_wger_id
from tests.progress.conftest import (
    BENCH,
    PULLUP,
    SQUAT,
    at,
    day,
    plan,
    prescription,
    session,
)


def _sequence_plan(catalog: Catalog) -> MesocyclePlan:
    """Treino A agacha, B empurra, C puxa: o primeiro exercício diz qual é qual."""
    return MesocyclePlan(
        progression_weeks=5,
        days=(
            DayPlan(position=1, exercises=(prescription(catalog, SQUAT),)),
            DayPlan(position=2, exercises=(prescription(catalog, BENCH),)),
            DayPlan(position=3, exercises=(prescription(catalog, PULLUP),)),
        ),
        rationale="plano em sequência",
    )


def _structure(*days: tuple[int, int, bool]) -> dict[str, Any]:
    return {"days": [{"id": id_, "order": order, "is_rest": rest} for id_, order, rest in days]}


def _first_exercise(mapping: dict[int, DayPlan]) -> dict[int, Any]:
    return {day_id: day_plan.exercises[0].exercise_id for day_id, day_plan in mapping.items()}


def test_a_sequence_routine_links_its_workouts_in_order(catalog: Catalog) -> None:
    """Rotina nova, só com os dias de treino, começando numa quarta: a ordem decide, não a data."""
    structure = _structure((43, 3, False), (41, 1, False), (42, 2, False))

    mapping = day_plan_by_wger_id(_sequence_plan(catalog), structure)

    assert _first_exercise(mapping) == {41: SQUAT, 42: BENCH, 43: PULLUP}
    assert {day_id: mapping[day_id].label for day_id in (41, 42, 43)} == {
        41: "Treino A",
        42: "Treino B",
        43: "Treino C",
    }


def test_the_current_mesocycle_links_monday_to_friday_by_the_order_of_its_training_days(
    catalog: Catalog,
) -> None:
    """O mesociclo atual: segunda a sexta (ordem 1 a 5), sábado e domingo de descanso."""
    exercises = (SQUAT, BENCH, PULLUP, SQUAT, BENCH)
    weekdays = (
        Weekday.MONDAY,
        Weekday.TUESDAY,
        Weekday.WEDNESDAY,
        Weekday.THURSDAY,
        Weekday.FRIDAY,
    )
    old_plan = plan(
        *(
            day(weekday, prescription(catalog, ex))
            for weekday, ex in zip(weekdays, exercises, strict=True)
        )
    )
    structure = _structure(
        *((100 + order, order, False) for order in range(1, 6)),
        (106, 6, True),
        (107, 7, True),
    )

    mapping = day_plan_by_wger_id(old_plan, structure)

    assert sorted(mapping) == [101, 102, 103, 104, 105]
    assert [mapping[100 + order].weekday for order in range(1, 6)] == list(weekdays)


def test_the_turns_of_a_sequence_routine_follow_the_workouts(catalog: Catalog) -> None:
    """A, B, C e A de novo: a segunda passada pelo Treino A abre a volta 2."""
    plan_obj = _sequence_plan(catalog)
    structure = _structure((41, 1, False), (42, 2, False), (43, 3, False))
    day_plans = day_plan_by_wger_id(plan_obj, structure)
    a = session(41, at(date(2026, 11, 25)))
    b = session(42, at(date(2026, 11, 26)))
    c = session(43, at(date(2026, 11, 28)))
    a_again = session(41, at(date(2026, 11, 30)))

    turns = session_turns([a, b, c, a_again], day_plans)

    assert turns == {a.id: 1, b.id: 1, c.id: 1, a_again.id: 2}


def test_the_turns_follow_loose_old_workouts_in_weekday_order(catalog: Catalog) -> None:
    """Os treinos antigos soltos (só com o dia da semana) dão a ordem da semana: segunda,
    quarta, sexta na volta 1 e a segunda seguinte na volta 2."""
    monday = day(Weekday.MONDAY, prescription(catalog, SQUAT))
    wednesday = day(Weekday.WEDNESDAY, prescription(catalog, BENCH))
    friday = day(Weekday.FRIDAY, prescription(catalog, PULLUP))
    sessions = [
        session(19, at(date(2026, 10, 26))),
        session(21, at(date(2026, 10, 28))),
        session(23, at(date(2026, 10, 30))),
        session(19, at(date(2026, 11, 2))),
    ]

    turns = session_turns(sessions, {19: monday, 21: wednesday, 23: friday})

    assert [turns[one.id] for one in sessions] == [1, 1, 1, 2]
