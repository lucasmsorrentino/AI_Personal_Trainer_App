"""A medida da duração real dos treinos (T-172): contas puras sobre sessões e séries.

A estimativa (:mod:`coach.validation.duration`) é pessimista de propósito —
serve de teto — e os treinos reais passaram dela (75–82 min contra ~50
previstos; preparo de 18–30 min contra 10). Antes de calibrar a estimativa
(T-173) é preciso medir o que aconteceu, e é o que
:func:`build_duration_report` faz, sem I/O e sem relógio: recebe as
sessões, as séries (checks) e o mapa dia do wger → ``DayPlan`` e devolve o
:class:`DurationReport`.

O que se mede (T-172):

- **duração real do treino**: do início ao fim da sessão; a estimada é a da
  versão treinada — a maior versão cujos exercícios todos tiveram ao menos
  um check, a mesma regra do resumo de progresso (decisão do arquiteto de
  12/11/2026);
- **duração real por bloco**: do primeiro check do bloco ao primeiro check
  do bloco seguinte; o último bloco com check dura até o fim da sessão, e
  bloco sem check não tem duração real;
- **mediana do intervalo entre séries**: checks seguidos do mesmo
  exercício, contra o previsto para a série — trabalho mais descanso mais
  o termo por série de ``PlanLimits`` (T-173: 60 s, a mesma leitura da
  estimativa);
- **mediana da transição**: do último check de um exercício ao primeiro do
  seguinte, contra a transição prevista mais a primeira série do exercício
  que entra (trabalho e termo por série).

Ficam de fora das medianas, contadas com o motivo: a sessão sem fim (o
modelo do wger exige início, então só o fim pode faltar) e a sessão em que
nenhum exercício do plano chegou a duas séries — sem dois checks não há
intervalo entre séries. A transição não pede duas séries: sessão assim
segue valendo para ela.

As séries entram como o serviço as entrega: lados juntados
(:func:`coach.progress.sides.pair_side_logs` — um check por série
completa, na hora do lado mais tardio) e trocas reatribuídas
(:func:`coach.progress.alternatives.reattribute_alternative_logs`). Série
órfã conta como check do mesmo jeito: o horário é real. Série de exercício
fora do dia do plano não tem previsto contra o qual medir e fica de fora
das medianas.
"""

from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from statistics import median
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict

from coach.domain.plan import DayPlan, ExercisePrescription
from coach.domain.rules import PlanLimits
from coach.domain.vocab import BLOCK_ORDER, Block, WorkoutVersion

# A regra da versão treinada (a maior cujos exercícios todos tiveram check) é
# a mesma do resumo de progresso: importá-la, pública desde a carona de
# 23/11/2026 (T-173), mantém uma regra só no repo.
from coach.progress.build import estimated_version
from coach.validation.duration import estimate, minutes_by_block, work_seconds
from coach.wger.models import WorkoutLog, WorkoutSession

_TIMEZONE = ZoneInfo("America/Sao_Paulo")

_MODEL_CONFIG = ConfigDict(frozen=True)


class BlockDuration(BaseModel):
    """A duração de um bloco num treino: real (dos checks) e estimada (do plano)."""

    model_config = _MODEL_CONFIG

    block: Block
    real_minutes: float | None
    estimated_minutes: float


class WorkoutDuration(BaseModel):
    """A duração de um treino: real (início ao fim) e estimada (versão feita).

    ``version`` é a versão treinada, estimada pelos checks; sem check que a
    dê, o treino vale como completo (a mesma regra do resumo). Sem dia do
    plano para a sessão não há estimativa: ``estimated_minutes`` fica sem
    valor e ``blocks`` vem vazia.
    """

    model_config = _MODEL_CONFIG

    when: date
    version: WorkoutVersion | None
    real_minutes: float
    estimated_minutes: float | None
    blocks: tuple[BlockDuration, ...] = ()


class IntervalCalibration(BaseModel):
    """Uma mediana que calibra a estimativa: a real contra a prevista."""

    model_config = _MODEL_CONFIG

    real_seconds: float
    planned_seconds: float
    samples: int


class ExcludedSessions(BaseModel):
    """As sessões que ficaram de fora das medianas, por motivo (T-172)."""

    model_config = _MODEL_CONFIG

    without_end: int = 0
    without_an_exercise_of_two_sets: int = 0


class DurationReport(BaseModel):
    """A medida de um conjunto de sessões; determinístico, sem I/O."""

    model_config = _MODEL_CONFIG

    workouts: tuple[WorkoutDuration, ...]
    set_interval: IntervalCalibration | None
    transition: IntervalCalibration | None
    excluded: ExcludedSessions


def build_duration_report(
    sessions: Sequence[WorkoutSession],
    logs: Sequence[WorkoutLog],
    *,
    day_plans: Mapping[int, DayPlan],
    wger_exercise_ids: Mapping[int, UUID],
    limits: PlanLimits | None = None,
) -> DurationReport:
    """Monta a :class:`DurationReport` das sessões; veja o módulo para o que se mede."""
    limits = limits or PlanLimits()
    logs_by_session: dict[UUID, list[WorkoutLog]] = {}
    for entry in logs:
        logs_by_session.setdefault(entry.session, []).append(entry)
    workouts: list[WorkoutDuration] = []
    set_reals: list[float] = []
    set_planneds: list[float] = []
    transition_reals: list[float] = []
    transition_planneds: list[float] = []
    without_end = 0
    without_two_sets = 0

    for session in sorted(sessions, key=_started_at):
        if session.datetime_end is None:
            without_end += 1
            continue
        day_plan = day_plans.get(session.day)
        session_logs = sorted(logs_by_session.get(session.id, ()), key=_checked_at)
        workouts.append(
            _workout_duration(session, day_plan, session_logs, wger_exercise_ids, limits)
        )
        if day_plan is None:
            continue  # sem o dia do plano não há previsto contra o qual medir
        prescriptions = _by_uuid(day_plan)
        checks = [
            (entry.date, uuid)
            for entry in session_logs
            if (uuid := wger_exercise_ids.get(entry.exercise)) in prescriptions
        ]
        times_by_uuid: dict[UUID, list[datetime]] = {}
        for checked_at, uuid in checks:
            times_by_uuid.setdefault(uuid, []).append(checked_at)
        if any(len(times) >= 2 for times in times_by_uuid.values()):
            for uuid, times in times_by_uuid.items():
                planned = _set_seconds(prescriptions[uuid], limits)
                for previous, current in itertools.pairwise(sorted(times)):
                    set_reals.append((current - previous).total_seconds())
                    set_planneds.append(planned)
        else:
            without_two_sets += 1
        streaks: list[tuple[UUID, datetime, datetime]] = []
        for checked_at, uuid in checks:  # já em ordem de check
            if streaks and streaks[-1][0] == uuid:
                streaks[-1] = (uuid, streaks[-1][1], checked_at)
            else:
                streaks.append((uuid, checked_at, checked_at))
        for (_, _, last_of_a), (uuid_b, first_of_b, _) in itertools.pairwise(streaks):
            transition_reals.append((first_of_b - last_of_a).total_seconds())
            transition_planneds.append(
                limits.transition_seconds
                + work_seconds(prescriptions[uuid_b], limits)
                + limits.set_overhead_seconds
            )

    return DurationReport(
        workouts=tuple(workouts),
        set_interval=_calibration(set_reals, set_planneds),
        transition=_calibration(transition_reals, transition_planneds),
        excluded=ExcludedSessions(
            without_end=without_end,
            without_an_exercise_of_two_sets=without_two_sets,
        ),
    )


def _workout_duration(
    session: WorkoutSession,
    day_plan: DayPlan | None,
    session_logs: Sequence[WorkoutLog],
    wger_exercise_ids: Mapping[int, UUID],
    limits: PlanLimits,
) -> WorkoutDuration:
    """A linha de um treino: real do início ao fim, estimada da versão feita."""
    end = session.datetime_end
    if end is None:
        raise ValueError("sessão sem fim não tem duração real; o chamador filtra antes")
    real = (end - session.datetime_start).total_seconds() / 60
    if day_plan is None:
        return WorkoutDuration(
            when=_session_day(session), version=None, real_minutes=real, estimated_minutes=None
        )
    done = frozenset(
        uuid
        for uuid in (wger_exercise_ids.get(entry.exercise) for entry in session_logs)
        if uuid is not None
    )
    version = estimated_version(day_plan, done)
    trained = version or WorkoutVersion.FULL
    estimated_by_block = minutes_by_block(day_plan, limits, trained)
    blocks = tuple(
        BlockDuration(
            block=block,
            real_minutes=_block_real_minutes(block, day_plan, session_logs, wger_exercise_ids, end),
            estimated_minutes=estimated_by_block[block],
        )
        for block in BLOCK_ORDER
    )
    return WorkoutDuration(
        when=_session_day(session),
        version=version,
        real_minutes=real,
        estimated_minutes=estimate(day_plan, limits, trained),
        blocks=blocks,
    )


def _block_real_minutes(
    block: Block,
    day_plan: DayPlan,
    session_logs: Sequence[WorkoutLog],
    wger_exercise_ids: Mapping[int, UUID],
    end: datetime,
) -> float | None:
    """Do primeiro check do bloco à fronteira dele: o primeiro check de outro bloco que
    vem **depois, no relógio**, do primeiro check dele (T-173, carona de 24/11/2026: a
    ordem dos blocos não decide — um bloco feito fora de ordem não ganha fronteira no
    passado e nunca sai com duração negativa); o último bloco no relógio dura até o fim
    da sessão. Bloco sem check não tem duração real, e a soma dos blocos segue do
    primeiro check ao fim."""
    prescriptions = _by_uuid(day_plan)
    first_check: dict[Block, datetime] = {}
    for entry in session_logs:  # já em ordem de check
        uuid = wger_exercise_ids.get(entry.exercise)
        prescription = prescriptions.get(uuid) if uuid is not None else None
        if prescription is not None:
            first_check.setdefault(prescription.block, entry.date)
    started = first_check.get(block)
    if started is None:
        return None
    later = [when for when in first_check.values() if when > started]
    boundary = min(later) if later else end
    return (boundary - started).total_seconds() / 60


def _calibration(reals: list[float], planneds: list[float]) -> IntervalCalibration | None:
    if not reals:
        return None
    return IntervalCalibration(
        real_seconds=median(reals),
        planned_seconds=median(planneds),
        samples=len(reals),
    )


def _by_uuid(day_plan: DayPlan) -> dict[UUID, ExercisePrescription]:
    return {p.exercise_id: p for p in day_plan.exercises}


def _set_seconds(prescription: ExercisePrescription, limits: PlanLimits) -> int:
    """O previsto para uma série: trabalho, descanso e o termo por série."""
    return (
        work_seconds(prescription, limits)
        + prescription.rest_seconds
        + limits.set_overhead_seconds
    )


def _started_at(session: WorkoutSession) -> datetime:
    return session.datetime_start


def _checked_at(entry: WorkoutLog) -> datetime:
    return entry.date


def _session_day(session: WorkoutSession) -> date:
    """O dia da sessão no fuso do projeto (``America/Sao_Paulo``)."""
    started = session.datetime_start
    if started.tzinfo is None:
        return started.replace(tzinfo=_TIMEZONE).date()
    return started.astimezone(_TIMEZONE).date()
