"""O serviço do progresso (T-071): as leituras do wger viram o resumo pronto.

:func:`active_progress_text` pega a versão aprovada em vigor no banco do
Coach, busca no wger só o que ela precisa — rotina, estrutura, sessões, logs e
o mapa de exercícios — e devolve o :func:`coach.progress.to_llm_text` do
resumo montado. O serviço lê as sessões uma vez, estima as séries esperadas
de cada sessão pela volta dela (T-170: a ordem das sessões da rotina, não o
calendário) e passa essa leitura ao cliente para evitar consultas
por sessão já completa. Antes de montar o resumo, as séries passam por
:func:`coach.progress.alternatives.reattribute_alternative_logs` e por
:func:`coach.progress.sides.pair_side_logs`, nesta ordem, com os mapas tirados
da estrutura da rotina (T-123). Sem plano aprovado (ou sem plano/rotina), a
frase única.

É leitura somente: nenhum método de escrita é chamado. O mesmo contrato vira
as ferramentas de leitura do chat na F4.

O check-in e o fechamento de cada treino (T-125) entram no resumo: as
medições do contrato (SPEC-005) são lidas com
:func:`coach.wellness.read_wellness` e amarradas às sessões por
:func:`coach.wellness.wellness_by_session`, no fuso do projeto. A leitura
delas falhar, o resumo sai sem essas linhas e a falha vai para o log: gerar
o plano não para por causa delas. As cargas em texto das séries que o
serviço já lê entram pelo
:func:`coach.progress.loads.describe_text_loads`, descritas antes de os
lados se juntarem: o pareamento conserva os campos da esquerda e descarta
a série sem par, e a anotação de um lado se perderia.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, Protocol
from uuid import UUID
from zoneinfo import ZoneInfo

from coach.catalog import Catalog
from coach.domain.plan import DayPlan, MesocyclePlan
from coach.progress.alternatives import entry_exercise_map, reattribute_alternative_logs
from coach.progress.build import build_progress, session_turns, turn_and_expected_sets
from coach.progress.loads import describe_text_loads
from coach.progress.models import ActivePlanVersion
from coach.progress.sides import entry_sides, pair_side_logs
from coach.progress.text import NO_HISTORY_TEXT, to_llm_text
from coach.wellness import SessionWellness, read_wellness, wellness_by_session
from coach.wger.models import (
    Measurement,
    MeasurementCategory,
    Routine,
    WorkoutLog,
    WorkoutSession,
)

_TIMEZONE = ZoneInfo("America/Sao_Paulo")

# O logging do projeto: um JSON por linha (coach.log) — a falha de leitura
# das medições vira evento de aviso, não print em stderr.
_LOGGER = logging.getLogger(__name__)


class ProgressReader(Protocol):
    """O que o resumo lê no wger; o :class:`coach.wger.client.WgerClient` cumpre."""

    def get_routine(self, routine_id: int) -> Routine: ...

    def get_routine_structure(self, routine_id: int) -> dict[str, Any]: ...

    def list_sessions(self, routine_id: int) -> list[WorkoutSession]: ...

    def list_logs(
        self,
        routine_id: int,
        sessions: list[WorkoutSession],
        *,
        expected_series_by_session: dict[UUID, int],
    ) -> list[WorkoutLog]: ...

    def exercise_ids_by_uuid(self) -> dict[UUID, int]: ...

    def list_measurement_categories(self) -> list[MeasurementCategory]: ...

    def list_measurements(self, category_id: UUID) -> list[Measurement]: ...


class ActiveVersionStore(Protocol):
    """O que o resumo lê do banco do Coach: a versão ativa."""

    def active_version(self) -> Any: ...


def active_progress_text(
    wger: ProgressReader,
    store: ActiveVersionStore,
    catalog: Catalog,
    *,
    today: date | None = None,
) -> str:
    """O texto que a IA receberia do progresso no plano aprovado em vigor."""
    active = store.active_version()
    if active is None or active.plan is None or active.wger_routine_id is None:
        return NO_HISTORY_TEXT
    plan: MesocyclePlan = active.plan
    routine_id: int = active.wger_routine_id

    routine = wger.get_routine(routine_id)
    structure = wger.get_routine_structure(routine_id)
    sessions = wger.list_sessions(routine_id)
    day_plans = day_plan_by_wger_id(plan, structure)
    plans_by_day_id = {
        int(day["id"]): day_plans.get(int(day["id"]))
        for day in structure.get("days", [])
    }
    expected_series_by_session: dict[UUID, int] = {}
    turns = session_turns(sessions, day_plans)
    for session in sessions:
        day_plan = plans_by_day_id.get(session.day)
        if day_plan is None:
            continue
        expected_series_by_session[session.id] = turn_and_expected_sets(
            turns[session.id], day_plan.exercises, plan.progression_weeks
        ).sets
    logs = wger.list_logs(
        routine_id,
        sessions,
        expected_series_by_session=expected_series_by_session,
    )
    # T-123: a série trocada volta ao exercício do plano e os lados se juntam
    # antes do resumo, nesta ordem; os mapas vêm da estrutura já lida acima.
    logs, alternative_uses = reattribute_alternative_logs(logs, entry_exercise_map(structure))
    # T-125: a frase da carga em texto sai das séries lidas, antes de os
    # lados se juntarem — o pareamento conserva os campos da esquerda e
    # descarta a série sem par, e a anotação da direita se perderia.
    text_loads = describe_text_loads(logs)
    logs, side_balances = pair_side_logs(logs, entry_sides(structure))
    # T-125: o wellness de cada sessão, no fuso do projeto.
    summary = build_progress(
        ActivePlanVersion(plan=plan, wger_routine_id=routine_id, start=routine.start),
        sessions,
        logs,
        catalog,
        today if today is not None else _today(),
        wger_exercise_ids={
            local_id: uuid for uuid, local_id in wger.exercise_ids_by_uuid().items()
        },
        day_plans=day_plans,
        side_balances=side_balances,
        alternative_uses=alternative_uses,
        wellness=_wellness_by_session(wger, sessions),
        text_loads=text_loads,
    )
    return to_llm_text(summary)


def _wellness_by_session(
    wger: ProgressReader, sessions: list[WorkoutSession]
) -> dict[UUID, SessionWellness]:
    """O check-in e o fechamento de cada treino, no fuso do projeto (T-125).

    A leitura das medições pode falhar (rede fora, wger indisponível): o
    resumo sai sem as linhas de check-in e de fechamento e a falha vai para
    o log — gerar o plano nunca para por causa delas.
    """
    if not sessions:
        return {}
    try:
        read = read_wellness(wger)
    except Exception as error:
        _LOGGER.warning(
            "não consegui ler o check-in e o fechamento dos treinos "
            "(%s: %s); o resumo sai sem essas linhas",
            type(error).__name__,
            error,
        )
        return {}
    return wellness_by_session(sessions, read.entries, _TIMEZONE)


def day_plan_by_wger_id(plan: MesocyclePlan, structure: dict[str, Any]) -> dict[int, DayPlan]:
    """Liga cada dia de treino da rotina ao ``DayPlan`` dele, pela posição na sequência.

    O k-ésimo dia de treino da rotina, na ordem (``order``), é o k-ésimo treino do plano
    (``plan.days``, na ordem da sequência): Treino A, B, C, … Dias de descanso (``is_rest``) não
    são sessão do plano e ficam de fora do mapa. Vale para a rotina em sequência, só com os dias
    de treino, e para a rotina antiga, de ciclo de 7 dias com descanso, começando no primeiro dia
    de treino do plano (o mesociclo atual: segunda a sexta, sábado e domingo de descanso).
    """
    training_days = sorted(
        (day for day in structure.get("days", []) if not day.get("is_rest")),
        key=lambda day: int(day["order"]),
    )
    return {
        int(day["id"]): day_plan for day, day_plan in zip(training_days, plan.days, strict=False)
    }


def _today() -> date:
    return datetime.now(_TIMEZONE).date()
