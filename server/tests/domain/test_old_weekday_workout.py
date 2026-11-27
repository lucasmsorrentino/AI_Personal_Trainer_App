"""O treino do plano antigo, solto, sem ``position`` (T-171, borda da volta 2).

O plano antigo guardado no schema ``coach`` só tem o dia da semana em cada treino. Solto, fora do
``MesocyclePlan``, o treino fica na posição do dia da semana (segunda 1, terça 2, … domingo 7):
a ordem dos dias se conserva e o nome cai no Treino A–G. Dentro do plano, a ordem dos dias vira a
sequência 1, 2, 3, … Os esperados são literais da ordem da semana.
"""

import pytest
from pydantic import ValidationError

from coach.domain.plan import DayPlan, MesocyclePlan, example_plan
from coach.domain.vocab import Weekday


def _exercises() -> tuple:
    return example_plan().days[0].exercises


@pytest.mark.parametrize(
    ("weekday", "position", "label"),
    [
        (Weekday.MONDAY, 1, "Treino A"),
        (Weekday.WEDNESDAY, 3, "Treino C"),
        (Weekday.FRIDAY, 5, "Treino E"),
        (Weekday.SUNDAY, 7, "Treino G"),
    ],
)
def test_a_loose_old_workout_takes_its_place_from_the_weekday(
    weekday: Weekday, position: int, label: str
) -> None:
    workout = DayPlan(weekday=weekday, exercises=_exercises())

    assert workout.position == position
    assert workout.label == label


def test_a_loose_old_workout_read_from_json_takes_its_place_from_the_weekday() -> None:
    stored = DayPlan(weekday=Weekday.THURSDAY, exercises=_exercises()).model_dump(
        mode="json", exclude={"position"}
    )

    workout = DayPlan.model_validate(stored)

    assert workout.position == 4
    assert workout.label == "Treino D"


def test_inside_the_plan_the_old_workouts_become_a_sequence_in_weekday_order() -> None:
    plan = MesocyclePlan(
        progression_weeks=5,
        days=(
            DayPlan(weekday=Weekday.FRIDAY, exercises=_exercises()),
            DayPlan(weekday=Weekday.MONDAY, exercises=_exercises()),
            DayPlan(weekday=Weekday.WEDNESDAY, exercises=_exercises()),
        ),
        rationale="plano antigo",
    )

    assert [(day.weekday, day.position) for day in plan.days] == [
        (Weekday.MONDAY, 1),
        (Weekday.WEDNESDAY, 2),
        (Weekday.FRIDAY, 3),
    ]


def test_a_workout_without_position_or_weekday_is_refused() -> None:
    with pytest.raises(ValidationError, match="position"):
        DayPlan(exercises=_exercises())
