"""Resumo de progresso (T-071): o que o modelo lê do histórico de treino.

:func:`build_progress` monta o :class:`ProgressSummary` a partir do plano
aprovado, das sessões e dos logs — tudo entra como parâmetro, sem I/O.
:func:`to_llm_text` transforma o resumo no texto compacto que a IA recebe.
O mesmo contrato vira, na F4, as ferramentas de leitura do chat («sessões
recentes» e «histórico de um exercício»).
"""

from coach.progress.build import build_progress
from coach.progress.models import (
    ActivePlanVersion,
    ExerciseBalance,
    OffPlanExercise,
    ProgressSummary,
    Trend,
    TurnAdherence,
    WorkoutLine,
)
from coach.progress.service import (
    ActiveVersionStore,
    ProgressReader,
    active_progress_text,
    day_plan_by_wger_id,
)
from coach.progress.text import LLM_TEXT_MAX, NO_HISTORY_TEXT, NOTE_MAX, to_llm_text

__all__ = [
    "LLM_TEXT_MAX",
    "NO_HISTORY_TEXT",
    "NOTE_MAX",
    "ActivePlanVersion",
    "ActiveVersionStore",
    "ExerciseBalance",
    "OffPlanExercise",
    "ProgressReader",
    "ProgressSummary",
    "Trend",
    "TurnAdherence",
    "WorkoutLine",
    "active_progress_text",
    "build_progress",
    "day_plan_by_wger_id",
    "to_llm_text",
]
