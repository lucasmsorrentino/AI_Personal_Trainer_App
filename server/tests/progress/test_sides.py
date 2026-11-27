"""Séries por lado: contagem e diferença entre os lados (T-113, RF-06).

O unilateral dos blocos de força e de unilateral e estabilidade é gravado
como duas entradas no mesmo slot, uma por lado (SPEC-004, versão 2), e cada
lado gera a sua série no wger; a spec conta série feita nos dois lados como
uma. A costura é o par de funções públicas de :mod:`coach.progress.sides`:
o mapa das entradas de lado, que nasce da estrutura da rotina, e o
pareamento das séries, com o balanço da diferença entre os lados. O oráculo
é feito à mão: a estrutura do mapa é um dicionário literal e os exemplos
numéricos vêm do plano de testes do ticket (8 contra 10 repetições → 20% de
diferença; 16 kg × 10 contra 20 kg × 10 → 160,0 contra 200,0). O retorno da
revisão acrescentou a ordem de data embaralhada, os lados de um exercício
em slots distintos e as unidades fora de kg/repetições (3 = segundos,
``models.py``). O segundo retorno: o menor peso, o menor RiR e a data mais
tardia podem vir da esquerda; a sessão com série de um lado só fica fora de
``sessions``; e os restos arredondam para o mais próximo (8,25 → 8,3;
12,5% → 13).
"""

from __future__ import annotations

import copy
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest

from coach.mapping.notes import EntrySide
from coach.progress.sides import (
    SideBalance,
    SideEntry,
    SideMeasure,
    entry_sides,
    pair_side_logs,
)
from tests.progress.conftest import (
    BENCH_ID,
    DAY_SEG,
    DEADLIFT_ID,
    SQUAT_ID,
    TZ,
    at,
    log,
    session,
)

#: Exercício por lado dos testes: «Agachamento em passada com halteres»,
#: o alternativo da SPEC-004. Entradas 31 (esquerda) e 32 (direita) do slot 7.
LUNGE_ID = 305
SLOT_ID = 7
LEFT_ENTRY = 31
RIGHT_ENTRY = 32
BILATERAL_ENTRY = 25
EACH_SIDE_ENTRY = 33

#: O mesmo exercício por lado em um segundo slot, para lados que não se
#: cruzam: entradas 41 (esquerda) e 42 (direita) do slot 8.
OTHER_SLOT_ID = 8
OTHER_LEFT_ENTRY = 41
OTHER_RIGHT_ENTRY = 42

SIDES = {
    LEFT_ENTRY: SideEntry(side=EntrySide.LEFT, slot=SLOT_ID, exercise=LUNGE_ID),
    RIGHT_ENTRY: SideEntry(side=EntrySide.RIGHT, slot=SLOT_ID, exercise=LUNGE_ID),
}

SIDES_ACROSS_SLOTS = {
    **SIDES,
    OTHER_LEFT_ENTRY: SideEntry(side=EntrySide.LEFT, slot=OTHER_SLOT_ID, exercise=LUNGE_ID),
    OTHER_RIGHT_ENTRY: SideEntry(
        side=EntrySide.RIGHT, slot=OTHER_SLOT_ID, exercise=LUNGE_ID
    ),
}

NOV = date(2026, 11, 10)


def moment(a_date: date, hour: int, minute: int) -> datetime:
    return datetime(a_date.year, a_date.month, a_date.day, hour, minute, tzinfo=TZ)


def _structure() -> dict[str, Any]:
    def entry(entry_id: int, exercise: int, comment: str) -> dict[str, Any]:
        return {"id": entry_id, "slot": SLOT_ID, "exercise": exercise, "comment": comment}

    return {
        "days": [
            {
                "id": DAY_SEG,
                "slots": [
                    {
                        "id": SLOT_ID,
                        "entries": [
                            entry(LEFT_ENTRY, LUNGE_ID, "Esquerda · [completa]"),
                            entry(RIGHT_ENTRY, LUNGE_ID, "Direita · [completa]"),
                            entry(
                                EACH_SIDE_ENTRY, SQUAT_ID, "Cada lado, esquerda antes · [completa]"
                            ),
                            entry(34, DEADLIFT_ID, "Alternado, direita antes · [completa]"),
                            entry(35, BENCH_ID, "[completa]"),
                        ],
                    }
                ],
            }
        ]
    }


def test_entry_sides_reads_left_and_right_from_the_structure() -> None:
    assert entry_sides(_structure()) == SIDES


def test_three_sets_per_side_become_three_sets() -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 1), slot_entry=RIGHT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=LEFT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 3), slot_entry=RIGHT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 4), slot_entry=LEFT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 5), slot_entry=RIGHT_ENTRY, reps=10),
    ]

    joined, balances = pair_side_logs(sets, SIDES)

    assert len(joined) == 3
    assert balances[0].sessions == 1
    assert balances[0].unpaired == 0


def test_a_paired_set_takes_the_lower_reps_weight_and_rir_and_the_later_date() -> None:
    workout = session(DAY_SEG, at(NOV))
    left = log(
        workout.id,
        LUNGE_ID,
        when=moment(NOV, 10, 0),
        slot_entry=LEFT_ENTRY,
        reps=8,
        weight=20,
        rir=2,
    )
    right = log(
        workout.id,
        LUNGE_ID,
        when=moment(NOV, 10, 5),
        slot_entry=RIGHT_ENTRY,
        reps=10,
        weight=16,
        rir=1,
    )

    joined, _ = pair_side_logs([left, right], SIDES)

    assert len(joined) == 1
    pair = joined[0]
    assert pair.id == left.id
    assert pair.session == left.session
    assert pair.exercise == left.exercise
    assert pair.slot_entry == LEFT_ENTRY
    assert pair.repetitions == Decimal(8)
    assert pair.weight == Decimal(16)
    assert pair.rir == Decimal(1)
    assert pair.date == right.date


def test_the_lower_weight_and_rir_and_the_later_date_can_come_from_either_side() -> None:
    workout = session(DAY_SEG, at(NOV))
    left = log(
        workout.id,
        LUNGE_ID,
        when=moment(NOV, 10, 5),
        slot_entry=LEFT_ENTRY,
        reps=10,
        weight=12,
        rir=1,
    )
    right = log(
        workout.id,
        LUNGE_ID,
        when=moment(NOV, 10, 0),
        slot_entry=RIGHT_ENTRY,
        reps=10,
        weight=20,
        rir=3,
    )

    # O espelho do teste acima: quem tem o menor peso (12), o menor RiR (1)
    # e a data mais tardia (10:05) é a esquerda — a regra do menor valor e
    # da data mais tardia não tem lado fixo.
    joined, _ = pair_side_logs([left, right], SIDES)

    assert len(joined) == 1
    pair = joined[0]
    assert pair.id == left.id
    assert pair.slot_entry == LEFT_ENTRY
    assert pair.repetitions == Decimal(10)
    assert pair.weight == Decimal(12)
    assert pair.rir == Decimal(1)
    assert pair.date == moment(NOV, 10, 5)


def test_a_joined_set_has_no_weight_or_rir_when_one_side_has_none() -> None:
    workout = session(DAY_SEG, at(NOV))
    left = log(
        workout.id,
        LUNGE_ID,
        when=moment(NOV, 10, 0),
        slot_entry=LEFT_ENTRY,
        reps=8,
        weight=20,
        rir=2,
    )
    right = log(
        workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=RIGHT_ENTRY, reps=10
    )

    joined, _ = pair_side_logs([left, right], SIDES)

    assert len(joined) == 1
    assert joined[0].repetitions == Decimal(8)
    assert joined[0].weight is None
    assert joined[0].rir is None


def test_pairs_follow_the_order_inside_each_session() -> None:
    morning = session(DAY_SEG, at(NOV, 7))
    night = session(DAY_SEG, at(NOV, 19))
    sets = [
        log(morning.id, LUNGE_ID, when=moment(NOV, 7, 0), slot_entry=LEFT_ENTRY, reps=10),
        log(morning.id, LUNGE_ID, when=moment(NOV, 7, 2), slot_entry=RIGHT_ENTRY, reps=8),
        log(morning.id, LUNGE_ID, when=moment(NOV, 7, 5), slot_entry=LEFT_ENTRY, reps=9),
        log(night.id, LUNGE_ID, when=moment(NOV, 19, 0), slot_entry=LEFT_ENTRY, reps=7),
        log(night.id, LUNGE_ID, when=moment(NOV, 19, 1), slot_entry=RIGHT_ENTRY, reps=6),
    ]

    joined, balances = pair_side_logs(sets, SIDES)

    assert [(one.session, one.date, one.repetitions) for one in joined] == [
        (morning.id, moment(NOV, 7, 2), Decimal(8)),
        (night.id, moment(NOV, 19, 1), Decimal(6)),
    ]
    assert balances[0].sessions == 2
    assert balances[0].unpaired == 1


def test_pairs_follow_the_date_order_when_logs_arrive_out_of_order() -> None:
    workout = session(DAY_SEG, at(NOV))
    first_left = log(
        workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=8
    )
    second_left = log(
        workout.id, LUNGE_ID, when=moment(NOV, 10, 4), slot_entry=LEFT_ENTRY, reps=4
    )
    first_right = log(
        workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=RIGHT_ENTRY, reps=6
    )
    second_right = log(
        workout.id, LUNGE_ID, when=moment(NOV, 10, 6), slot_entry=RIGHT_ENTRY, reps=9
    )

    # Entrada fora da ordem de data (10:02, 10:04, 10:00, 10:06): pela ordem
    # de date, a 1ª esquerda (8) casa com a 1ª direita (6) e a 2ª esquerda
    # (4) com a 2ª direita (9) — e não as séries na ordem em que chegaram.
    joined, _ = pair_side_logs([first_right, second_left, first_left, second_right], SIDES)

    assert [(one.id, one.repetitions, one.date) for one in joined] == [
        (first_left.id, Decimal(6), moment(NOV, 10, 2)),
        (second_left.id, Decimal(4), moment(NOV, 10, 6)),
    ]


def test_sides_in_different_slots_do_not_pair_but_the_session_counts_both_sides() -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=10),
        log(
            workout.id,
            LUNGE_ID,
            when=moment(NOV, 10, 2),
            slot_entry=OTHER_RIGHT_ENTRY,
            reps=10,
        ),
    ]

    # Mesmo exercício, mesma sessão, slots distintos: os lados não cruzam os
    # slots (nenhuma série juntada, duas sobras), mas a sessão teve série dos
    # dois lados do exercício e conta em ``sessions``.
    joined, balances = pair_side_logs(sets, SIDES_ACROSS_SLOTS)

    assert joined == []
    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.REPS,
            left_mean=Decimal("10.0"),
            right_mean=Decimal("10.0"),
            weaker_side=None,
            difference_pct=0,
            sessions=1,
            unpaired=2,
        )
    ]


def test_a_session_with_sets_on_one_side_only_does_not_count_in_sessions() -> None:
    morning = session(DAY_SEG, at(NOV, 7))
    night = session(DAY_SEG, at(NOV, 19))
    sets = [
        log(morning.id, LUNGE_ID, when=moment(NOV, 7, 0), slot_entry=LEFT_ENTRY, reps=10),
        log(morning.id, LUNGE_ID, when=moment(NOV, 7, 2), slot_entry=RIGHT_ENTRY, reps=10),
        log(night.id, LUNGE_ID, when=moment(NOV, 19, 0), slot_entry=LEFT_ENTRY, reps=8),
    ]

    # A sessão da manhã teve séries dos dois lados; a da noite, só da
    # esquerda — e fica fora de ``sessions``, com a série sem par em
    # ``unpaired``. As médias continuam com todas as séries: 9,0 contra 10,0.
    joined, balances = pair_side_logs(sets, SIDES)

    assert [(one.session, one.repetitions) for one in joined] == [
        (morning.id, Decimal(10))
    ]
    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.REPS,
            left_mean=Decimal("9.0"),
            right_mean=Decimal("10.0"),
            weaker_side=EntrySide.LEFT,
            difference_pct=10,
            sessions=1,
            unpaired=1,
        )
    ]


def test_an_unpaired_set_is_left_out_and_counted() -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=RIGHT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 5), slot_entry=LEFT_ENTRY, reps=8),
    ]

    joined, balances = pair_side_logs(sets, SIDES)

    assert [one.repetitions for one in joined] == [Decimal(10)]
    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.REPS,
            left_mean=Decimal("9.0"),
            right_mean=Decimal("10.0"),
            weaker_side=EntrySide.LEFT,
            difference_pct=10,
            sessions=1,
            unpaired=1,
        )
    ]


def test_logs_outside_the_map_pass_through_in_place() -> None:
    workout = session(DAY_SEG, at(NOV))
    bilateral = log(
        workout.id, SQUAT_ID, when=moment(NOV, 9, 0), slot_entry=BILATERAL_ENTRY, reps=10
    )
    left = log(
        workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=8
    )
    each_side = log(
        workout.id, DEADLIFT_ID, when=moment(NOV, 10, 1), slot_entry=EACH_SIDE_ENTRY, reps=12
    )
    right = log(
        workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=RIGHT_ENTRY, reps=10
    )

    joined, _ = pair_side_logs([bilateral, left, each_side, right], SIDES)

    assert len(joined) == 3
    assert joined[0] is bilateral
    assert joined[1].id == left.id
    assert joined[2] is each_side


def test_input_list_is_not_mutated() -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(workout.id, SQUAT_ID, when=moment(NOV, 9, 0), slot_entry=BILATERAL_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=8),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=RIGHT_ENTRY, reps=10),
    ]
    before = copy.deepcopy(sets)

    pair_side_logs(sets, SIDES)

    assert sets == before


def test_balance_by_reps() -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=8),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 1), slot_entry=RIGHT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=LEFT_ENTRY, reps=8),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 3), slot_entry=RIGHT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 4), slot_entry=LEFT_ENTRY, reps=8),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 5), slot_entry=RIGHT_ENTRY, reps=10),
    ]

    _, balances = pair_side_logs(sets, SIDES)

    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.REPS,
            left_mean=Decimal("8.0"),
            right_mean=Decimal("10.0"),
            weaker_side=EntrySide.LEFT,
            difference_pct=20,
            sessions=1,
            unpaired=0,
        )
    ]


def test_balance_by_load_times_reps_when_everything_is_in_kilos() -> None:
    workout = session(DAY_SEG, at(NOV))
    left = log(
        workout.id,
        LUNGE_ID,
        when=moment(NOV, 10, 0),
        slot_entry=LEFT_ENTRY,
        reps=10,
        weight=16,
    )
    right = log(
        workout.id,
        LUNGE_ID,
        when=moment(NOV, 10, 2),
        slot_entry=RIGHT_ENTRY,
        reps=10,
        weight=20,
    )

    _, balances = pair_side_logs([left, right], SIDES)

    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.LOAD_TIMES_REPS,
            left_mean=Decimal("160.0"),
            right_mean=Decimal("200.0"),
            weaker_side=EntrySide.LEFT,
            difference_pct=20,
            sessions=1,
            unpaired=0,
        )
    ]


def test_equal_sides_have_no_weaker_side_and_zero_difference() -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 1), slot_entry=RIGHT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=LEFT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 3), slot_entry=RIGHT_ENTRY, reps=10),
    ]

    _, balances = pair_side_logs(sets, SIDES)

    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.REPS,
            left_mean=Decimal("10.0"),
            right_mean=Decimal("10.0"),
            weaker_side=None,
            difference_pct=0,
            sessions=1,
            unpaired=0,
        )
    ]


def test_a_mean_that_is_not_exact_rounds_up_to_one_decimal_place() -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=8),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 1), slot_entry=RIGHT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=LEFT_ENTRY, reps=8),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 3), slot_entry=RIGHT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 4), slot_entry=LEFT_ENTRY, reps=8),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 5), slot_entry=RIGHT_ENTRY, reps=10),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 6), slot_entry=LEFT_ENTRY, reps=9),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 7), slot_entry=RIGHT_ENTRY, reps=10),
    ]

    # Média da esquerda: (8 + 8 + 8 + 9) / 4 = 8,25, que vira 8,3 — na
    # metade exata arredonda para cima; para baixo daria 8,2. O percentual
    # sai das médias já arredondadas, os números que o resumo mostra:
    # (10 − 8,3) / 10 = 17% (das médias brutas seriam 17,5% → 18).
    _, balances = pair_side_logs(sets, SIDES)

    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.REPS,
            left_mean=Decimal("8.3"),
            right_mean=Decimal("10.0"),
            weaker_side=EntrySide.LEFT,
            difference_pct=17,
            sessions=1,
            unpaired=0,
        )
    ]


def test_a_percentage_with_a_half_rounds_to_the_nearest_integer() -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 0), slot_entry=LEFT_ENTRY, reps=7),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 1), slot_entry=RIGHT_ENTRY, reps=8),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 2), slot_entry=LEFT_ENTRY, reps=7),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 3), slot_entry=RIGHT_ENTRY, reps=8),
    ]

    # Médias 7,0 e 8,0: a diferença é (8 − 7) / 8 × 100 = 12,5%, que vira
    # 13, e não 12 — quem lê 7,0 e 8,0 no resumo refaz a conta e chega
    # aos 13%.
    _, balances = pair_side_logs(sets, SIDES)

    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.REPS,
            left_mean=Decimal("7.0"),
            right_mean=Decimal("8.0"),
            weaker_side=EntrySide.LEFT,
            difference_pct=13,
            sessions=1,
            unpaired=0,
        )
    ]


def test_one_log_without_weight_switches_the_measure_to_reps() -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(
            workout.id,
            LUNGE_ID,
            when=moment(NOV, 10, 0),
            slot_entry=LEFT_ENTRY,
            reps=10,
            weight=16,
        ),
        log(
            workout.id,
            LUNGE_ID,
            when=moment(NOV, 10, 1),
            slot_entry=RIGHT_ENTRY,
            reps=10,
            weight=20,
        ),
        log(
            workout.id,
            LUNGE_ID,
            when=moment(NOV, 10, 2),
            slot_entry=LEFT_ENTRY,
            reps=10,
            weight=16,
        ),
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 3), slot_entry=RIGHT_ENTRY, reps=10),
    ]

    _, balances = pair_side_logs(sets, SIDES)

    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.REPS,
            left_mean=Decimal("10.0"),
            right_mean=Decimal("10.0"),
            weaker_side=None,
            difference_pct=0,
            sessions=1,
            unpaired=0,
        )
    ]


@pytest.mark.parametrize(
    "unit",
    [
        pytest.param({"weight_unit": 2}, id="peso fora do kg"),
    ],
)
def test_a_weight_unit_other_than_kg_switches_the_measure_to_reps(
    unit: dict[str, int],
) -> None:
    workout = session(DAY_SEG, at(NOV))
    sets = [
        log(
            workout.id,
            LUNGE_ID,
            when=moment(NOV, 10, 0),
            slot_entry=LEFT_ENTRY,
            reps=8,
            weight=16,
            **unit,
        ),
        log(
            workout.id,
            LUNGE_ID,
            when=moment(NOV, 10, 2),
            slot_entry=RIGHT_ENTRY,
            reps=10,
            weight=20,
            **unit,
        ),
    ]

    # Com o peso fora do kg, a medida volta a ser
    # ``rep``: médias 8,0 e 10,0, diferença 20%. Em kg×rep seria 128,0 e
    # 200,0, diferença 36% — o teste distingue as duas contas.
    _, balances = pair_side_logs(sets, SIDES)

    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.REPS,
            left_mean=Decimal("8.0"),
            right_mean=Decimal("10.0"),
            weaker_side=EntrySide.LEFT,
            difference_pct=20,
            sessions=1,
            unpaired=0,
        )
    ]


def _unilateral_sets(
    left_unit: int, right_unit: int, *, left_reps: int = 20, right_reps: int = 30
) -> list[Any]:
    workout = session(DAY_SEG, at(NOV))
    return [
        log(
            workout.id,
            LUNGE_ID,
            when=moment(NOV, 10, 0),
            slot_entry=LEFT_ENTRY,
            reps=left_reps,
            weight=8,
            unit=left_unit,
        ),
        log(
            workout.id,
            LUNGE_ID,
            when=moment(NOV, 10, 2),
            slot_entry=RIGHT_ENTRY,
            reps=right_reps,
            weight=8,
            unit=right_unit,
        ),
    ]


def test_sets_in_seconds_on_both_sides_are_measured_in_seconds() -> None:
    # Com halter de 8 kg nos dois lados, a medida é o tempo: médias 20,0 e
    # 30,0, diferença 33%. Em kg×rep seria 160,0 e 240,0, e em ``rep``
    # a unidade sairia errada.
    _, balances = pair_side_logs(_unilateral_sets(3, 3), SIDES)

    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.SECONDS,
            left_mean=Decimal("20.0"),
            right_mean=Decimal("30.0"),
            weaker_side=EntrySide.LEFT,
            difference_pct=33,
            sessions=1,
            unpaired=0,
        )
    ]


def test_repetitions_and_seconds_in_one_exercise_give_no_comparison() -> None:
    # Esquerda em repetições e direita em segundos: 20 e 30 não são a mesma
    # grandeza, e nenhuma média nem lado mais fraco sai.
    _, balances = pair_side_logs(_unilateral_sets(1, 3), SIDES)

    assert balances == [
        SideBalance(
            exercise=LUNGE_ID,
            measure=SideMeasure.MIXED_UNITS,
            left_mean=None,
            right_mean=None,
            weaker_side=None,
            difference_pct=0,
            sessions=1,
            unpaired=0,
        )
    ]


def test_a_set_without_repetitions_does_not_mix_the_units() -> None:
    # A série sem repetições carrega a unidade padrão (repetições) e não
    # entra na conta: os lados em segundos continuam em segundos.
    workout = session(DAY_SEG, at(NOV))
    sets = _unilateral_sets(3, 3)
    sets.append(
        log(workout.id, LUNGE_ID, when=moment(NOV, 10, 4), slot_entry=LEFT_ENTRY, reps=None)
    )

    _, balances = pair_side_logs(sets, SIDES)

    assert balances[0].measure is SideMeasure.SECONDS
