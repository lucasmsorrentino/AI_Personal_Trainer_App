"""O «mostrar» do plano em vigor que usa exercício retirado do catálogo do planejador (T-187).

Guarda: o exercício retirado segue no catálogo, então o mostrar o nomeia em vez de dizer
«(fora do catálogo)».
"""

from uuid import UUID

from coach.catalog import Catalog
from coach.domain.plan import example_plan
from coach.plans import show_version
from tests.plans.conftest import BASE_PROFILE, FakePlanStore

SQUAT = UUID("ba481fe3-f2f7-4165-979f-c7d6bddd3c61")  # agachamento livre com barra, do exemplo


def test_show_names_a_retired_exercise_of_the_plan_in_force(
    store: FakePlanStore, catalog: Catalog
) -> None:
    retired_squat = catalog.get(SQUAT).model_copy(update={"planner": False})
    retired_catalog = Catalog([retired_squat if e.uuid == SQUAT else e for e in catalog])
    plan = example_plan()
    version_id = store.create_version(
        status="aprovado",
        plan=plan,
        justification=plan.rationale,
        llm_alias="planner",
        llm_model="zai/glm-5.3",
        prompt_version="v1",
        attempts=1,
        reason=None,
        athlete_profile_id=store.save_profile("hash-de-teste", BASE_PROFILE),
    )

    out = show_version(store.get_version(version_id), retired_catalog, store=store)

    assert "Agachamento livre com barra" in out
    assert "fora do catálogo)" not in out
