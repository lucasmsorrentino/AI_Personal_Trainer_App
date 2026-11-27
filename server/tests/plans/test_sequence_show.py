"""O plano em sequência no ``coach plano mostrar`` e no resumo do ``gerar`` (spec rev. 45).

Os treinos se chamam «Treino A», «Treino B», …, na ordem da sequência, e a saída traz a
estimativa de calendário no ritmo dos treinos por semana do perfil. O plano antigo guardado no
schema ``coach``, com dia da semana em cada sessão (``old_stored_plan.json``, o exemplo do
domínio como era antes da revisão 45: segunda, quarta e sexta), ainda carrega para leitura.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID

from coach.catalog import Catalog
from coach.domain.plan import MesocyclePlan, example_plan
from coach.plans import render_markdown, show_version
from coach.plans.generate import generate_plan
from coach.profile.model import AthleteProfile
from tests.plans.conftest import BASE_PROFILE, FakePlanStore

OLD_STORED_PLAN = Path(__file__).resolve().parent / "old_stored_plan.json"

MONDAY_FIRST_EXERCISE = UUID("60ae88f3-581a-40cc-aa41-da7cf52cab1a")  # tornozelo, a da segunda
# quadril 90/90, o primeiro da quarta
WEDNESDAY_FIRST_EXERCISE = UUID("95829678-c0bc-4e40-a52a-c2f9a307b7c7")


def _profile(**changes: Any) -> dict[str, Any]:
    data = {key: value for key, value in BASE_PROFILE.items() if key != "dias"}
    data.update(changes)
    return data


def _show(
    store: FakePlanStore, catalog: Catalog, plan: MesocyclePlan, profile: dict[str, Any]
) -> str:
    version_id = store.create_version(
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
    return show_version(store.get_version(version_id), catalog, store=store)


def test_an_old_stored_plan_with_weekdays_still_loads(catalog: Catalog) -> None:
    stored: dict[str, Any] = json.loads(OLD_STORED_PLAN.read_text(encoding="utf-8"))
    # a ordem guardada não importa: a sequência segue a ordem dos dias da semana
    stored["days"] = [stored["days"][1], stored["days"][0], stored["days"][2]]

    plan = MesocyclePlan.model_validate(stored)

    assert [day.label for day in plan.days] == ["Treino A", "Treino B", "Treino C"]
    assert [day.position for day in plan.days] == [1, 2, 3]
    assert plan.days[0].exercises[0].exercise_id == MONDAY_FIRST_EXERCISE
    assert plan.days[1].exercises[0].exercise_id == WEDNESDAY_FIRST_EXERCISE
    markdown = render_markdown(plan, catalog)
    assert "### Treino A\n" in markdown
    assert "### Segunda" not in markdown


def test_show_names_the_workouts_in_the_sequence(store: FakePlanStore, catalog: Catalog) -> None:
    output = _show(store, catalog, example_plan(), _profile(treinos_por_semana=5))

    headings = [line for line in output.splitlines() if line.startswith("### ")]
    assert headings == [
        "### Treino A",
        "### Treino B",
        "### Treino C",
        "### Treino A na recalibração",
        "### Treino B na recalibração",
        "### Treino C na recalibração",
    ]
    assert "Treino A, Treino B e Treino C" in output


def test_show_estimates_the_calendar_from_the_workouts_per_week(
    store: FakePlanStore, catalog: Catalog
) -> None:
    # 6 voltas × 3 treinos = 18 treinos; a 5 por semana, 3,6 → cerca de 4 semanas
    output = _show(store, catalog, example_plan(), _profile(treinos_por_semana=5))
    assert "No ritmo de 5 treinos por semana, as 6 voltas levam cerca de 4 semanas" in output

    # a 2 por semana, 9 semanas
    output = _show(FakePlanStore(), catalog, example_plan(), _profile(treinos_por_semana=2))
    assert "No ritmo de 2 treinos por semana, as 6 voltas levam cerca de 9 semanas" in output


def test_show_estimates_the_calendar_at_three_a_week_when_the_profile_does_not_say(
    store: FakePlanStore, catalog: Catalog
) -> None:
    # o padrão da spec, 3 por semana: 18 treinos → 6 semanas
    profile = {key: value for key, value in _profile().items() if key != "treinos_por_semana"}
    output = _show(store, catalog, example_plan(), profile)
    assert "No ritmo de 3 treinos por semana, as 6 voltas levam cerca de 6 semanas" in output


def test_generate_summary_names_the_workouts_and_estimates_the_calendar(
    catalog: Catalog, llm: Callable[..., Any], store: FakePlanStore, profile_yaml: str
) -> None:
    profile = AthleteProfile.model_validate(_profile(treinos_por_semana=4))
    result = generate_plan(profile, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml)

    assert "3 treinos em sequência (Treino A, Treino B e Treino C)" in result.summary
    # 18 treinos a 4 por semana: 4,5 → cerca de 5 semanas
    assert "cerca de 5 semanas" in result.summary
