"""O serviço da medição (T-172): as leituras do wger viram o texto pronto.

:func:`measured_duration_text` pega a versão aprovada em vigor no banco do
Coach, lê no wger a estrutura, as sessões e as séries — o mesmo
pipeline de leitura do resumo de progresso (T-071), incluindo a
reatribuição de alternativas e a junção de lados (T-123) — e devolve o
:func:`coach.duration.text.duration_text` da medida montada por
:func:`coach.duration.measure.build_duration_report`. É leitura somente:
nenhum método de escrita é chamado.

As séries esperadas de cada sessão — o que o cliente do wger usa para não
relê-la sessão por sessão — saem da **volta** dela, pela ordem das sessões
da rotina (:func:`coach.progress.build.session_turns`, T-170), como no
resumo de progresso: o calendário não decide.

A estimativa contra a qual a real é medida usa os limites padrão de
:class:`coach.domain.rules.PlanLimits` (preparo de 280 s por exercício, 4 s por
repetição, 60 s por série fora do preparo e transição de 60 s, medidos em
24/11/2026) — os números com que o planejador mediu o plano em vigor
quando o perfil não os sobrescreve. Ler as sobrescritas do perfil da
versão é trabalho da calibração (T-173), se ela pedir.
"""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from coach.domain.plan import MesocyclePlan
from coach.domain.rules import PlanLimits
from coach.duration.measure import build_duration_report
from coach.duration.text import duration_text
from coach.progress.alternatives import entry_exercise_map, reattribute_alternative_logs
from coach.progress.build import session_turns, turn_and_expected_sets
from coach.progress.service import ActiveVersionStore, day_plan_by_wger_id
from coach.progress.sides import entry_sides, pair_side_logs
from coach.wger.models import WorkoutLog, WorkoutSession

#: A frase única quando não há plano aprovado em vigor.
NO_ACTIVE_PLAN_TEXT = "Nenhum plano aprovado em vigor; aprove um plano antes de medir."


class DurationReader(Protocol):
    """O que a medição lê no wger; o :class:`coach.wger.client.WgerClient` cumpre."""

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


def measured_duration_text(wger: DurationReader, store: ActiveVersionStore) -> str:
    """O texto do ``coach duracao medir`` para o plano aprovado em vigor."""
    active = store.active_version()
    if active is None or active.plan is None or active.wger_routine_id is None:
        return NO_ACTIVE_PLAN_TEXT
    plan: MesocyclePlan = active.plan
    routine_id: int = active.wger_routine_id

    structure = wger.get_routine_structure(routine_id)
    sessions = wger.list_sessions(routine_id)
    day_plans = day_plan_by_wger_id(plan, structure)
    expected_series_by_session: dict[UUID, int] = {}
    turns = session_turns(sessions, day_plans)
    for session in sessions:
        day_plan = day_plans.get(session.day)
        if day_plan is None:
            continue
        expected_series_by_session[session.id] = turn_and_expected_sets(
            turns[session.id], day_plan.exercises, plan.progression_weeks
        ).sets
    logs = wger.list_logs(
        routine_id, sessions, expected_series_by_session=expected_series_by_session
    )
    # O mesmo pipeline do resumo (T-123): a série trocada volta ao exercício
    # do plano e os lados se juntam — um check por série completa, na hora do
    # lado mais tardio, que é o que a duração mede.
    logs, _uses = reattribute_alternative_logs(logs, entry_exercise_map(structure))
    logs, _balances = pair_side_logs(logs, entry_sides(structure))
    report = build_duration_report(
        sessions,
        logs,
        day_plans=day_plans,
        wger_exercise_ids={
            local_id: uuid for uuid, local_id in wger.exercise_ids_by_uuid().items()
        },
        limits=PlanLimits(),
    )
    return duration_text(report)
