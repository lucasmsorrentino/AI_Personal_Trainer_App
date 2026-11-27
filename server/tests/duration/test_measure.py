"""A medida pura (T-172): durações por treino e por bloco e as medianas.

O oráculo vem de cenários com horas escritas à mão e contas feitas no
papel, sobre a leitura padrão da estimativa (280 s por exercício de
preparo, 4 s por repetição, trabalho dobrado no unilateral, 60 s por série
fora do preparo e transição de 60 s por exercício — constantes medidas em
24/11/2026, T-173).
"""

from __future__ import annotations

from datetime import date

import pytest

from coach.catalog import Catalog
from coach.domain.rules import PlanLimits
from coach.domain.vocab import Block, Weekday, WorkoutVersion
from coach.duration import build_duration_report
from tests.duration.conftest import (
    BULGARIAN,
    BULGARIAN_ID,
    DAY_SEGUNDA,
    MOBILITY,
    MOBILITY_ID,
    PLANK,
    PLANK_ID,
    SQUAT,
    SQUAT_ID,
    WGER_IDS,
    at,
    check,
    day,
    prescription,
    workout,
)

D1 = date(2026, 11, 21)  # sábado
D2 = date(2026, 11, 24)  # terça


def _report(dia, sessoes, checks):
    return build_duration_report(
        sessoes, checks, day_plans={DAY_SEGUNDA: dia}, wger_exercise_ids=WGER_IDS
    )


def test_the_real_duration_of_a_workout_comes_from_its_start_and_end(catalog: Catalog) -> None:
    """82 min do início (19:00) ao fim (20:22); a estimada é a da versão feita.

    Só o agachamento (versão curta) teve check: a versão treinada é a
    curta, e a estimativa é a dela — (3 × (48 s de trabalho + 90 s de
    descanso + 60 s de série) + 60 s de transição) ÷ 60 = 10,9 min: o dia
    não prescreve exercício de preparo, e o preparo conta por exercício.
    """
    dia = day(
        Weekday.MONDAY,
        prescription(catalog, SQUAT, version=WorkoutVersion.SHORT),
        prescription(catalog, BULGARIAN, version=WorkoutVersion.MEDIUM),
        prescription(catalog, PLANK),
    )
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 20, 22))
    checks = [check(treino, SQUAT_ID, at(D1, 19, 5))]

    report = _report(dia, [treino], checks)

    assert len(report.workouts) == 1
    measured = report.workouts[0]
    assert measured.real_minutes == 82.0
    assert measured.version == WorkoutVersion.SHORT
    assert measured.estimated_minutes == pytest.approx(10.9)


def test_a_block_lasts_until_the_first_check_of_the_next_block(catalog: Catalog) -> None:
    """Força: 19:10 → 19:45 (35 min), do primeiro check do bloco ao primeiro
    do bloco seguinte; a prevenção, última com check, vai até o fim da
    sessão (10 min). A estimada de cada bloco é a do plano (28,6 no total:
    280 s do exercício de preparo + 654 + 460 + 320)."""
    dia = day(
        Weekday.MONDAY,
        prescription(
            catalog, MOBILITY, block=Block.PREP, sets=2, range_min=10, range_max=12,
            rest_seconds=30,
        ),
        prescription(catalog, SQUAT),
        prescription(
            catalog,
            BULGARIAN,
            block=Block.UNILATERAL_STABILITY,
            sets=2,
            range_min=6,
            range_max=10,
            rest_seconds=60,
        ),
        prescription(
            catalog,
            PLANK,
            block=Block.PREVENTION,
            sets=2,
            range_min=30,
            range_max=40,
            rest_seconds=30,
        ),
    )
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 20, 15))
    checks = [
        check(treino, MOBILITY_ID, at(D1, 19, 2)),
        check(treino, MOBILITY_ID, at(D1, 19, 6)),
        check(treino, SQUAT_ID, at(D1, 19, 10)),
        check(treino, SQUAT_ID, at(D1, 19, 20)),
        check(treino, SQUAT_ID, at(D1, 19, 35)),
        check(treino, BULGARIAN_ID, at(D1, 19, 45)),
        check(treino, BULGARIAN_ID, at(D1, 19, 58)),
        check(treino, PLANK_ID, at(D1, 20, 5)),
        check(treino, PLANK_ID, at(D1, 20, 11)),
    ]

    report = _report(dia, [treino], checks)
    blocks = {b.block: b for b in report.workouts[0].blocks}

    assert blocks[Block.PREP].real_minutes == 8.0  # 19:02 → 19:10
    assert blocks[Block.STRENGTH].real_minutes == 35.0  # 19:10 → 19:45
    assert blocks[Block.UNILATERAL_STABILITY].real_minutes == 20.0  # 19:45 → 20:05
    assert blocks[Block.PREVENTION].real_minutes == 10.0  # 20:05 → fim 20:15
    assert blocks[Block.STRENGTH].estimated_minutes == pytest.approx(654 / 60)
    assert report.workouts[0].estimated_minutes == pytest.approx(1714 / 60)


def test_the_median_set_interval_is_compared_with_work_rest_and_overhead(catalog: Catalog) -> None:
    """Mediana de [240, 360] s reais = 300 s, contra 198 s previstos por
    série (12 reps × 4 s + 90 s de descanso + 60 s de série); 2 medidas."""
    dia = day(Weekday.MONDAY, prescription(catalog, SQUAT))
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 20))
    checks = [
        check(treino, SQUAT_ID, at(D1, 19, 0)),
        check(treino, SQUAT_ID, at(D1, 19, 4)),
        check(treino, SQUAT_ID, at(D1, 19, 10)),
    ]

    report = _report(dia, [treino], checks)

    assert report.set_interval is not None
    assert report.set_interval.real_seconds == 300.0
    assert report.set_interval.planned_seconds == 198.0
    assert report.set_interval.samples == 2


def test_the_median_transition_is_compared_with_the_planned_transition(catalog: Catalog) -> None:
    """Último check do agachamento (19:05) → primeiro do búlgaro (19:08):
    180 s reais contra 60 s de transição + 80 s do trabalho + 60 s de série
    da primeira série do búlgaro (10 reps × 4 s × 2 lados) = 200 s. Depois
    búlgaro (19:08) → prancha (19:12): 240 s contra 60 + 40 + 60 = 160 s.
    Medianas: 210 s reais · 180 s previstos."""
    dia = day(
        Weekday.MONDAY,
        prescription(catalog, SQUAT),
        prescription(catalog, BULGARIAN, sets=2, range_min=6, range_max=10, rest_seconds=60),
        prescription(catalog, PLANK, sets=2, range_min=30, range_max=40, rest_seconds=30),
    )
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 20))
    checks = [
        check(treino, SQUAT_ID, at(D1, 19, 0)),
        check(treino, SQUAT_ID, at(D1, 19, 5)),
        check(treino, BULGARIAN_ID, at(D1, 19, 8)),
        check(treino, PLANK_ID, at(D1, 19, 12)),
    ]

    report = _report(dia, [treino], checks)

    assert report.transition is not None
    assert report.transition.real_seconds == 210.0
    assert report.transition.planned_seconds == 180.0
    assert report.transition.samples == 2


def test_sessions_without_start_or_end_are_left_out_and_counted(catalog: Catalog) -> None:
    """Sem fim não há duração real: a sessão fica de fora da linha de treino
    e das medianas, e o relatório conta com o motivo. (O modelo do wger
    exige o início, então só o fim pode faltar.)"""
    dia = day(Weekday.MONDAY, prescription(catalog, SQUAT))
    fechada = workout(DAY_SEGUNDA, at(D1), at(D1, 20))
    aberta = workout(DAY_SEGUNDA, at(D2), None)
    checks = [
        check(fechada, SQUAT_ID, at(D1, 19, 0)),
        check(fechada, SQUAT_ID, at(D1, 19, 4)),
        check(aberta, SQUAT_ID, at(D2, 19, 0)),
        check(aberta, SQUAT_ID, at(D2, 19, 4)),
    ]

    report = _report(dia, [fechada, aberta], checks)

    assert [line.real_minutes for line in report.workouts] == [60.0]
    assert report.set_interval is not None
    assert report.set_interval.samples == 1  # só a sessão fechada entra
    assert report.transition is None  # um exercício só: não há transição
    assert report.excluded.without_end == 1


def test_a_session_without_an_exercise_of_two_sets_stays_out_of_the_set_median(
    catalog: Catalog,
) -> None:
    """Todo exercício do plano com uma série só: não há intervalo entre
    séries, a sessão fica de fora dessa mediana e o relatório conta; a
    transição segue valendo, porque não pede duas séries."""
    dia = day(
        Weekday.MONDAY,
        prescription(catalog, SQUAT),
        prescription(catalog, PLANK, sets=2, range_min=30, range_max=40, rest_seconds=30),
    )
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 20))
    checks = [
        check(treino, SQUAT_ID, at(D1, 19, 0)),
        check(treino, PLANK_ID, at(D1, 19, 5)),
    ]

    report = _report(dia, [treino], checks)

    assert report.set_interval is None
    assert report.excluded.without_an_exercise_of_two_sets == 1
    assert report.transition is not None
    assert report.transition.samples == 1


def test_a_block_without_checks_has_no_real_duration(catalog: Catalog) -> None:
    """Preparo sem check não tem duração real; a força, última com check,
    dura até o fim da sessão (19:10 → 19:40 = 30 min)."""
    dia = day(
        Weekday.MONDAY,
        prescription(
            catalog, MOBILITY, block=Block.PREP, sets=2, range_min=10, range_max=12,
            rest_seconds=30,
        ),
        prescription(catalog, SQUAT),
    )
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 19, 40))
    checks = [
        check(treino, SQUAT_ID, at(D1, 19, 10)),
        check(treino, SQUAT_ID, at(D1, 19, 25)),
    ]

    report = _report(dia, [treino], checks)
    blocks = {b.block: b for b in report.workouts[0].blocks}

    assert blocks[Block.PREP].real_minutes is None
    assert blocks[Block.STRENGTH].real_minutes == 30.0
    assert blocks[Block.UNILATERAL_STABILITY].real_minutes is None
    assert blocks[Block.PREVENTION].real_minutes is None


def test_a_block_done_out_of_order_never_has_a_negative_duration(catalog: Catalog) -> None:
    """O búlgaro (unilateral) marcado antes da força: a fronteira de um bloco é o primeiro
    check de outro bloco que vem **depois, no relógio**, do primeiro check dele — não o
    bloco seguinte na ordem. Em 19/11 a força saiu com −11,5 min por um check desses (carona
    de 24/11/2026). Preparo 19:02 → 19:10 (8 min); unilateral 19:10 → 19:20 (10 min); força,
    última no relógio, até o fim (19:20 → 20:15 = 55 min); a soma segue do primeiro check ao
    fim (73 min)."""
    dia = day(
        Weekday.MONDAY,
        prescription(
            catalog, MOBILITY, block=Block.PREP, sets=2, range_min=10, range_max=12,
            rest_seconds=30,
        ),
        prescription(catalog, SQUAT),
        prescription(
            catalog,
            BULGARIAN,
            block=Block.UNILATERAL_STABILITY,
            sets=2,
            range_min=6,
            range_max=10,
            rest_seconds=60,
        ),
    )
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 20, 15))
    checks = [
        check(treino, MOBILITY_ID, at(D1, 19, 2)),
        check(treino, MOBILITY_ID, at(D1, 19, 6)),
        check(treino, BULGARIAN_ID, at(D1, 19, 10)),  # fora de ordem: antes da força
        check(treino, SQUAT_ID, at(D1, 19, 20)),
        check(treino, SQUAT_ID, at(D1, 19, 35)),
        check(treino, BULGARIAN_ID, at(D1, 19, 45)),
    ]

    report = _report(dia, [treino], checks)
    blocks = {b.block: b for b in report.workouts[0].blocks}

    assert all(block.real_minutes is None or block.real_minutes >= 0 for block in blocks.values())
    assert blocks[Block.PREP].real_minutes == 8.0
    assert blocks[Block.UNILATERAL_STABILITY].real_minutes == 10.0
    assert blocks[Block.STRENGTH].real_minutes == 55.0
    assert sum(
        block.real_minutes for block in blocks.values() if block.real_minutes is not None
    ) == pytest.approx(73.0)


def test_the_median_of_odd_intervals_is_not_the_mean(catalog: Catalog) -> None:
    """Intervalos de 60, 60 e 300 s: mediana 60, média 140 — a medida é a mediana (carona
    de 23/11/2026)."""
    dia = day(Weekday.MONDAY, prescription(catalog, SQUAT))
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 19, 30))
    checks = [
        check(treino, SQUAT_ID, at(D1, 19, 0)),
        check(treino, SQUAT_ID, at(D1, 19, 1)),
        check(treino, SQUAT_ID, at(D1, 19, 2)),
        check(treino, SQUAT_ID, at(D1, 19, 7)),
    ]

    report = _report(dia, [treino], checks)

    assert report.set_interval is not None
    assert report.set_interval.real_seconds == 60.0  # a média seria 140
    assert report.set_interval.samples == 3


def test_the_median_planned_follows_the_estimate_constants(catalog: Catalog) -> None:
    """O previsto por série lê os mesmos limites da estimativa (carona de 23/11/2026): sem o
    termo por série, o previsto volta ao trabalho + descanso; com 30 s, soma 30."""
    dia = day(Weekday.MONDAY, prescription(catalog, SQUAT))
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 20))
    checks = [
        check(treino, SQUAT_ID, at(D1, 19, 0)),
        check(treino, SQUAT_ID, at(D1, 19, 4)),
    ]

    without_overhead = build_duration_report(
        [treino],
        checks,
        day_plans={DAY_SEGUNDA: dia},
        wger_exercise_ids=WGER_IDS,
        limits=PlanLimits().overridden({"set_overhead_seconds": 0}),
    )
    with_thirty = build_duration_report(
        [treino],
        checks,
        day_plans={DAY_SEGUNDA: dia},
        wger_exercise_ids=WGER_IDS,
        limits=PlanLimits().overridden({"set_overhead_seconds": 30}),
    )

    assert without_overhead.set_interval is not None
    assert without_overhead.set_interval.planned_seconds == 138.0  # 48 + 90
    assert with_thirty.set_interval is not None
    assert with_thirty.set_interval.planned_seconds == 168.0  # 48 + 90 + 30
