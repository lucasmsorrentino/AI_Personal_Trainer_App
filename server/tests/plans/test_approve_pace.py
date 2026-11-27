"""A aprovação estima o fim da rotina no ritmo do perfil guardado da versão (T-171).

O mapeador recebe os ``treinos_por_semana`` do perfil que gerou o plano; perfil sem eles vale o
padrão da spec, 3 por semana; sem perfil legível, vale uma volta por semana. Exemplo do domínio:
6 voltas × 3 treinos = 18 treinos.
"""

from datetime import date
from typing import Any

import pytest

from coach.catalog import Catalog
from coach.domain.plan import MesocyclePlan, example_plan
from coach.plans import approve_plan
from coach.wger import WgerClient
from tests.plans.conftest import PREVIOUS_ROUTINE_ID, FakePlanStore, InMemoryWger

START = date(2026, 11, 9)


def _proposed(store: FakePlanStore, profile: dict[str, Any]) -> Any:
    plan = example_plan()
    return store.create_version(
        status="proposto",
        plan=plan,
        justification=plan.rationale,
        llm_alias="planner",
        llm_model="zai/glm-5.3",
        prompt_version="v8",
        attempts=1,
        reason=None,
        athlete_profile_id=store.save_profile("hash-de-teste", profile),
    )


@pytest.mark.parametrize(
    ("profile", "end"),
    [
        # 18 treinos a 2 por semana = 9 semanas + 2 de folga = 11 semanas: até 24/01/2027
        ({"treinos_por_semana": 2}, date(2027, 1, 24)),
        # o perfil antigo com 5 dias: 3,6 → 4 semanas + 2 de folga = 6 semanas: até 20/12/2026
        ({"dias": ["segunda", "terca", "quarta", "quinta", "sexta"]}, date(2026, 12, 20)),
        # sem treinos por semana no perfil: o padrão da spec, 3 por semana, 6 + 2 = 8 semanas
        ({"idade": 41}, date(2027, 1, 3)),
    ],
    ids=["2-por-semana", "perfil-antigo-5-dias", "sem-ritmo"],
)
def test_the_routine_end_follows_the_pace_of_the_stored_profile(
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
    profile: dict[str, Any],
    end: date,
) -> None:
    in_memory_wger.seed_routine(
        PREVIOUS_ROUTINE_ID, name="Mesociclo 1 · 02/11/2026", start="2026-11-02", end="2026-11-06"
    )
    version_id = _proposed(store, profile)

    result = approve_plan(version_id, wger=client, store=store, catalog=catalog, start=START)

    assert result.end == end
    assert in_memory_wger.routines[result.routine_id]["end"] == end.isoformat()


def test_a_profile_without_workouts_per_week_paces_the_routine_at_three_a_week(
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    """Dois treinos na sequência: 6 voltas × 2 = 12 treinos; a 3 por semana, 4 semanas + 2 de
    folga = 6 semanas, de 09/11/2026 a 20/12/2026 (uma volta por semana daria 8 semanas)."""
    in_memory_wger.seed_routine(
        PREVIOUS_ROUTINE_ID, name="Mesociclo 1 · 02/11/2026", start="2026-11-02", end="2026-11-06"
    )
    example = example_plan()
    two_workouts = MesocyclePlan(
        progression_weeks=example.progression_weeks,
        days=example.days[:2],
        rationale=example.rationale,
    )
    version_id = store.create_version(
        status="proposto",
        plan=two_workouts,
        justification=two_workouts.rationale,
        llm_alias="planner",
        llm_model="zai/glm-5.3",
        prompt_version="v8",
        attempts=1,
        reason=None,
        athlete_profile_id=store.save_profile("hash-de-teste", {"idade": 41}),
    )

    result = approve_plan(version_id, wger=client, store=store, catalog=catalog, start=START)

    assert result.end == date(2026, 12, 20)
