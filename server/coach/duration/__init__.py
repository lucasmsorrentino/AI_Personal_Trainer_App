"""Medição da duração real dos treinos (T-172): o que calibra a estimativa.

A estimativa de duração (:mod:`coach.validation.duration`) previa até 50
minutos por treino; os reais levaram bem mais. Para calibrar (T-173) é
preciso medir o que aconteceu: :func:`build_duration_report` monta a
medida das sessões registradas — duração real por treino e por bloco,
contra a estimada — e as medianas do intervalo entre séries e da
transição entre exercícios. :func:`measured_duration_text` lê a rotina em
vigor no wger e devolve o texto em PT-BR que o comando
``coach duracao medir`` imprime.
"""

from coach.duration.measure import (
    BlockDuration,
    DurationReport,
    ExcludedSessions,
    IntervalCalibration,
    WorkoutDuration,
    build_duration_report,
)
from coach.duration.service import (
    NO_ACTIVE_PLAN_TEXT,
    DurationReader,
    measured_duration_text,
)
from coach.duration.text import duration_text

__all__ = [
    "NO_ACTIVE_PLAN_TEXT",
    "BlockDuration",
    "DurationReader",
    "DurationReport",
    "ExcludedSessions",
    "IntervalCalibration",
    "WorkoutDuration",
    "build_duration_report",
    "duration_text",
    "measured_duration_text",
]
