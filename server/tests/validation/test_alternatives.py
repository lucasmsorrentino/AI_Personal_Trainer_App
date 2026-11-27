"""Camada 2 para as alternativas de máquina ocupada (RF-18; SPEC-002 § Alternativas).

Cada alternativa do exemplo passa pelas conferências de catálogo: existe, tem o padrão e a
unidade do principal, cabe no equipamento do perfil, não está excluída e respeita as
restrições que bloqueiam. O principal com barra, polia, rack ou banco tem ao menos uma
alternativa com outro equipamento (``regra.sem_alternativa``). As mensagens não expõem dado
do perfil (regra do T-018).
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.vocab import Equipment
from coach.prompts import example_plan_text
from coach.validation.catalog_check import alternative_violations, check
from coach.validation.pipeline import ValidationContext, validate, validate_with_warnings

REPO = Path(__file__).resolve().parents[2]
EXAMPLE_PLAN = REPO / "coach" / "domain" / "examples" / "valid_3x_full_body.json"
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"
CATALOG = REPO / "catalog" / "exercises.yaml"

ALL_EQUIPMENT = frozenset(Equipment)

UNKNOWN = UUID("00000000-0000-4000-8000-000000000000")

# Índices do exemplo (coach/domain/examples/valid_3x_full_body.json):
MONDAY_BALANCE = "days[0].exercises[0]"  # equilíbrio unipodal, só o corpo
MONDAY_HIP_9090 = "days[0].exercises[1]"  # mobilidade de quadril 90/90, só o corpo
MONDAY_SQUAT = "days[0].exercises[2]"  # agachamento livre: barra, anilhas e rack
MONDAY_PALLOF = "days[0].exercises[5]"  # Pallof press com elástico
MONDAY_PLANK = "days[0].exercises[6]"  # prancha frontal, em segundos
TUESDAY_PULLUP = "days[1].exercises[2]"  # barra fixa pronada; alternativa é na polia
FRIDAY_ROW = "days[2].exercises[2]"  # remada curvada com barra; 1ª alternativa é na polia
FRIDAY_ROTATOR = "days[2].exercises[6]"  # rotação externa com elástico; 2ª é na polia

SINGLE_LEG_RDL_BODYWEIGHT = "957ca37c-b6d7-4c30-8ba9-9512b0fa2659"  # terra unilateral, só o corpo
DEAD_BUG = "d4db2355-4c99-4d80-a179-6aeced7c7fed"  # «Dead bug», em repetições
OPEN_BOOK = "164b83aa-195e-4eed-b820-b81df950d9bb"  # rotação torácica: carrega coluna torácica
GOBLET_SQUAT = "b7c6a444-90ea-4f5b-9fea-748311606eaa"  # taça: alternativa do agachamento


@pytest.fixture
def catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


@pytest.fixture
def plan() -> MesocyclePlan:
    return MesocyclePlan.model_validate_json(EXAMPLE_PLAN.read_text(encoding="utf-8"))


def _plan_changing(mutate: Callable[[dict[str, Any]], None]) -> MesocyclePlan:
    """O exemplo com uma mutação, revalidado como plano (o input da camada 2)."""
    data: dict[str, Any] = json.loads(EXAMPLE_PLAN.read_text(encoding="utf-8"))
    mutate(data)
    return MesocyclePlan.model_validate(data)


# --- o exemplo ------------------------------------------------------------------------------------


def test_mini_catalog_carries_every_alternative_of_the_example(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    # a saída do T-051: as alternativas do exemplo entram no catálogo mini com as mesmas UUIDs
    known = {entry.uuid for entry in catalog}
    for day in plan.days:
        for exercise in day.exercises:
            for uuid in exercise.alternatives:
                assert uuid in known, (day.label, exercise.exercise_id, uuid)
                assert catalog.get(uuid).pattern == exercise.pattern


def test_example_with_all_equipment_has_no_alternative_violations(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    assert check(plan, catalog, ALL_EQUIPMENT) == []


def test_example_passes_the_whole_validator_with_the_mini_catalog(catalog: Catalog) -> None:
    context = ValidationContext(
        catalog=catalog,
        session_minutes=70,
        equipment=ALL_EQUIPMENT,
    )
    assert validate(example_plan_text(), context) == example_plan()


# --- cada alternativa, contra o catálogo e o perfil -----------------------------------------------


def test_alternative_outside_the_catalog_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    def swap_uuid(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][5]["alternatives"] = [str(UNKNOWN)]

    result = check(_plan_changing(swap_uuid), catalog, ALL_EQUIPMENT)
    assert [v.code for v in result] == ["catalogo.alternativa_inexistente"]
    assert result[0].path == f"{MONDAY_PALLOF}.alternatives[0]"


def test_alternative_of_another_pattern_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    def other_pattern(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][1]["alternatives"] = [SINGLE_LEG_RDL_BODYWEIGHT]

    result = check(_plan_changing(other_pattern), catalog, ALL_EQUIPMENT)
    assert [v.code for v in result] == ["catalogo.alternativa_padrao_divergente"]
    assert result[0].path == f"{MONDAY_HIP_9090}.alternatives[0]"


def test_alternative_in_another_unit_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    # a prancha é em segundos e o «Dead bug», em repetições: a alternativa segue a prescrição
    def other_unit(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][6]["alternatives"] = [DEAD_BUG]

    result = check(_plan_changing(other_unit), catalog, ALL_EQUIPMENT)
    assert [v.code for v in result] == ["catalogo.alternativa_unidade"]
    assert result[0].path == f"{MONDAY_PLANK}.alternatives[0]"


def test_alternative_that_needs_unavailable_equipment_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    result = check(plan, catalog, ALL_EQUIPMENT - {Equipment.CABLE})
    assert {(v.code, v.path) for v in result} == {
        ("catalogo.alternativa_equipamento_indisponivel", f"{TUESDAY_PULLUP}.alternatives[0]"),
        ("catalogo.alternativa_equipamento_indisponivel", f"{FRIDAY_ROW}.alternatives[0]"),
        ("catalogo.alternativa_equipamento_indisponivel", f"{FRIDAY_ROTATOR}.alternatives[1]"),
    }
    # o que falta e o que o perfil tem não aparecem: é dado do perfil, não do plano
    assert all("polia" not in v.message for v in result)


def test_alternative_loading_a_restricted_region_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    # nenhuma alternativa do exemplo carrega coluna torácica (o preparo não tem alternativa):
    # a alternativa que carrega a região vem de um plano com a rotação torácica de alternativa
    def thoracic_alternative(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][1]["alternatives"] = [OPEN_BOOK]

    result = check(
        _plan_changing(thoracic_alternative),
        catalog,
        ALL_EQUIPMENT,
        restricted_regions={"coluna_toracica"},
    )
    assert [(v.code, v.path) for v in result] == [
        ("catalogo.alternativa_regiao_restrita", f"{MONDAY_HIP_9090}.alternatives[0]"),
    ]
    assert all("coluna_toracica" not in v.message for v in result)


def test_excluded_alternative_is_reported(catalog: Catalog, plan: MesocyclePlan) -> None:
    result = check(plan, catalog, ALL_EQUIPMENT, excluded={GOBLET_SQUAT})
    assert [v.code for v in result] == ["catalogo.alternativa_excluida"]
    assert result[0].path == f"{MONDAY_SQUAT}.alternatives[0]"


# --- o principal com equipamento ocupável traz alternativa com outro equipamento ------------------


def test_equipment_exercise_without_alternative_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    def no_alternatives(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["alternatives"] = []

    result = check(_plan_changing(no_alternatives), catalog, ALL_EQUIPMENT)
    assert [v.code for v in result] == ["regra.sem_alternativa"]
    assert result[0].path == f"{MONDAY_SQUAT}.alternatives"


BARBELL_MAIN = "11111111-1111-4111-8111-111111111111"  # barra e anilhas
SAME_EQUIPMENT_ALT = "22222222-2222-4222-8222-222222222222"  # barra e anilhas de novo
OTHER_EQUIPMENT_ALT = "33333333-3333-4333-8333-333333333333"  # halteres
BODYWEIGHT_MAIN = "44444444-4444-4444-8444-444444444444"  # só o corpo


def _entry(uuid: str, name: str, *, equipment: tuple[str, ...]) -> CatalogEntry:
    return CatalogEntry.model_validate(
        {
            "uuid": uuid,
            "name": name,
            "pattern": "dominante_de_joelho",
            "laterality": "bilateral",
            "unit": "repeticoes",
            "equipment": list(equipment),
            "level": "intermediario",
            "loaded_regions": ["joelho"],
            "allowed_methods": ["carga_por_esforco", "dupla_progressao"],
            "suggested_method": "carga_por_esforco",
            "can_be_main_lift": True,
        }
    )


@pytest.fixture
def synthetic() -> Catalog:
    return Catalog(
        [
            _entry(BARBELL_MAIN, "Agachamento livre com barra", equipment=("barra", "anilhas")),
            _entry(
                SAME_EQUIPMENT_ALT, "Agachamento com barra guiada", equipment=("barra", "anilhas")
            ),
            _entry(OTHER_EQUIPMENT_ALT, "Agachamento taça com halter", equipment=("halteres",)),
            _entry(BODYWEIGHT_MAIN, "Agachamento sem carga", equipment=()),
        ]
    )


def _plan_with(main: str, alternatives: list[str]) -> MesocyclePlan:
    exercise = {
        "exercise_id": main,
        "block": "forca",
        "pattern": "dominante_de_joelho",
        "laterality": "bilateral",
        "starting_side": "ambos",
        "method": "carga_por_esforco",
        "unit": "repeticoes",
        "sets": 3,
        "range_min": 3,
        "range_max": 6,
        "target_rir": 2,
        "rest_seconds": 120,
        "superset_group": "",
        "notes": "",
        "version": "curta",
        "alternatives": alternatives,
    }
    return MesocyclePlan.model_validate(
        {
            "progression_weeks": 5,
            "days": [{"position": 1, "exercises": [exercise]}],
            "rationale": "Um exercício para as alternativas.",
        }
    )


def test_alternative_with_the_same_equipment_does_not_count(synthetic: Catalog) -> None:
    result = check(_plan_with(BARBELL_MAIN, [SAME_EQUIPMENT_ALT]), synthetic, ALL_EQUIPMENT)
    assert [v.code for v in result] == [
        "catalogo.alternativa_mesmo_equipamento",
        "regra.sem_alternativa",
    ]


@pytest.mark.parametrize(
    ("alternatives", "bad_index"),
    [
        ([OTHER_EQUIPMENT_ALT, SAME_EQUIPMENT_ALT], 1),
        ([SAME_EQUIPMENT_ALT, OTHER_EQUIPMENT_ALT], 0),
    ],
)
def test_alternative_with_the_same_equipment_is_reported_even_beside_a_valid_one(
    synthetic: Catalog, alternatives: list[str], bad_index: int
) -> None:
    result = check(_plan_with(BARBELL_MAIN, alternatives), synthetic, ALL_EQUIPMENT)
    assert [v.code for v in result] == ["catalogo.alternativa_mesmo_equipamento"]
    assert result[0].path == f"days[0].exercises[0].alternatives[{bad_index}]"


def test_pipeline_repairs_a_second_alternative_with_the_same_equipment_as_the_main_lift(
    catalog: Catalog,
) -> None:
    # T-082: o conserto, antes da camada 2, retira a alternativa com o mesmo
    # equipamento do principal; a válida fica e o plano volta aprovado com o aviso
    extended = Catalog(
        [
            *catalog,
            _entry(
                SAME_EQUIPMENT_ALT,
                "Agachamento frontal com barra no rack",
                equipment=("barra", "anilhas", "rack"),
            ),
        ]
    )
    data: dict[str, Any] = json.loads(EXAMPLE_PLAN.read_text(encoding="utf-8"))
    data["days"][0]["exercises"][2]["alternatives"] = [GOBLET_SQUAT, SAME_EQUIPMENT_ALT]
    context = ValidationContext(
        catalog=extended,
        session_minutes=70,
        equipment=ALL_EQUIPMENT,
    )
    outcome = validate_with_warnings(json.dumps(data), context)
    assert isinstance(outcome.plan, MesocyclePlan)
    assert outcome.violations == []
    assert outcome.plan.days[0].exercises[2].alternatives == (UUID(GOBLET_SQUAT),)
    assert [(warning.code, warning.path) for warning in outcome.warnings] == [
        ("aviso.alternativa_retirada", f"{MONDAY_SQUAT}.alternatives")
    ]


def test_alternative_with_other_equipment_satisfies_the_rule(synthetic: Catalog) -> None:
    assert check(_plan_with(BARBELL_MAIN, [OTHER_EQUIPMENT_ALT]), synthetic, ALL_EQUIPMENT) == []


def test_bodyweight_exercise_does_not_need_an_alternative(synthetic: Catalog) -> None:
    assert check(_plan_with(BODYWEIGHT_MAIN, []), synthetic, ALL_EQUIPMENT) == []


# --- a alternativa é feita do mesmo jeito: mesma lateralidade e o mesmo «alternado» (T-161) ------
# O oráculo são entradas reais do catálogo, pelo nome e pela UUID escritas à mão.

BENT_OVER_BARBELL_ROW = UUID("4af6dbd9-8991-484b-9810-68f117c21edf")  # bilateral, barra e anilhas
SINGLE_ARM_DUMBBELL_ROW = UUID("94a5c406-7bcd-47f3-9687-bdf92a763932")  # unilateral, halter e banco
SEATED_CABLE_ROW = UUID("0ecfec6f-5d0f-4e8a-8d37-f6203a8923b8")  # bilateral, polia
PALLOF_CABLE = UUID("e56f2970-e4c9-45eb-8e8c-52abb590e7a6")  # bilateral, polia
BIRD_DOG = UUID("6349365e-e901-4280-a1b7-65734986f47d")  # unilateral e alternado, só o corpo
KETTLEBELL_PLANK_ROW = UUID("768e0703-a04d-4d97-89ce-a49cd6be2b06")  # unilateral, não alternado

LATERALITY_MISMATCH = "catalogo.alternativa_lateralidade"


@pytest.fixture(scope="module")
def real_catalog() -> Catalog:
    return load_catalog(CATALOG)


def _codes(main: UUID, alternative: UUID, catalog: Catalog) -> list[str]:
    violations = alternative_violations(
        alternative, catalog.get(main), catalog, ALL_EQUIPMENT, at="alternatives[0]"
    )
    return [violation.code for violation in violations]


def test_a_unilateral_alternative_of_a_bilateral_exercise_is_reported(
    real_catalog: Catalog,
) -> None:
    violations = alternative_violations(
        SINGLE_ARM_DUMBBELL_ROW,
        real_catalog.get(BENT_OVER_BARBELL_ROW),
        real_catalog,
        ALL_EQUIPMENT,
        at="days[2].exercises[2].alternatives[0]",
    )
    assert [(v.code, v.path) for v in violations] == [
        (LATERALITY_MISMATCH, "days[2].exercises[2].alternatives[0]")
    ]
    message = violations[0].message
    assert "Remada unilateral com um halter" in message
    assert "unilateral" in message
    assert "bilateral" in message


def test_a_unilateral_alternative_of_a_bilateral_cable_exercise_is_reported(
    real_catalog: Catalog,
) -> None:
    # o «Bird dog» é unilateral e alternado; o «Pallof press na polia», bilateral
    assert _codes(PALLOF_CABLE, BIRD_DOG, real_catalog) == [LATERALITY_MISMATCH]


def test_an_alternating_alternative_of_a_non_alternating_exercise_is_reported(
    real_catalog: Catalog,
) -> None:
    # as duas são unilaterais; o «Bird dog» troca de lado a cada repetição, a prancha não
    violations = alternative_violations(
        BIRD_DOG,
        real_catalog.get(KETTLEBELL_PLANK_ROW),
        real_catalog,
        ALL_EQUIPMENT,
        at="alternatives[0]",
    )
    assert [v.code for v in violations] == [LATERALITY_MISMATCH]
    assert "alternado" in violations[0].message
    assert "unilateral" in violations[0].message


def test_a_non_alternating_alternative_of_an_alternating_exercise_is_reported(
    real_catalog: Catalog,
) -> None:
    assert _codes(BIRD_DOG, KETTLEBELL_PLANK_ROW, real_catalog) == [LATERALITY_MISMATCH]


def test_an_alternative_with_the_same_laterality_has_no_violation(real_catalog: Catalog) -> None:
    assert _codes(BENT_OVER_BARBELL_ROW, SEATED_CABLE_ROW, real_catalog) == []


def test_the_layer_two_check_reports_the_laterality_of_the_alternative_by_its_path(
    real_catalog: Catalog,
) -> None:
    exercise = {
        "exercise_id": str(BENT_OVER_BARBELL_ROW),
        "block": "forca",
        "pattern": "puxar_horizontal",
        "laterality": "bilateral",
        "starting_side": "ambos",
        "method": "carga_por_esforco",
        "unit": "repeticoes",
        "sets": 3,
        "range_min": 5,
        "range_max": 8,
        "target_rir": 2,
        "rest_seconds": 120,
        "superset_group": "",
        "notes": "",
        "version": "curta",
        "alternatives": [str(SEATED_CABLE_ROW), str(SINGLE_ARM_DUMBBELL_ROW)],
    }
    plan = MesocyclePlan.model_validate(
        {
            "progression_weeks": 5,
            "days": [{"position": 1, "exercises": [exercise]}],
            "rationale": "Uma remada com duas alternativas.",
        }
    )
    result = check(plan, real_catalog, ALL_EQUIPMENT)
    assert [(v.code, v.path) for v in result] == [
        (LATERALITY_MISMATCH, "days[0].exercises[0].alternatives[1]")
    ]


# --- o exemplo do prompt cumpre a regra contra o catálogo real (T-161) --------------------------


def test_example_alternatives_made_the_same_way_in_the_real_catalog(
    plan: MesocyclePlan, real_catalog: Catalog
) -> None:
    # O exemplo foi escrito sobre o catálogo mini; o real só traz parte dos exercícios dele, por
    # UUID. Cada par principal-alternativa que existe nos dois catálogos tem de cumprir a regra.
    reported = []
    for day in plan.days:
        for position, exercise in enumerate(day.exercises):
            if not any(entry.uuid == exercise.exercise_id for entry in real_catalog):
                continue
            for alternative in exercise.alternatives:
                if not any(entry.uuid == alternative for entry in real_catalog):
                    continue
                reported += [
                    f"dia {day.position}, exercício {position}: {violation.message}"
                    for violation in alternative_violations(
                        alternative,
                        real_catalog.get(exercise.exercise_id),
                        real_catalog,
                        ALL_EQUIPMENT,
                    )
                ]

    assert not reported, "\n".join(reported)


def test_example_warmup_exercises_have_no_alternative(plan: MesocyclePlan) -> None:
    # prompts/planner_v9.md: «No bloco preparo, alternatives fica sempre vazia».
    with_alternative = [
        f"dia {day.position}, exercício {position}"
        for day in plan.days
        for position, exercise in enumerate(day.exercises)
        if exercise.block == "preparo" and exercise.alternatives
    ]

    assert not with_alternative, "preparo com alternativa: " + "; ".join(with_alternative)
