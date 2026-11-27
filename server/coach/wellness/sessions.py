"""``wellness_by_session`` (T-114): a sessão que recebe cada medição.

A regra é do fuso (SPEC-005): o dia local é o do ``tz`` dado
(``America/Sao_Paulo`` no produto), não o do offset com que a medição ou a
sessão chegaram. A sessão é da mesma rotina (``extra_data.routine`` gravado
pelo app) e do mesmo dia local; com mais de uma no dia, fica a mais próxima
no tempo. O fechamento (``post``) também alcança a sessão que atravessou a
meia-noite e terminou no dia local da medição.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date, datetime, tzinfo
from uuid import UUID

from coach.wellness.models import (
    CheckIn,
    Closing,
    Moment,
    Pain,
    SessionWellness,
    WellnessEntry,
    WellnessKind,
)
from coach.wger.models import WorkoutSession


def wellness_by_session(
    sessions: Sequence[WorkoutSession],
    entries: Iterable[WellnessEntry],
    tz: tzinfo,
) -> dict[UUID, SessionWellness]:
    """Cada medição vai para a sessão do mesmo dia local e da mesma rotina.

    Com mais de uma sessão no dia, fica a mais próxima no tempo: do início
    para ``pre``, do fim (ou do início, sem fim) para ``post`` — empate fica
    com a primeira sessão da lista. O dia da sessão é o do início; para
    ``post``, o dia do fim também vale (treino que cruza a meia-noite).
    Medição sem sessão naquele dia fica de fora; sessão sem medição não entra
    no dicionário. Valor repetido para o mesmo item (sono, energia, esforço)
    fica com a medição mais recente.
    """
    accumulators: dict[UUID, _Accumulator] = {}
    for entry in entries:
        session = _nearest(sessions, entry, tz)
        if session is None:
            continue
        accumulators.setdefault(session.id, _Accumulator()).add(entry)
    return {
        session.id: accumulators[session.id].build()
        for session in sessions
        if session.id in accumulators
    }


def _nearest(
    sessions: Sequence[WorkoutSession], entry: WellnessEntry, tz: tzinfo
) -> WorkoutSession | None:
    """A sessão do mesmo dia local e rotina mais próxima do momento da medição.

    O dia da sessão é o do início; para ``post``, o do fim também vale, para o
    treino que cruza a meia-noite achar o fechamento salvo depois dela.
    """
    day = entry.date.astimezone(tz).date()
    candidates = [
        (index, session)
        for index, session in enumerate(sessions)
        if session.routine == entry.routine
        and day in _days(session, entry.moment, tz)
    ]
    if not candidates:
        return None

    def distance(candidate: tuple[int, WorkoutSession]) -> tuple[float, int]:
        index, session = candidate
        reference = (
            session.datetime_start
            if entry.moment is Moment.PRE
            else (session.datetime_end or session.datetime_start)
        )
        return (abs((entry.date - reference).total_seconds()), index)

    return min(candidates, key=distance)[1]


def _days(session: WorkoutSession, moment: Moment, tz: tzinfo) -> set[date]:
    """Os dias locais em que a sessão recebe uma medição do momento dado."""
    days = {session.datetime_start.astimezone(tz).date()}
    if moment is Moment.POST and session.datetime_end is not None:
        days.add(session.datetime_end.astimezone(tz).date())
    return days


class _Accumulator:
    """Junta as medições de uma sessão; item repetido fica com a mais recente."""

    def __init__(self) -> None:
        self.sleep: int | None = None
        self.energy: int | None = None
        self.effort: int | None = None
        self.pre_pains: list[Pain] = []
        self.post_pains: list[Pain] = []
        self._when: dict[tuple[Moment, WellnessKind], datetime] = {}

    def add(self, entry: WellnessEntry) -> None:
        if entry.kind is WellnessKind.PAIN:
            pains = self.pre_pains if entry.moment is Moment.PRE else self.post_pains
            pains.append(_pain(entry))
            return
        field = {
            WellnessKind.SLEEP: "sleep",
            WellnessKind.ENERGY: "energy",
            WellnessKind.EFFORT: "effort",
        }[entry.kind]
        previous = self._when.get((entry.moment, entry.kind))
        if previous is None or entry.date >= previous:
            setattr(self, field, entry.value)
            self._when[(entry.moment, entry.kind)] = entry.date

    def build(self) -> SessionWellness:
        check_in = (
            CheckIn(sleep=self.sleep, energy=self.energy, pains=tuple(self.pre_pains))
            if self.sleep is not None or self.energy is not None or self.pre_pains
            else None
        )
        closing = (
            Closing(effort=self.effort, pains=tuple(self.post_pains))
            if self.effort is not None or self.post_pains
            else None
        )
        return SessionWellness(check_in=check_in, closing=closing)


def _pain(entry: WellnessEntry) -> Pain:
    return Pain(
        intensity=entry.value,
        region=entry.region,
        side=entry.side,
        note=entry.note,
        moment=entry.moment,
    )
