"""``build_progress`` (T-071): o resumo determinístico, sem I/O, do plano em vigor.

Cada regra do aceite tem o seu teste: adesão, versão estimada, topo de faixa,
estagnação, 1RM de Epley com ``reps + RIR``, órfão, fora do plano e RIR médio.
Os esperados são trabalhados à mão a partir da spec e do plano de teste.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from coach.domain.vocab import Weekday, WorkoutVersion
from coach.mapping.notes import EntrySide
from coach.progress import ActivePlanVersion, build_progress, to_llm_text
from coach.progress.alternatives import reattribute_alternative_logs
from coach.progress.sides import SideEntry, pair_side_logs
from tests.progress.conftest import (
    BENCH,
    BENCH_ID,
    DAY_QUA,
    DAY_SEG,
    DAY_SEX,
    DEADBUG_ID,
    PLANK,
    PLANK_ID,
    PULLUP,
    PULLUP_ID,
    ROUTINE_ID,
    SQUAT,
    SQUAT_ID,
    WGER_IDS,
    at,
    day,
    log,
    logs_for,
    plan,
    prescription,
    serie,
    session,
)

START = date(2026, 10, 26)  # segunda-feira

LUNGE = UUID("8a3e08ab-4e97-4aee-897a-60d8693b9b43")  # Agachamento em passada com halteres
LUNGE_ID = 305
LEFT_ENTRY, RIGHT_ENTRY = 31, 32
SLOT = 7

#: O mapa das entradas de lado do afundo, como ``entry_sides`` montaria.
SIDES = {
    LEFT_ENTRY: SideEntry(side=EntrySide.LEFT, slot=SLOT, exercise=LUNGE_ID),
    RIGHT_ENTRY: SideEntry(side=EntrySide.RIGHT, slot=SLOT, exercise=LUNGE_ID),
}

#: O mapa de ids com o afundo, que o catálogo mini não traz em ``WGER_IDS``.
IDS_WITH_LUNGE = {**WGER_IDS, LUNGE_ID: LUNGE}


def _summary(
    catalog,
    plan_obj,
    sessions,
    logs,
    today,
    *,
    day_plans=None,
    ids=None,
    side_balances=(),
    alternative_uses=(),
):
    return build_progress(
        ActivePlanVersion(plan=plan_obj, wger_routine_id=ROUTINE_ID, start=START),
        sessions,
        logs,
        catalog,
        today,
        wger_exercise_ids=ids or WGER_IDS,
        day_plans=day_plans
        or {DAY_SEG: plan_obj.days[0], DAY_QUA: plan_obj.days[1], DAY_SEX: plan_obj.days[2]},
        side_balances=side_balances,
        alternative_uses=alternative_uses,
    )


def _balance(summary, exercise_id):
    found = [b for b in summary.exercises if b.exercise_id == exercise_id]
    assert found, f"exercício {exercise_id} deveria ter balanço"
    return found[0]


def test_period_and_turn_adherence_count_done_against_planned(catalog) -> None:
    """3 treinos na sequência; 2 feitos na volta 1 e 1 na volta 2, ainda em
    andamento — a volta vem da ordem das sessões, não do calendário."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    sessions = [
        session(DAY_SEG, at(date(2026, 10, 26))),
        session(DAY_QUA, at(date(2026, 10, 28))),
        session(DAY_SEG, at(date(2026, 11, 2))),
    ]
    today = date(2026, 11, 4)

    summary = _summary(catalog, plan_obj, sessions, [], today)

    assert (summary.plan_start, summary.today, summary.turns_elapsed) == (START, today, 2)
    assert [(w.turn, w.planned, w.done, w.in_progress) for w in summary.turn_adherence] == [
        (1, 3, 2, False),
        (2, 3, 1, True),
    ]


def test_workout_line_brings_date_plan_day_and_impression(catalog) -> None:
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT), prescription(catalog, BENCH)),
        day(Weekday.WEDNESDAY, prescription(catalog, PULLUP)),
        day(Weekday.FRIDAY, prescription(catalog, BENCH)),
    )
    treino = session(DAY_SEG, at(START), impression="4", notes="segredo da sessao")
    logs = logs_for(treino, SQUAT_ID, [serie(10, 2, 60)])

    summary = _summary(catalog, plan_obj, [treino], logs, START)

    (line,) = summary.workouts
    assert line.date == START
    assert line.planned_weekday == Weekday.MONDAY
    assert (line.exercises_done, line.exercises_planned) == (1, 2)
    assert line.impression == "4"
    assert line.notes == "segredo da sessao"


def test_workout_line_carries_the_session_notes(catalog) -> None:
    """A anotação da sessão entra na linha do treino, normalizada: quebras de
    linha e sequências de espaços viram um espaço só, sem espaço nas pontas."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino = session(DAY_SEG, at(START), notes="  não achei o bosu\nfiz sem  apoio  ")
    logs = logs_for(treino, SQUAT_ID, [serie(10, 2, 60)])

    summary = _summary(catalog, plan_obj, [treino], logs, START)

    (line,) = summary.workouts
    assert line.notes == "não achei o bosu fiz sem apoio"


def test_workout_line_without_notes_has_empty_notes(catalog) -> None:
    """Sessão sem anotação, ou com anotação só de espaços, dá «»."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    sem_nota = session(DAY_SEG, at(START), notes="")
    so_espacos = session(DAY_QUA, at(date(2026, 10, 28)), notes="  \n ")
    logs = [
        *logs_for(sem_nota, SQUAT_ID, [serie(10, 2, 60)]),
        *logs_for(so_espacos, BENCH_ID, [serie(10, 2, 40)]),
    ]

    summary = _summary(catalog, plan_obj, [sem_nota, so_espacos], logs, date(2026, 10, 28))

    assert [line.notes for line in summary.workouts] == ["", ""]


def test_estimated_version_is_the_largest_with_every_exercise_logged(catalog) -> None:
    """Curta completa vence média incompleta: fica a maior versão inteira."""
    plan_obj = plan(
        day(
            Weekday.MONDAY,
            prescription(catalog, SQUAT, version=WorkoutVersion.SHORT),
            prescription(catalog, BENCH, version=WorkoutVersion.MEDIUM),
            prescription(catalog, PULLUP, version=WorkoutVersion.FULL),
        ),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    completa = session(DAY_SEG, at(date(2026, 10, 26)))
    media = session(DAY_SEG, at(date(2026, 11, 2)))
    curta = session(DAY_SEG, at(date(2026, 11, 9)))
    logs = [
        *logs_for(completa, SQUAT_ID, [serie(10, 2, 60)]),
        *logs_for(completa, BENCH_ID, [serie(10, 2, 40)]),
        *logs_for(completa, PULLUP_ID, [serie(8, 2, 10)]),
        *logs_for(media, SQUAT_ID, [serie(10, 2, 60)]),
        *logs_for(media, BENCH_ID, [serie(10, 2, 40)]),
        *logs_for(curta, SQUAT_ID, [serie(10, 2, 60)]),
    ]

    summary = _summary(catalog, plan_obj, [completa, media, curta], logs, date(2026, 11, 10))

    assert [line.estimated_version for line in summary.workouts] == [
        WorkoutVersion.FULL,
        WorkoutVersion.MEDIUM,
        WorkoutVersion.SHORT,
    ]


def test_balance_uses_the_prescription_of_each_day(catalog) -> None:
    """A mesma UUID com faixas diferentes em dias diferentes: cada treino é
    avaliado pela prescrição do próprio dia, e as séries planejadas somam as
    dos dois dias (3 + 2 = 5, não 3 + 3)."""
    plan_obj = plan(
        day(
            Weekday.MONDAY,
            prescription(catalog, SQUAT, sets=3, range_min=8, range_max=12, target_rir=2),
        ),
        day(
            Weekday.WEDNESDAY,
            prescription(catalog, SQUAT, sets=2, range_min=15, range_max=20, target_rir=2),
        ),
        day(Weekday.FRIDAY, prescription(catalog, BENCH)),
    )
    segunda = session(DAY_SEG, at(date(2026, 10, 26)))
    quarta = session(DAY_QUA, at(date(2026, 10, 28)))
    logs = [
        # 3 séries de 12: topo da faixa da segunda (8–12) no RIR alvo
        *logs_for(segunda, SQUAT_ID, [serie(12, 2, 60), serie(12, 2, 60), serie(12, 2, 60)]),
        # 2 séries de 12: abaixo do piso da faixa da quarta (15–20)
        *logs_for(quarta, SQUAT_ID, [serie(12, 2, 60), serie(12, 2, 60)]),
    ]

    summary = _summary(catalog, plan_obj, [segunda, quarta], logs, date(2026, 11, 2))

    squat = _balance(summary, SQUAT)
    assert (squat.sets_done, squat.sets_planned) == (5, 5)
    assert squat.times_at_range_top == 1  # só a segunda; na quarta, 12 não é topo de 15–20
    assert squat.times_below_floor == 1  # a quarta, pelo piso do dia dela


def test_skipped_exercise_keeps_the_planned_sets_of_its_day(catalog) -> None:
    """Exercício prescrito e pulado no treino: 0 séries feitas contra as 3
    planejadas daquele treino — o denominador não pode sumir (0/0)."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=3), prescription(catalog, BENCH)),
        day(Weekday.WEDNESDAY, prescription(catalog, PULLUP)),
        day(Weekday.FRIDAY, prescription(catalog, BENCH)),
    )
    treino = session(DAY_SEG, at(START))
    logs = logs_for(treino, BENCH_ID, [serie(10, 2, 40)])  # só o supino foi feito

    summary = _summary(catalog, plan_obj, [treino], logs, START)

    squat = _balance(summary, SQUAT)
    assert (squat.sets_done, squat.sets_planned) == (0, 3)


def test_range_top_counts_only_when_every_set_hits_top_at_target_rir(catalog) -> None:
    """Topo conta quando todas as séries da sessão batem o teto no RIR alvo."""
    plan_obj = plan(
        day(
            Weekday.MONDAY,
            prescription(catalog, SQUAT, range_min=8, range_max=12, target_rir=2),
        ),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    no_topo = session(DAY_SEG, at(date(2026, 10, 26)))
    quase = session(DAY_SEG, at(date(2026, 11, 2)))
    folgado = session(DAY_SEG, at(date(2026, 11, 9)))
    logs = [
        *logs_for(no_topo, SQUAT_ID, [serie(12, 2, 60), serie(12, 1, 60)]),
        *logs_for(quase, SQUAT_ID, [serie(12, 2, 60), serie(11, 2, 60)]),
        # topo com reserva sobrando (RIR 3 > alvo 2) não é «no RIR alvo»
        *logs_for(folgado, SQUAT_ID, [serie(12, 3, 60), serie(12, 3, 60)]),
    ]

    summary = _summary(catalog, plan_obj, [no_topo, quase, folgado], logs, date(2026, 11, 10))

    assert _balance(summary, SQUAT).times_at_range_top == 1


def test_stagnated_marks_two_consecutive_sessions_below_floor_only(catalog) -> None:
    """Duas sessões seguidas abaixo do piso marcam; uma isolada, não."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT), prescription(catalog, BENCH)),
        day(Weekday.WEDNESDAY, prescription(catalog, PULLUP)),
        day(Weekday.FRIDAY, prescription(catalog, SQUAT)),
    )
    primeira = session(DAY_SEG, at(date(2026, 10, 26)))
    segunda = session(DAY_SEG, at(date(2026, 11, 2)))
    terceira = session(DAY_SEG, at(date(2026, 11, 9)))
    logs = [
        # agachamento: as duas últimas abaixo do piso (média < 8) → estagnado
        *logs_for(primeira, SQUAT_ID, [serie(10, 2, 60), serie(10, 2, 60)]),
        *logs_for(segunda, SQUAT_ID, [serie(6, 0, 60), serie(7, 0, 60)]),
        *logs_for(terceira, SQUAT_ID, [serie(6, 0, 60), serie(6, 0, 60)]),
        # supino: só a última abaixo do piso → não marca
        *logs_for(primeira, BENCH_ID, [serie(12, 2, 40), serie(12, 2, 40)]),
        *logs_for(segunda, BENCH_ID, [serie(11, 2, 40), serie(12, 2, 40)]),
        *logs_for(terceira, BENCH_ID, [serie(6, 1, 40), serie(6, 1, 40)]),
    ]

    summary = _summary(catalog, plan_obj, [primeira, segunda, terceira], logs, date(2026, 11, 10))

    squat = _balance(summary, SQUAT)
    bench = _balance(summary, BENCH)
    assert (squat.stagnated, squat.times_below_floor) == (True, 2)
    assert (bench.stagnated, bench.times_below_floor) == (False, 1)


def test_estimated_1rm_uses_epley_with_reps_plus_rir_and_drops_deep_reserves(catalog) -> None:
    """60 kg × (1 + (8+2)/30) = 80 kg à mão; série com RIR 5 fica fora."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=3)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    primeira = session(DAY_SEG, at(date(2026, 10, 26)))
    ultima = session(DAY_SEG, at(date(2026, 11, 2)))
    logs = [
        # válida: 60 kg, 8 reps, RIR 2 → Epley 60 × (1 + 10/30) = 80,0
        *logs_for(primeira, SQUAT_ID, [serie(8, 2, 60)]),
        # fora do cálculo: RIR 5 é mais de 4 na reserva (spec › Limites que a IA não fura)
        *logs_for(primeira, SQUAT_ID, [serie(3, 5, 100)]),
        # 62,5 kg × (1 + 10/30) = 83,3
        *logs_for(ultima, SQUAT_ID, [serie(8, 2, 62.5)]),
    ]

    summary = _summary(catalog, plan_obj, [primeira, ultima], logs, date(2026, 11, 3))

    squat = _balance(summary, SQUAT)
    assert squat.first_1rm == Decimal("80.0")
    assert squat.last_1rm == Decimal("83.3")
    assert squat.trend_1rm == "subindo"


def test_workout_without_eligible_set_leaves_its_1rm_absent_at_the_edges(catalog) -> None:
    """O 1RM é do primeiro e do último treino, não do primeiro com dado
    válido: extremo sem série elegível fica ausente e a tendência, sem_dado."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=3)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    primeira = session(DAY_SEG, at(date(2026, 10, 26)))
    meio = session(DAY_SEG, at(date(2026, 11, 2)))
    ultima = session(DAY_SEG, at(date(2026, 11, 9)))
    logs = [
        # válida: 60 kg, 8 reps, RIR 2 → Epley 60 × (1 + 10/30) = 80,0
        *logs_for(primeira, SQUAT_ID, [serie(8, 2, 60)]),
        # 62,5 kg × (1 + 10/30) = 83,3
        *logs_for(meio, SQUAT_ID, [serie(8, 2, 62.5)]),
        # fora do cálculo: RIR 5 é mais de 4 na reserva (spec › Limites que a IA não fura)
        *logs_for(ultima, SQUAT_ID, [serie(3, 5, 100)]),
    ]

    summary = _summary(catalog, plan_obj, [primeira, meio, ultima], logs, date(2026, 11, 10))

    squat = _balance(summary, SQUAT)
    assert squat.first_1rm == Decimal("80.0")
    assert squat.last_1rm is None  # o último treino não tem série elegível
    assert squat.trend_1rm == "sem_dado"  # não herda o 83,3 do meio


def test_first_workout_without_eligible_set_leaves_first_1rm_absent(catalog) -> None:
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=3)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    primeira = session(DAY_SEG, at(date(2026, 10, 26)))
    meio = session(DAY_SEG, at(date(2026, 11, 2)))
    ultima = session(DAY_SEG, at(date(2026, 11, 9)))
    logs = [
        # fora do cálculo: RIR 5
        *logs_for(primeira, SQUAT_ID, [serie(3, 5, 100)]),
        *logs_for(meio, SQUAT_ID, [serie(8, 2, 60)]),  # 80,0
        *logs_for(ultima, SQUAT_ID, [serie(8, 2, 62.5)]),  # 83,3
    ]

    summary = _summary(catalog, plan_obj, [primeira, meio, ultima], logs, date(2026, 11, 10))

    squat = _balance(summary, SQUAT)
    assert squat.first_1rm is None  # o primeiro treino não tem série elegível
    assert squat.last_1rm == Decimal("83.3")
    assert squat.trend_1rm == "sem_dado"


def test_no_eligible_set_at_the_edges_leaves_both_1rm_absent(catalog) -> None:
    """RIR 5 num extremo e peso fora do kg no outro: nada de 1RM emprestado
    do treino do meio."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=3)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    primeira = session(DAY_SEG, at(date(2026, 10, 26)))
    meio = session(DAY_SEG, at(date(2026, 11, 2)))
    ultima = session(DAY_SEG, at(date(2026, 11, 9)))
    logs = [
        # fora do cálculo: RIR 5
        *logs_for(primeira, SQUAT_ID, [serie(3, 5, 100)]),
        *logs_for(meio, SQUAT_ID, [serie(8, 2, 60)]),  # 80,0, só no meio
        # fora do cálculo: peso em libras (weight_unit 2), não em kg
        log(
            ultima.id, SQUAT_ID, when=ultima.datetime_start, reps=8, rir=2, weight=135,
            weight_unit=2,
        ),
    ]

    summary = _summary(catalog, plan_obj, [primeira, meio, ultima], logs, date(2026, 11, 10))

    squat = _balance(summary, SQUAT)
    assert (squat.first_1rm, squat.last_1rm) == (None, None)
    assert squat.trend_1rm == "sem_dado"


def test_seconds_exercise_has_no_1rm_and_counts_sets_and_time(catalog) -> None:
    """Prancha (segundos): sem_dado de 1RM; contam séries e o tempo somado."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(
            Weekday.FRIDAY,
            prescription(catalog, PLANK, sets=3, range_min=30, range_max=60, target_rir=0),
        ),
    )
    treino = session(DAY_SEX, at(date(2026, 10, 30)))
    logs = [
        log(treino.id, PLANK_ID, when=treino.datetime_start, reps=45, unit=3),
        log(treino.id, PLANK_ID, when=treino.datetime_start, reps=60, unit=3),
    ]

    summary = _summary(catalog, plan_obj, [treino], logs, date(2026, 11, 2))

    plank = _balance(summary, PLANK)
    assert (plank.sets_done, plank.sets_planned) == (2, 3)
    assert plank.total_seconds == Decimal(105)
    assert plank.first_1rm is None and plank.last_1rm is None
    assert plank.trend_1rm == "sem_dado"
    assert plank.times_at_range_top is None and plank.times_below_floor is None


def test_orphan_log_is_ignored_and_counted(catalog) -> None:
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=3)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino = session(DAY_SEG, at(START))
    linked = logs_for(treino, SQUAT_ID, [serie(8, 2, 60)])
    orphan = log(
        treino.id,
        SQUAT_ID,
        when=treino.datetime_start + timedelta(hours=2),
        reps=10,
        weight=40,
        routine=None,
        slot_entry=None,
    )

    summary = _summary(catalog, plan_obj, [treino], [*linked, orphan], START)

    assert summary.ignored_orphan_logs == 1
    assert _balance(summary, SQUAT).sets_done == 1


def test_off_plan_exercise_is_listed_with_its_sets(catalog) -> None:
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino = session(DAY_SEG, at(START))
    logs = [
        *logs_for(treino, SQUAT_ID, [serie(8, 2, 60), serie(8, 2, 60)]),
        *logs_for(treino, DEADBUG_ID, [serie(10, 2), serie(10, 2), serie(10, 2)]),
    ]

    summary = _summary(catalog, plan_obj, [treino], logs, START)

    assert [(o.name, o.sets) for o in summary.off_plan] == [("Dead bug", 3)]
    assert [b.exercise_id for b in summary.exercises] == [SQUAT, BENCH, PULLUP]


def test_average_rir_reported_against_target(catalog) -> None:
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, target_rir=2)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino = session(DAY_SEG, at(START))
    logs = logs_for(treino, SQUAT_ID, [serie(8, 2, 60), serie(8, 3, 60)])

    summary = _summary(catalog, plan_obj, [treino], logs, START)

    squat = _balance(summary, SQUAT)
    assert squat.average_rir == Decimal("2.5")
    assert squat.target_rir == 2


# --- T-076: a versão do treino define o que estava planejado nele ----------------


def test_exercise_outside_session_version_is_not_planned_there(catalog) -> None:
    """A sonda da revisão do T-071: na segunda, o supino é da curta, a barra
    fixa da média e o agachamento da completa. No treino 1 os três foram
    feitos (versão completa); no treino 2, só o supino (versão curta). O
    agachamento, de fora da curta, não é treino, nem pulado, nem denominador
    — e o 1RM guarda a tendência pelos treinos em que houve série."""
    plan_obj = plan(
        day(
            Weekday.MONDAY,
            prescription(catalog, BENCH, version=WorkoutVersion.SHORT),
            prescription(catalog, PULLUP, version=WorkoutVersion.MEDIUM),
            prescription(catalog, SQUAT, version=WorkoutVersion.FULL, sets=3),
        ),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino1 = session(DAY_SEG, at(date(2026, 10, 26)))
    treino2 = session(DAY_SEG, at(date(2026, 11, 2)))
    logs = [
        *logs_for(treino1, BENCH_ID, [serie(10, 2, 40)]),
        *logs_for(treino1, PULLUP_ID, [serie(8, 2, 10)]),
        *logs_for(treino1, SQUAT_ID, [serie(8, 2, 60)] * 3),  # Epley 80,0
        *logs_for(treino2, BENCH_ID, [serie(10, 2, 40)]),
    ]

    summary = _summary(catalog, plan_obj, [treino1, treino2], logs, date(2026, 11, 3))

    squat = _balance(summary, SQUAT)
    assert squat.workouts == (date(2026, 10, 26),)  # o treino 2 não contou
    assert (squat.sets_done, squat.sets_planned) == (3, 3)  # fora do denominador
    assert (squat.first_1rm, squat.last_1rm) == (Decimal("80.0"), Decimal("80.0"))
    assert squat.trend_1rm == "estavel"  # a tendência não sumiu com o treino curto
    pullup = _balance(summary, PULLUP)  # a barra fixa, da média, tem a mesma sorte
    assert pullup.workouts == (date(2026, 10, 26),)
    assert (pullup.sets_done, pullup.sets_planned) == (1, 3)
    bench = _balance(summary, BENCH)  # o supino, da curta, conta nos dois treinos
    assert bench.workouts == (date(2026, 10, 26), date(2026, 11, 2))
    assert (bench.sets_done, bench.sets_planned) == (2, 6)


def test_skipped_exercise_inside_version_counts_as_skipped_not_as_workout(
    catalog,
) -> None:
    """Exercício do próprio escopo do treino, sem série: é pulado — conta no
    denominador e aparece como pulado no texto —, mas não conta como treino
    feito e não é extremo do 1RM."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=3), prescription(catalog, BENCH)),
        day(Weekday.WEDNESDAY, prescription(catalog, PULLUP)),
        day(Weekday.FRIDAY, prescription(catalog, BENCH)),
    )
    treino1 = session(DAY_SEG, at(date(2026, 10, 26)))
    treino2 = session(DAY_SEG, at(date(2026, 11, 2)))
    logs = [
        *logs_for(treino1, SQUAT_ID, [serie(8, 2, 60)] * 3),  # Epley 80,0
        *logs_for(treino1, BENCH_ID, [serie(10, 2, 40)]),
        *logs_for(treino2, BENCH_ID, [serie(10, 2, 40)]),  # agachamento pulado
    ]

    summary = _summary(catalog, plan_obj, [treino1, treino2], logs, date(2026, 11, 3))
    squat = _balance(summary, SQUAT)

    assert squat.workouts == (date(2026, 10, 26),)  # pulado não é treino feito
    assert (squat.sets_done, squat.sets_planned) == (3, 6)  # mas conta no denominador
    assert (squat.first_1rm, squat.last_1rm) == (Decimal("80.0"), Decimal("80.0"))
    assert squat.trend_1rm == "estavel"  # o pulado não vira extremo ausente
    assert "3/6 séries" in to_llm_text(summary)  # e aparece como pulado no texto


def test_one_rm_extremes_ignore_sessions_without_sets(catalog) -> None:
    """Os extremos do 1RM são o primeiro e o último treino com série do
    exercício: sessões puladas nas pontas não roubam o lugar do extremo nem
    apagam a tendência."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=3), prescription(catalog, BENCH)),
        day(Weekday.WEDNESDAY, prescription(catalog, PULLUP)),
        day(Weekday.FRIDAY, prescription(catalog, BENCH)),
    )
    pulado_antes = session(DAY_SEG, at(date(2026, 10, 26)))
    primeiro = session(DAY_SEG, at(date(2026, 11, 2)))
    ultimo = session(DAY_SEG, at(date(2026, 11, 9)))
    pulado_depois = session(DAY_SEG, at(date(2026, 11, 16)))
    logs = [
        *logs_for(pulado_antes, BENCH_ID, [serie(10, 2, 40)]),
        *logs_for(primeiro, SQUAT_ID, [serie(8, 2, 60)] * 3),  # Epley 80,0
        *logs_for(ultimo, SQUAT_ID, [serie(8, 2, 62.5)] * 3),  # Epley 83,3
        *logs_for(pulado_depois, BENCH_ID, [serie(10, 2, 40)]),
    ]

    summary = _summary(
        catalog, plan_obj, [pulado_antes, primeiro, ultimo, pulado_depois], logs, date(2026, 11, 17)
    )
    squat = _balance(summary, SQUAT)

    assert squat.workouts == (date(2026, 11, 2), date(2026, 11, 9))
    assert (squat.sets_done, squat.sets_planned) == (6, 12)  # os pulados ficam no denominador
    assert (squat.first_1rm, squat.last_1rm) == (Decimal("80.0"), Decimal("83.3"))
    assert squat.trend_1rm == "subindo"


# --- T-080: a linha de treino segue a versão treinada ----------------------------


def test_workout_line_counts_exercises_of_trained_version(catalog) -> None:
    """A sonda da revisão do T-076: no dia com o supino da curta, a barra fixa
    da média e o agachamento da completa, o treino 2 tem só o supino — a linha
    diz 1/1 exercício, versão curta, sem sugerir que algo ficou para trás."""
    plan_obj = plan(
        day(
            Weekday.MONDAY,
            prescription(catalog, BENCH, version=WorkoutVersion.SHORT),
            prescription(catalog, PULLUP, version=WorkoutVersion.MEDIUM),
            prescription(catalog, SQUAT, version=WorkoutVersion.FULL, sets=3),
        ),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino1 = session(DAY_SEG, at(date(2026, 10, 26)))
    treino2 = session(DAY_SEG, at(date(2026, 11, 2)))
    logs = [
        *logs_for(treino1, BENCH_ID, [serie(10, 2, 40)]),
        *logs_for(treino1, PULLUP_ID, [serie(8, 2, 10)]),
        *logs_for(treino1, SQUAT_ID, [serie(8, 2, 60)] * 3),
        *logs_for(treino2, BENCH_ID, [serie(10, 2, 40)]),
    ]

    summary = _summary(catalog, plan_obj, [treino1, treino2], logs, date(2026, 11, 3))
    text = to_llm_text(summary)

    primeira, segunda = summary.workouts
    assert (primeira.exercises_done, primeira.exercises_planned) == (3, 3)
    assert (segunda.exercises_done, segunda.exercises_planned) == (1, 1)
    assert "3/3 exercícios, versão completa" in text  # plural no treino inteiro
    assert "1/1 exercício, versão curta" in text  # singular no treino curto


def test_workout_line_without_estimated_version_counts_whole_day(catalog) -> None:
    """Guarda (nasce verde): sem versão estimada o treino não encurtou nada —
    a linha conta o dia inteiro e não marca nada além da versão."""
    plan_obj = plan(
        day(
            Weekday.MONDAY,
            prescription(catalog, BENCH, version=WorkoutVersion.SHORT),
            prescription(catalog, PULLUP, version=WorkoutVersion.MEDIUM),
        ),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino = session(DAY_SEG, at(START))
    logs = logs_for(treino, PULLUP_ID, [serie(8, 2, 10)])  # o supino da curta ficou sem série

    summary = _summary(catalog, plan_obj, [treino], logs, START)

    (line,) = summary.workouts
    assert line.estimated_version is None
    assert (line.exercises_done, line.exercises_planned) == (1, 2)
    assert "além da versão" not in to_llm_text(summary)


# --- T-123: lados e alternativas na conta ------------------------------------------


def _side_sets(treino, left, right, *, weight=None):
    """Séries de lado do afundo numa sessão: as da esquerda e as da direita,
    pela ordem, com o peso de cada lado quando dado (``(esquerda, direita)``)."""
    left_weight, right_weight = weight if weight is not None else (None, None)
    logs, minute = [], 0
    for reps in left:
        logs.append(
            log(
                treino.id,
                LUNGE_ID,
                when=treino.datetime_start.replace(minute=minute),
                slot_entry=LEFT_ENTRY,
                reps=reps,
                weight=left_weight,
            )
        )
        minute += 1
    for reps in right:
        logs.append(
            log(
                treino.id,
                LUNGE_ID,
                when=treino.datetime_start.replace(minute=minute),
                slot_entry=RIGHT_ENTRY,
                reps=reps,
                weight=right_weight,
            )
        )
        minute += 1
    return logs


def _lunge_plan(catalog, *, sets=3):
    return plan(
        day(Weekday.MONDAY, prescription(catalog, LUNGE, sets=sets)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )


def test_three_sets_per_side_count_as_three_sets(catalog) -> None:
    """Três séries de cada lado do afundo: o balanço traz **3** séries feitas —
    a série dos dois lados é uma (RF-06) — e o texto diz 3/3."""
    treino = session(DAY_SEG, at(START))
    sets = _side_sets(treino, left=[8, 8, 8], right=[10, 10, 10])
    paired, balances = pair_side_logs(sets, SIDES)

    summary = _summary(
        catalog, _lunge_plan(catalog), [treino], paired, START, ids=IDS_WITH_LUNGE,
        side_balances=balances,
    )

    assert _balance(summary, LUNGE).sets_done == 3
    assert "3/3 séries" in to_llm_text(summary)


def test_an_unpaired_side_set_is_not_a_done_set(catalog) -> None:
    """Duas da esquerda, uma da direita: só 1 série conta como feita — a segunda
    da esquerda, sem par, não conta."""
    treino = session(DAY_SEG, at(START))
    sets = _side_sets(treino, left=[10, 10], right=[10])
    paired, balances = pair_side_logs(sets, SIDES)

    summary = _summary(
        catalog, _lunge_plan(catalog, sets=1), [treino], paired, START, ids=IDS_WITH_LUNGE,
        side_balances=balances,
    )

    assert _balance(summary, LUNGE).sets_done == 1


def test_a_set_done_with_the_alternative_counts_for_the_planned_exercise(catalog) -> None:
    """A série feita com o Dead bug na entrada do agachamento volta ao
    agachamento: 1/3 séries no balanço dele, 1/1 exercício na linha do treino —
    e nada de «Fora do plano»."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino = session(DAY_SEG, at(START))
    swapped = log(treino.id, DEADBUG_ID, when=treino.datetime_start, reps=10, slot_entry=25)
    logs, uses = reattribute_alternative_logs([swapped], {25: SQUAT_ID})

    summary = _summary(catalog, plan_obj, [treino], logs, START, alternative_uses=uses)

    assert _balance(summary, SQUAT).sets_done == 1
    text = to_llm_text(summary)
    assert "- 26/10 (segunda): 1/1 exercício" in text
    assert "Fora do plano: Dead bug" not in text
