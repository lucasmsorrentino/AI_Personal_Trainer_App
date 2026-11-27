"""``wellness_by_session``: cada medição vai para a sessão certa.

Costura: a função pública, com sessões e entradas construídas à mão. A regra
é do fuso: o dia local é em ``America/Sao_Paulo`` (SPEC-005), mesmo que a
medição chegue noutro fuso — uma medição às 23:30 de São Paulo é o dia
seguinte em UTC, e continua no dia certo.
"""

from datetime import UTC, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from coach.wellness import (
    CheckIn,
    Moment,
    Pain,
    WellnessEntry,
    WellnessKind,
    wellness_by_session,
)
from coach.wger.models import WorkoutSession

TZ = ZoneInfo("America/Sao_Paulo")


def _session(routine: int, start: datetime, end: datetime | None = None) -> WorkoutSession:
    return WorkoutSession(
        id=uuid4(),
        routine=routine,
        day=21,
        datetime_start=start,
        datetime_end=end,
        impression="3",
        notes="",
    )


def _entry(
    kind: WellnessKind,
    moment: Moment,
    date: datetime,
    value: int,
    routine: int = 7,
    **extra: object,
) -> WellnessEntry:
    return WellnessEntry(
        kind=kind, moment=moment, value=value, routine=routine, day=21, date=date, **extra
    )


def test_entry_goes_to_the_session_of_the_same_local_day_and_routine() -> None:
    """Medição às 23:30 de São Paulo (dia seguinte em UTC) fica no dia certo;
    sessão de outra rotina, mesmo dia, não recebe."""
    session = _session(7, datetime(2026, 11, 18, 19, 0, tzinfo=TZ))
    other_routine = _session(8, datetime(2026, 11, 18, 19, 0, tzinfo=TZ))
    late = _entry(
        WellnessKind.SLEEP,
        Moment.PRE,
        datetime(2026, 11, 19, 2, 30, tzinfo=UTC),  # 18/11 23:30 em São Paulo
        4,
    )

    by_session = wellness_by_session([other_routine, session], [late], TZ)

    assert list(by_session) == [session.id]
    assert by_session[session.id].check_in == CheckIn(sleep=4)


def test_a_session_given_in_utc_belongs_to_its_local_day() -> None:
    """Sessão às 22:30 de São Paulo chega com o início em UTC, já no dia 19:
    o dia local dela é 18/11, e a medição das 23:00 daquele dia a acha."""
    session = _session(7, datetime(2026, 11, 19, 1, 30, tzinfo=UTC))  # 18/11 22:30 SP
    check_in = _entry(WellnessKind.SLEEP, Moment.PRE,
                      datetime(2026, 11, 18, 23, 0, tzinfo=TZ), 4)

    by_session = wellness_by_session([session], [check_in], TZ)

    assert list(by_session) == [session.id]
    assert by_session[session.id].check_in == CheckIn(sleep=4)


def test_two_sessions_in_a_day_take_the_closest() -> None:
    manha = _session(7, datetime(2026, 11, 18, 7, 0, tzinfo=TZ),
                     datetime(2026, 11, 18, 7, 50, tzinfo=TZ))
    noite = _session(7, datetime(2026, 11, 18, 19, 0, tzinfo=TZ),
                     datetime(2026, 11, 18, 19, 50, tzinfo=TZ))
    pre = _entry(WellnessKind.SLEEP, Moment.PRE,
                 datetime(2026, 11, 18, 18, 50, tzinfo=TZ), 4)
    post = _entry(WellnessKind.EFFORT, Moment.POST,
                  datetime(2026, 11, 18, 8, 0, tzinfo=TZ), 7)

    by_session = wellness_by_session([manha, noite], [pre, post], TZ)

    assert by_session[noite.id].check_in == CheckIn(sleep=4)
    assert by_session[manha.id].closing is not None
    assert by_session[manha.id].closing.effort == 7


def test_pre_takes_the_nearest_start_and_post_the_nearest_end() -> None:
    """A referência decide a sessão: às 07:55, o «pre» já é da segunda (o
    início dela está a 5 min; o da primeira, a 55), e o «post» ainda é da
    primeira (o fim dela está a 5 min; o da segunda, a 65)."""
    primeira = _session(7, datetime(2026, 11, 18, 7, 0, tzinfo=TZ),
                        datetime(2026, 11, 18, 7, 50, tzinfo=TZ))
    segunda = _session(7, datetime(2026, 11, 18, 8, 0, tzinfo=TZ),
                       datetime(2026, 11, 18, 9, 0, tzinfo=TZ))
    check_in = _entry(WellnessKind.SLEEP, Moment.PRE,
                      datetime(2026, 11, 18, 7, 55, tzinfo=TZ), 4)
    fechamento = _entry(WellnessKind.EFFORT, Moment.POST,
                        datetime(2026, 11, 18, 7, 55, tzinfo=TZ), 7)

    by_session = wellness_by_session([primeira, segunda], [check_in, fechamento], TZ)

    assert by_session[segunda.id].check_in == CheckIn(sleep=4)
    assert by_session[primeira.id].closing is not None
    assert by_session[primeira.id].closing.effort == 7


def test_a_post_entry_uses_the_end_or_the_start_without_end() -> None:
    """Sem ``datetime_end``, o «post» mede do início — e a sessão sem fim
    ainda ganha da vizinha, cujo fim está longe."""
    sem_fim = _session(7, datetime(2026, 11, 18, 7, 0, tzinfo=TZ))
    vizinha = _session(7, datetime(2026, 11, 18, 8, 0, tzinfo=TZ),
                       datetime(2026, 11, 18, 9, 0, tzinfo=TZ))
    post = _entry(WellnessKind.EFFORT, Moment.POST,
                  datetime(2026, 11, 18, 7, 10, tzinfo=TZ), 7)

    by_session = wellness_by_session([sem_fim, vizinha], [post], TZ)

    assert by_session[sem_fim.id].closing is not None
    assert by_session[sem_fim.id].closing.effort == 7


def test_entry_without_a_session_that_day_is_left_out() -> None:
    session = _session(7, datetime(2026, 11, 18, 19, 0, tzinfo=TZ))
    outro_dia = _entry(WellnessKind.SLEEP, Moment.PRE,
                       datetime(2026, 11, 17, 19, 0, tzinfo=TZ), 4)

    by_session = wellness_by_session([session], [outro_dia], TZ)

    assert by_session == {}


def test_zero_pain_is_no_pain_and_absence_is_not_answered() -> None:
    """Dor respondida como zero é uma dor de intensidade 0; pergunta pulada
    não gera medição — o campo fica vazio."""
    com_sem_dor = _session(7, datetime(2026, 11, 18, 19, 0, tzinfo=TZ))
    sem_dor_mesmo = _session(7, datetime(2026, 11, 19, 19, 0, tzinfo=TZ))
    zero = _entry(WellnessKind.PAIN, Moment.PRE,
                  datetime(2026, 11, 18, 18, 55, tzinfo=TZ), 0)
    so_sono = _entry(WellnessKind.SLEEP, Moment.PRE,
                     datetime(2026, 11, 19, 18, 55, tzinfo=TZ), 4)

    by_session = wellness_by_session([com_sem_dor, sem_dor_mesmo], [zero, so_sono], TZ)

    assert by_session[com_sem_dor.id].check_in == CheckIn(
        pains=(Pain(intensity=0, moment=Moment.PRE),)
    )
    assert by_session[sem_dor_mesmo.id].check_in == CheckIn(
        sleep=4, energy=None, pains=()
    )


# --- T-154: o fechamento de um treino que cruza a meia-noite --------------------------


def test_a_closing_after_midnight_goes_to_the_session_that_crossed_it() -> None:
    """Treino de 19/11 23:30 a 20/11 00:20: o esforço salvo às 00:20 do dia 20
    é do treino do dia 19, que é a única sessão — antes, sem sessão no dia 20,
    o fechamento sumia."""
    noite = _session(7, datetime(2026, 11, 19, 23, 30, tzinfo=TZ),
                     datetime(2026, 11, 20, 0, 20, tzinfo=TZ))
    fechamento = _entry(WellnessKind.EFFORT, Moment.POST,
                        datetime(2026, 11, 20, 0, 20, tzinfo=TZ), 7)

    by_session = wellness_by_session([noite], [fechamento], TZ)

    assert list(by_session) == [noite.id]
    assert by_session[noite.id].closing is not None
    assert by_session[noite.id].closing.effort == 7


def test_a_session_the_next_day_does_not_take_the_closing_of_the_night_before() -> None:
    """O treino de 20/11 07:00 está no dia local do esforço, mas o fim do
    treino que cruzou a meia-noite está a 0 min dele; o da manhã, a 7h50."""
    noite = _session(7, datetime(2026, 11, 19, 23, 30, tzinfo=TZ),
                     datetime(2026, 11, 20, 0, 20, tzinfo=TZ))
    manha = _session(7, datetime(2026, 11, 20, 7, 0, tzinfo=TZ),
                     datetime(2026, 11, 20, 7, 50, tzinfo=TZ))
    fechamento = _entry(WellnessKind.EFFORT, Moment.POST,
                        datetime(2026, 11, 20, 0, 20, tzinfo=TZ), 7)

    by_session = wellness_by_session([noite, manha], [fechamento], TZ)

    assert list(by_session) == [noite.id]
    assert by_session[noite.id].closing is not None
    assert by_session[noite.id].closing.effort == 7


def test_the_closing_of_the_next_day_session_still_goes_to_it() -> None:
    """Guarda: com o treino da noite no dia seguinte também candidato, o
    fechamento do treino da manhã, perto do fim dele, continua com ele."""
    noite = _session(7, datetime(2026, 11, 19, 23, 30, tzinfo=TZ),
                     datetime(2026, 11, 20, 0, 20, tzinfo=TZ))
    manha = _session(7, datetime(2026, 11, 20, 7, 0, tzinfo=TZ),
                     datetime(2026, 11, 20, 7, 50, tzinfo=TZ))
    fechamento = _entry(WellnessKind.EFFORT, Moment.POST,
                        datetime(2026, 11, 20, 7, 55, tzinfo=TZ), 6)

    by_session = wellness_by_session([noite, manha], [fechamento], TZ)

    assert list(by_session) == [manha.id]


def test_a_check_in_after_midnight_does_not_go_to_the_session_that_crossed_it() -> None:
    """Para o check-in (``pre``) nada muda: o dia local é o do início."""
    noite = _session(7, datetime(2026, 11, 19, 23, 30, tzinfo=TZ),
                     datetime(2026, 11, 20, 0, 20, tzinfo=TZ))
    check_in = _entry(WellnessKind.SLEEP, Moment.PRE,
                      datetime(2026, 11, 20, 0, 10, tzinfo=TZ), 4)

    assert wellness_by_session([noite], [check_in], TZ) == {}
