"""O plano de exemplo traz versões e alternativas reais (RF-17, RF-18; T-051).

Guarda do exemplo do prompt. Os exercícios principais são os do catálogo mini (fixture do T-014);
as alternativas são UUIDs reais do catálogo do projeto (``catalog/exercises.yaml``), do mesmo
padrão de movimento. Os tetos de 25 e 40 minutos são os padrões do RF-17; quem os aplica no plano
gerado é o validador (T-052).
"""

from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from coach.catalog.loader import Catalog, load_catalog
from coach.domain import plan as plan_module
from coach.domain import vocab
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.rules import PlanLimits
from coach.domain.vocab import Block, WorkoutVersion
from coach.validation import duration

REPO = Path(__file__).resolve().parents[2]
PROJECT_CATALOG = REPO / "catalog" / "exercises.yaml"

VERSION_MINUTES_MAX = {"curta": 25, "media": 40}
KETTLEBELL_PLANK_ROW = UUID("768e0703-a04d-4d97-89ce-a49cd6be2b06")


@pytest.fixture
def plan() -> MesocyclePlan:
    return example_plan()


@pytest.fixture
def project_catalog() -> Catalog:
    return load_catalog(PROJECT_CATALOG)


@pytest.fixture
def mini(catalog_data: list[dict[str, Any]]) -> dict[str, CatalogEntry]:
    entries = (CatalogEntry.model_validate(raw) for raw in catalog_data)
    return {str(entry.uuid): entry for entry in entries}


def test_every_day_uses_the_three_versions(plan: MesocyclePlan) -> None:
    for day in plan.days:
        assert {ex.version for ex in day.exercises} == set(vocab.WorkoutVersion), day.label


def test_shorter_versions_are_a_beginning_of_the_full_session(plan: MesocyclePlan) -> None:
    for day in plan.days:
        orders = [ex.version.order for ex in day.exercises]
        assert orders == sorted(orders), day.label


def test_short_and_medium_versions_keep_the_whole_prep_and_a_strength_lift(
    plan: MesocyclePlan,
) -> None:
    for day in plan.days:
        prep = tuple(ex for ex in day.exercises if ex.block == Block.PREP)
        for version in (vocab.WorkoutVersion.SHORT, vocab.WorkoutVersion.MEDIUM):
            chosen = plan_module.exercises_for_version(day, version)
            assert chosen[: len(prep)] == prep, (day.label, version)
            assert any(ex.block == Block.STRENGTH for ex in chosen), (day.label, version)


def test_each_version_fits_its_time_on_the_pessimistic_estimate(plan: MesocyclePlan) -> None:
    # a leitura é pessimista (teto da faixa, 60 s por série fora do preparo, 280 s por
    # exercício de preparo) e o superset desconta só os descansos das rodadas emparelhadas;
    # cada versão do exemplo cabe no teto do RF-17
    limits = PlanLimits()
    for day in plan.days:
        for version, ceiling in VERSION_MINUTES_MAX.items():
            minutes = duration.estimate(day, limits, WorkoutVersion(version))
            assert minutes <= ceiling, (day.label, version, minutes)


def test_supersets_stay_inside_one_version(plan: MesocyclePlan) -> None:
    for day in plan.days:
        versions: dict[str, set[vocab.WorkoutVersion]] = {}
        for ex in day.exercises:
            if ex.superset_group:
                versions.setdefault(ex.superset_group, set()).add(ex.version)
        assert all(len(v) == 1 for v in versions.values()), day.label


def test_every_exercise_has_one_or_two_alternatives(plan: MesocyclePlan) -> None:
    # O preparo não tem alternativa (prompts/planner_v9.md). A prancha com remada de kettlebell
    # também não: o catálogo real não tem outro exercício anti-rotação unilateral não alternado,
    # e a alternativa é feita do mesmo jeito que o exercício (T-161).
    for day in plan.days:
        for ex in day.exercises:
            if ex.block == Block.PREP or ex.exercise_id == KETTLEBELL_PLANK_ROW:
                assert ex.alternatives == (), (day.label, ex.exercise_id)
            else:
                assert 1 <= len(ex.alternatives) <= 2, (day.label, ex.exercise_id)
    counts = {len(ex.alternatives) for day in plan.days for ex in day.exercises}
    assert {1, 2} <= counts


def test_alternatives_are_real_catalog_exercises_of_the_same_pattern(
    plan: MesocyclePlan, project_catalog: Catalog, mini: dict[str, CatalogEntry]
) -> None:
    for day in plan.days:
        for ex in day.exercises:
            main = mini[str(ex.exercise_id)]
            for uuid in ex.alternatives:
                alternative = project_catalog.get(uuid)
                assert alternative.pattern == ex.pattern, (main.name, alternative.name)
                assert alternative.name != main.name, main.name


def test_alternatives_of_equipment_exercises_use_other_equipment(
    plan: MesocyclePlan, project_catalog: Catalog, mini: dict[str, CatalogEntry]
) -> None:
    for day in plan.days:
        for ex in day.exercises:
            main = mini[str(ex.exercise_id)]
            if not main.equipment:
                continue
            for uuid in ex.alternatives:
                alternative = project_catalog.get(uuid)
                assert set(alternative.equipment) != set(main.equipment), (
                    main.name,
                    alternative.name,
                )


def test_the_same_exercise_has_the_same_alternatives_every_day(plan: MesocyclePlan) -> None:
    seen: dict[str, tuple[str, ...]] = {}
    for day in plan.days:
        for ex in day.exercises:
            alternatives = tuple(str(uuid) for uuid in ex.alternatives)
            assert seen.setdefault(str(ex.exercise_id), alternatives) == alternatives


def test_the_example_has_no_carry_and_an_anti_rotation_in_every_session(
    plan: MesocyclePlan,
) -> None:
    # spec, revisão 49: o catálogo do planejador não tem carregar; a anti-rotação é a regra de
    # toda sessão. O Treino B trocou a caminhada com carga pela prancha com remada de kettlebell.
    for day in plan.days:
        patterns = {ex.pattern for ex in day.exercises}
        assert vocab.MovementPattern.CARRY not in patterns, day.label
        assert vocab.MovementPattern.ANTI_ROTATION in patterns, day.label
