"""Modelos do resumo de progresso (T-071): a saída imutável de ``build_progress``.

O resumo é dado puro, sem I/O: quem busca no wger é o chamador
(:mod:`coach.progress.service`). :func:`coach.progress.to_llm_text` transforma
um :class:`ProgressSummary` no texto compacto que a IA lê.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from coach.domain.plan import MesocyclePlan
from coach.domain.vocab import Unit, Weekday, WorkoutVersion
from coach.progress.sides import SideBalance

Trend = Literal["subindo", "estavel", "caindo", "sem_dado"]
"""Tendência do 1RM estimado entre o primeiro e o último treino."""

_MODEL_CONFIG = ConfigDict(frozen=True)


class ActivePlanVersion(BaseModel):
    """O plano aprovado em vigor, como o resumo precisa dele.

    ``start`` é a data de início da aprovação (o começo da rotina no wger);
    ``wger_routine_id`` identifica a rotina, mas nunca vai ao texto da IA.
    """

    model_config = _MODEL_CONFIG

    plan: MesocyclePlan
    wger_routine_id: int
    start: date


class TurnAdherence(BaseModel):
    """Adesão de uma volta do plano: treinos feitos contra os da sequência.

    A volta em andamento (a última, ainda incompleta) não é falta: vem com
    ``in_progress`` e o texto a mostra como «em andamento» (T-170).
    """

    model_config = _MODEL_CONFIG

    turn: int
    planned: int
    done: int
    in_progress: bool = False


class WorkoutLine(BaseModel):
    """O progresso diário: uma linha por treino registrado.

    ``notes`` é a anotação da sessão normalizada numa linha só: o feedback
    que a pessoa escreveu ao fechar o treino (T-094). ``check_in`` e
    ``closing`` são as linhas do check-in e do fechamento dessa sessão, como
    :func:`coach.wellness.wellness_lines` as escreve (T-125); sem medição,
    ficam vazias e o texto não traz linha nenhuma.
    """

    model_config = _MODEL_CONFIG

    date: date
    turn: int = 0
    planned_weekday: Weekday
    exercises_done: int
    exercises_planned: int
    exercises_beyond_version: int = 0
    estimated_version: WorkoutVersion | None = None
    impression: str = ""
    notes: str = ""
    check_in: str = ""
    closing: str = ""


class AlternativeDone(BaseModel):
    """Uma alternativa com que o exercício do plano foi feito, pronta para o texto.

    ``name`` é o nome do catálogo — exercício fora do catálogo vira «outro
    exercício» — e ``workouts`` é quantos treinos usaram esta alternativa.
    """

    model_config = _MODEL_CONFIG

    name: str
    workouts: int


class ExerciseBalance(BaseModel):
    """O balanço de um exercício do plano no mesociclo.

    Em ``segundos`` (isometria, equilíbrio, carregamento) só contam séries e
    tempo: os campos de faixa, RIR e 1RM ficam ``None``/``sem_dado``.

    ``side_balance`` traz a diferença entre os lados (T-113) quando o
    exercício tem entrada de lado, e ``alternatives``, os exercícios
    alternativos com que ele foi feito (T-105), já com o nome resolvido no
    catálogo — as duas viram linhas próprias logo abaixo da linha deste
    exercício no texto da IA (T-123). ``text_load`` é a frase da carga em
    texto do exercício, como :func:`coach.progress.loads.describe_text_loads`
    a escreve (T-125); sem série com texto, fica ``None``.
    """

    model_config = _MODEL_CONFIG

    exercise_id: UUID
    name: str
    unit: Unit
    workouts: tuple[date, ...]
    sets_done: int
    sets_planned: int
    times_at_range_top: int | None = None
    times_below_floor: int | None = None
    average_rir: Decimal | None = None
    target_rir: int
    first_1rm: Decimal | None = None
    last_1rm: Decimal | None = None
    trend_1rm: Trend = "sem_dado"
    stagnated: bool = False
    total_seconds: Decimal | None = None
    side_balance: SideBalance | None = None
    alternatives: tuple[AlternativeDone, ...] = ()
    text_load: str | None = None


class OffPlanExercise(BaseModel):
    """Exercício registrado que não está no plano vigente."""

    model_config = _MODEL_CONFIG

    name: str
    sets: int


class ProgressSummary(BaseModel):
    """O resumo do progresso no plano em vigor."""

    model_config = _MODEL_CONFIG

    plan_start: date
    today: date
    turns_elapsed: int
    turn_adherence: tuple[TurnAdherence, ...]
    workouts: tuple[WorkoutLine, ...]
    exercises: tuple[ExerciseBalance, ...]
    off_plan: tuple[OffPlanExercise, ...]
    ignored_orphan_logs: int = 0
