"""Série feita com o exercício alternativo conta para o exercício do plano (T-105).

No modo de treino, a pessoa pode trocar o exercício da entrada; a série trocada
é gravada no wger com o ``exercise`` do alternativo e o ``slot_entry`` da
entrada original. A costura é o par de funções públicas de
:mod:`coach.progress.alternatives`: o mapa entrada → exercício planejado, que
nasce da estrutura da rotina, e a reatribuição das séries, com o registro do
uso da alternativa. O oráculo do mapa é a fixture real ``routine-structure.json``
(ids lidos do arquivo e escritos aqui como literais); o das séries são ids e
valores feitos à mão com as fábricas do ``conftest``.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from coach.progress.alternatives import (
    AlternativeUse,
    entry_exercise_map,
    reattribute_alternative_logs,
)
from tests.progress.conftest import (
    DAY_SEG,
    DEADBUG_ID,
    DEADLIFT_ID,
    PULLUP_ID,
    SQUAT_ID,
    at,
    log,
    session,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "wger"

#: Mapa entrada → exercício planejado esperado da rotina 7 da fixture
#: ``routine-structure.json``: 25 → agachamento livre (615), 26 → terra
#: romeno (627), 27 → desenvolvimento (687), 28 → prancha (458).
PLANNED_BY_ENTRY = {25: 615, 26: 627, 27: 687, 28: 458}


def _structure() -> dict[str, Any]:
    return json.loads((FIXTURES / "routine-structure.json").read_text(encoding="utf-8"))


def test_entry_exercise_map_reads_every_entry_of_the_structure() -> None:
    assert entry_exercise_map(_structure()) == PLANNED_BY_ENTRY


def test_log_with_another_exercise_in_a_planned_entry_goes_to_the_planned_exercise() -> None:
    workout = session(DAY_SEG, at(date(2026, 11, 10)))
    when = at(date(2026, 11, 10))
    swapped = log(workout.id, DEADBUG_ID, when=when, reps=10, weight=30, rir=2)

    reattributed, uses = reattribute_alternative_logs([swapped], PLANNED_BY_ENTRY)

    assert len(reattributed) == 1
    given_back = reattributed[0]
    assert given_back.exercise == SQUAT_ID
    assert given_back.id == swapped.id
    assert given_back.date == when
    assert given_back.session == workout.id
    assert given_back.routine == swapped.routine
    assert given_back.slot_entry == 25
    assert given_back.iteration == swapped.iteration
    assert given_back.repetitions == Decimal(10)
    assert given_back.repetitions_unit == 1
    assert given_back.weight == Decimal(30)
    assert given_back.weight_unit == 1
    assert given_back.rir == Decimal(2)
    assert given_back.rest is None
    assert given_back.next_log is None
    assert uses == [
        AlternativeUse(
            planned_exercise=SQUAT_ID,
            used_exercise=DEADBUG_ID,
            session=workout.id,
            date=when,
            sets=1,
        )
    ]


def test_three_sets_with_the_same_alternative_are_one_use_with_three_sets() -> None:
    workout = session(DAY_SEG, at(date(2026, 11, 10)))
    sets = [
        log(workout.id, DEADBUG_ID, when=workout.datetime_start, reps=10),
        log(workout.id, DEADBUG_ID, when=workout.datetime_start, reps=8),
        log(workout.id, DEADBUG_ID, when=workout.datetime_start, reps=6),
    ]

    reattributed, uses = reattribute_alternative_logs(sets, PLANNED_BY_ENTRY)

    assert [one_set.exercise for one_set in reattributed] == [SQUAT_ID, SQUAT_ID, SQUAT_ID]
    assert len(uses) == 1
    assert uses[0].planned_exercise == SQUAT_ID
    assert uses[0].used_exercise == DEADBUG_ID
    assert uses[0].session == workout.id
    assert uses[0].sets == 3


def test_same_alternative_in_another_session_is_another_use() -> None:
    first_workout = session(DAY_SEG, at(date(2026, 11, 10)))
    second_workout = session(DAY_SEG, at(date(2026, 11, 17)))
    sets = [
        log(first_workout.id, DEADBUG_ID, when=first_workout.datetime_start),
        log(second_workout.id, DEADBUG_ID, when=second_workout.datetime_start),
    ]

    _, uses = reattribute_alternative_logs(sets, PLANNED_BY_ENTRY)

    assert len(uses) == 2
    assert {one_use.session for one_use in uses} == {first_workout.id, second_workout.id}


def test_two_different_alternatives_in_the_same_entry_are_two_uses() -> None:
    workout = session(DAY_SEG, at(date(2026, 11, 10)))
    sets = [
        log(workout.id, DEADBUG_ID, when=workout.datetime_start, reps=10),
        log(workout.id, PULLUP_ID, when=workout.datetime_start, reps=8),
    ]

    _, uses = reattribute_alternative_logs(sets, PLANNED_BY_ENTRY)

    assert len(uses) == 2
    assert {(one_use.used_exercise, one_use.sets) for one_use in uses} == {
        (DEADBUG_ID, 1),
        (PULLUP_ID, 1),
    }


def test_same_alternative_in_two_entries_of_one_session_is_two_uses() -> None:
    workout = session(DAY_SEG, at(date(2026, 11, 10)))
    sets = [
        log(workout.id, DEADBUG_ID, when=workout.datetime_start, reps=10),
        log(workout.id, DEADBUG_ID, when=workout.datetime_start, reps=8, slot_entry=26),
    ]

    _, uses = reattribute_alternative_logs(sets, PLANNED_BY_ENTRY)

    assert len(uses) == 2
    assert {(one_use.planned_exercise, one_use.sets) for one_use in uses} == {
        (SQUAT_ID, 1),
        (DEADLIFT_ID, 1),
    }


def test_log_with_the_planned_exercise_is_untouched() -> None:
    workout = session(DAY_SEG, at(date(2026, 11, 10)))
    planned = log(workout.id, SQUAT_ID, when=workout.datetime_start, reps=10)

    reattributed, uses = reattribute_alternative_logs([planned], PLANNED_BY_ENTRY)

    assert reattributed == [planned]
    assert uses == []


def test_orphan_log_and_unknown_entry_are_untouched() -> None:
    workout = session(DAY_SEG, at(date(2026, 11, 10)))
    orphan = log(workout.id, DEADBUG_ID, when=workout.datetime_start, routine=None, slot_entry=None)
    unknown_entry = log(workout.id, DEADBUG_ID, when=workout.datetime_start, slot_entry=999)

    reattributed, uses = reattribute_alternative_logs([orphan, unknown_entry], PLANNED_BY_ENTRY)

    assert reattributed == [orphan, unknown_entry]
    assert uses == []


def test_input_list_is_not_mutated_and_order_is_kept() -> None:
    workout = session(DAY_SEG, at(date(2026, 11, 10)))
    swapped = log(workout.id, DEADBUG_ID, when=workout.datetime_start, reps=8, slot_entry=26)
    planned = log(workout.id, SQUAT_ID, when=workout.datetime_start, reps=10)
    sets = [swapped, planned]

    reattributed, _ = reattribute_alternative_logs(sets, PLANNED_BY_ENTRY)

    assert [one_set.exercise for one_set in sets] == [DEADBUG_ID, SQUAT_ID]
    assert [one_set.id for one_set in reattributed] == [swapped.id, planned.id]
    assert [one_set.exercise for one_set in reattributed] == [DEADLIFT_ID, SQUAT_ID]
