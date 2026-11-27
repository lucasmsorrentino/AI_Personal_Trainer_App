"""A regra única da volta do mesociclo e das séries esperadas (T-170).

A volta sai da ordem das sessões da rotina (spec › «Estrutura do
mesociclo», revisão 45): começa volta nova quando o treino feito vem antes
do último feito na ordem, ou é o mesmo — perder um dia não perde o treino,
só o adia. A iteração gravada no log não decide a volta. Os esperados são
literais trabalhados à mão; o oráculo é a semana 1 real do Lucas (segunda
a quinta, sexta feita em 23/11), que dá volta 1 com 5 de 5.
"""

from __future__ import annotations

from datetime import date, timedelta

from coach.domain.vocab import Weekday
from coach.progress import ActivePlanVersion, build_progress, to_llm_text
from coach.progress.build import (
    TurnExpectation,
    session_turns,
    turn_and_expected_sets,
)
from tests.progress.conftest import (
    BENCH,
    BENCH_ID,
    DAY_QUA,
    DAY_QUI,
    DAY_SEG,
    DAY_SEX,
    DAY_TER,
    PULLUP,
    ROUTINE_ID,
    SQUAT,
    SQUAT_ID,
    WGER_IDS,
    at,
    day,
    logs_for,
    plan,
    prescription,
    serie,
    session,
)

START = date(2026, 10, 26)  # segunda-feira

#: Os dias do wger na ordem da sequência, para planos de 3, 4 e 5 treinos.
SEQUENCE_DAYS = (DAY_SEG, DAY_TER, DAY_QUA, DAY_QUI, DAY_SEX)


def _summary(catalog, plan_obj, sessions, logs, today, *, start=START):
    day_plans = {
        day_id: plan_obj.days[position]
        for position, day_id in enumerate(SEQUENCE_DAYS[: len(plan_obj.days)])
    }
    return build_progress(
        ActivePlanVersion(plan=plan_obj, wger_routine_id=ROUTINE_ID, start=start),
        sessions,
        logs,
        catalog,
        today,
        wger_exercise_ids=WGER_IDS,
        day_plans=day_plans,
    )


def test_the_turn_comes_from_the_order_of_the_sessions(catalog) -> None:
    """Segunda, terça e sexta da mesma semana do calendário: a volta muda
    quando o dia feito vem antes do anterior na ordem (a sexta repete a
    segunda e abre a volta 2), não pela data e nem pela iteração gravada
    no log, que aqui diz 9."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    segunda = session(DAY_SEG, at(date(2026, 10, 26)))
    terca = session(DAY_QUA, at(date(2026, 10, 27)))
    sexta = session(DAY_SEG, at(date(2026, 10, 30)))
    logs = [
        *logs_for(segunda, SQUAT_ID, [serie(10, 2, 60, iteration=9)]),
        *logs_for(terca, BENCH_ID, [serie(10, 2, 40, iteration=9)]),
        *logs_for(sexta, SQUAT_ID, [serie(10, 2, 60, iteration=9)]),
    ]

    summary = _summary(catalog, plan_obj, [segunda, terca, sexta], logs, date(2026, 10, 31))

    assert [line.turn for line in summary.workouts] == [1, 1, 2]
    assert summary.turns_elapsed == 2


def test_the_same_workout_done_again_opens_a_new_turn(catalog) -> None:
    """A regra da spec: o mesmo treino feito de novo também fecha uma volta
    e abre outra — duas seguidas na sequência são voltas 1 e 2."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    primeira = session(DAY_SEG, at(date(2026, 10, 26)))
    de_novo = session(DAY_SEG, at(date(2026, 10, 27)))

    turns = session_turns([primeira, de_novo], {DAY_SEG: plan_obj.days[0]})

    assert turns == {primeira.id: 1, de_novo.id: 2}


def test_a_session_outside_the_sequence_keeps_the_current_turn(catalog) -> None:
    """Sessão em dia fora da sequência (descanso, dia órfão): fica na volta
    corrente e não muda a ordem — o treino seguinte continua a sequência."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    segunda = session(DAY_SEG, at(date(2026, 10, 26)))
    fora_da_sequencia = session(999, at(date(2026, 10, 27)))
    quarta = session(DAY_QUA, at(date(2026, 10, 28)))

    turns = session_turns(
        [segunda, fora_da_sequencia, quarta],
        {DAY_SEG: plan_obj.days[0], DAY_QUA: plan_obj.days[1]},
    )

    assert turns == {segunda.id: 1, fora_da_sequencia.id: 1, quarta.id: 1}


def test_a_session_outside_the_sequence_is_not_a_done_workout(catalog) -> None:
    """A sessão em dia fora da sequência (descanso, dia órfão) não é treino
    feito da volta: feitos os três treinos do plano, a volta 1 fecha em 3/3 —
    nunca 4/3, a adesão não passa de feitos > planejados."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    segunda = session(DAY_SEG, at(date(2026, 10, 26)))
    quarta = session(DAY_QUA, at(date(2026, 10, 28)))
    sexta = session(DAY_SEX, at(date(2026, 10, 30)))
    descanso = session(999, at(date(2026, 10, 31)))  # sábado, fora da sequência
    logs = logs_for(descanso, SQUAT_ID, [serie(10, 2, 60)])

    summary = build_progress(
        ActivePlanVersion(plan=plan_obj, wger_routine_id=ROUTINE_ID, start=START),
        [segunda, quarta, sexta, descanso],
        logs,
        catalog,
        date(2026, 11, 1),
        wger_exercise_ids=WGER_IDS,
        day_plans={
            DAY_SEG: plan_obj.days[0],
            DAY_QUA: plan_obj.days[1],
            DAY_SEX: plan_obj.days[2],
        },
    )

    assert [(t.turn, t.planned, t.done, t.in_progress) for t in summary.turn_adherence] == [
        (1, 3, 3, False),
    ]
    assert "volta 1: 3/3" in to_llm_text(summary)


def test_a_missed_day_does_not_open_a_new_turn(catalog) -> None:
    """Segunda e terça feitas, o 3º treino pulado, o 4º feito na sexta: ele
    continua na volta 1 (pular um treino não abre volta); a segunda da semana
    seguinte é que abre a volta 2."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.TUESDAY, prescription(catalog, BENCH)),
        day(Weekday.WEDNESDAY, prescription(catalog, PULLUP)),
        day(Weekday.FRIDAY, prescription(catalog, SQUAT)),
    )
    segunda = session(DAY_SEG, at(date(2026, 10, 26)))
    terca = session(DAY_TER, at(date(2026, 10, 27)))
    quarto_treino = session(DAY_QUI, at(date(2026, 10, 30)))  # feito na sexta
    segunda_da_semana_seguinte = session(DAY_SEG, at(date(2026, 11, 2)))

    summary = _summary(
        catalog,
        plan_obj,
        [segunda, terca, quarto_treino, segunda_da_semana_seguinte],
        [],
        date(2026, 11, 3),
    )

    assert [line.turn for line in summary.workouts] == [1, 1, 1, 2]
    assert [(t.turn, t.planned, t.done, t.in_progress) for t in summary.turn_adherence] == [
        (1, 4, 3, False),
        (2, 4, 1, True),
    ]


def test_adherence_is_counted_per_turn(catalog) -> None:
    """O oráculo do aceite: a semana 1 real do Lucas, com a sexta feita em
    23/11 (atrasada; no calendário já seria outra semana) — tudo é volta 1,
    que fecha com 5 de 5 depois do treino de 23/11."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.TUESDAY, prescription(catalog, BENCH)),
        day(Weekday.WEDNESDAY, prescription(catalog, PULLUP)),
        day(Weekday.THURSDAY, prescription(catalog, SQUAT)),
        day(Weekday.FRIDAY, prescription(catalog, BENCH)),
    )
    start = date(2026, 11, 16)  # segunda-feira
    sessions = [
        session(DAY_SEG, at(date(2026, 11, 16))),
        session(DAY_TER, at(date(2026, 11, 17))),
        session(DAY_QUA, at(date(2026, 11, 18))),
        session(DAY_QUI, at(date(2026, 11, 19))),
        session(DAY_SEX, at(date(2026, 11, 23))),  # a sexta, atrasada
    ]

    summary = _summary(catalog, plan_obj, sessions, [], date(2026, 11, 23), start=start)

    assert summary.turns_elapsed == 1
    assert [(t.turn, t.planned, t.done, t.in_progress) for t in summary.turn_adherence] == [
        (1, 5, 5, False),
    ]
    assert "Adesão por volta: volta 1: 5/5" in to_llm_text(summary)


def test_the_turn_in_progress_is_not_a_miss(catalog) -> None:
    """Um treino feito da sequência de 3: a volta 1 está em andamento — a
    linha de adesão diz «em andamento», não 1/3, porque atraso não é falta."""
    plan_obj = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, BENCH)),
        day(Weekday.FRIDAY, prescription(catalog, PULLUP)),
    )
    treino = session(DAY_SEG, at(START))
    logs = logs_for(treino, 615, [serie(10, 2, 60)])

    summary = _summary(catalog, plan_obj, [treino], logs, date(2026, 10, 27))

    (adherence,) = summary.turn_adherence
    assert (adherence.turn, adherence.planned, adherence.done, adherence.in_progress) == (
        1, 3, 1, True,
    )
    text = to_llm_text(summary)
    assert "Adesão por volta: volta 1: em andamento" in text
    assert "volta 1: 1/3" not in text


def test_the_last_turn_is_the_recalibration(catalog) -> None:
    """Plano de 5 voltas de progressão: a 6ª volta é a recalibração — o mesmo
    dia feito pela 6ª vez espera metade das séries (2, não 3), ainda que a
    iteração gravada no log diga 1. A data não decide: 23/11 seria a 5ª
    semana do calendário."""
    plan_obj = plan(day(Weekday.MONDAY, prescription(catalog, SQUAT, sets=3)), weeks=5)
    sessions = [session(DAY_SEG, at(START + timedelta(days=7 * n))) for n in range(6)]
    logs = [
        serie_log
        for treino in sessions
        for serie_log in logs_for(treino, SQUAT_ID, [serie(10, 2, 60, iteration=1)])
    ]

    summary = _summary(catalog, plan_obj, sessions, logs, date(2026, 11, 23))

    squat = next(b for b in summary.exercises if b.exercise_id == SQUAT)
    assert (squat.sets_done, squat.sets_planned) == (6, 17)  # 5 × 3 cheias + 2 na última
    assert summary.turns_elapsed == 6


def test_progression_turn_expects_the_full_sets(catalog) -> None:
    day_exercises = (prescription(catalog, SQUAT, sets=4), prescription(catalog, BENCH, sets=3))

    assert turn_and_expected_sets(5, day_exercises, 5) == TurnExpectation(turn=5, sets=7)
    assert turn_and_expected_sets(1, day_exercises, 5) == TurnExpectation(turn=1, sets=7)


def test_recalibration_turn_expects_half_the_sets_rounded_up(catalog) -> None:
    day_exercises = (prescription(catalog, SQUAT, sets=4), prescription(catalog, BENCH, sets=3))

    result = turn_and_expected_sets(6, day_exercises, 5)

    # metade de 4 = 2; metade de 3 arredondada para cima = 2
    assert result == TurnExpectation(turn=6, sets=4)


def test_a_day_without_exercises_expects_no_sets() -> None:
    assert turn_and_expected_sets(2, (), 5) == TurnExpectation(turn=2, sets=0)
