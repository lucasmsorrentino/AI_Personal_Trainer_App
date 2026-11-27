"""O conserto dentro do pipeline (T-082): entre a camada 1 e a camada 2.

O plano que só erra em alternativas volta **aprovado**: as camadas 2 e 3 conferem
o plano consertado, ``ValidationOutcome.plan`` traz o consertado e os avisos do
conserto acompanham ``warnings`` — no sucesso e na reprovação. As mensagens dos
avisos citam o plano e o catálogo, nunca o perfil (spec § Privacidade).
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
from coach.domain.rules import BalanceThresholds, PlanLimits
from coach.domain.vocab import Equipment
from coach.validation.pipeline import ValidationContext, validate_with_warnings

REPO = Path(__file__).resolve().parents[2]
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"

ALL_EQUIPMENT = frozenset(Equipment)

UNKNOWN = UUID("00000000-0000-4000-8000-000000000000")
GOBLET_SQUAT = "b7c6a444-90ea-4f5b-9fea-748311606eaa"  # taça: alternativa do agachamento
DEAD_BUG = "d4db2355-4c99-4d80-a179-6aeced7c7fed"  # «Dead bug», em repetições

MONDAY_SQUAT = "days[0].exercises[2]"  # agachamento livre: barra, anilhas e rack
MONDAY_PALLOF = "days[0].exercises[5]"  # Pallof press com elástico
MONDAY_PLANK = "days[0].exercises[6]"  # prancha frontal, em segundos

REMOVED = "aviso.alternativa_retirada"
ADDED = "aviso.alternativa_incluida"


@pytest.fixture
def catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


def _context(catalogo: Catalog, **overrides: Any) -> ValidationContext:
    values: dict[str, Any] = {
        "catalog": catalogo,
        "equipment": ALL_EQUIPMENT,
        "restricted_regions": (),
        "excluded": (),
        "thresholds": BalanceThresholds(),
        "limits": PlanLimits(),
        "session_minutes": 70,
    }
    values.update(overrides)
    return ValidationContext(**values)


def _text(mutate: Callable[[dict[str, Any]], None]) -> str:
    data = example_plan().model_dump(mode="json")
    mutate(data)
    return json.dumps(data, ensure_ascii=False)


# Catálogo sintético do teste de privacidade (T-086): mesmos moldes do
# test_repair — dominante de joelho bilateral em repetições — com nomes que não
# contêm nenhum valor do perfil, para que a checagem não passe por colisão.
PRIVACY_MAIN = "11111111-1111-4111-8111-111111111111"  # barra e anilhas
PRIVACY_EXCLUDED = "22222222-2222-4222-8222-222222222222"  # excluído do perfil
PRIVACY_DUMBBELL = "33333333-3333-4333-8333-333333333333"  # halteres que faltam
PRIVACY_REGION = "44444444-4444-4444-8444-444444444444"  # carrega a região bloqueada
PRIVACY_AVAILABLE = "55555555-5555-4555-8555-555555555555"  # sem barreira nenhuma

MISSING_EQUIPMENT = Equipment.DUMBBELLS  # «halteres»: o valor do perfil que falta
BLOCKED_REGION = "coluna_lombar"  # a região que bloqueia (em PT-BR: «coluna lombar»)


def _privacy_entry(
    uuid: str,
    name: str,
    *,
    equipment: tuple[str, ...] = (),
    regions: tuple[str, ...] = ("joelho",),
) -> CatalogEntry:
    return CatalogEntry.model_validate(
        {
            "uuid": uuid,
            "name": name,
            "pattern": "dominante_de_joelho",
            "laterality": "bilateral",
            "unit": "repeticoes",
            "equipment": list(equipment),
            "level": "intermediario",
            "loaded_regions": list(regions),
            "allowed_methods": ["carga_por_esforco", "dupla_progressao"],
            "suggested_method": "carga_por_esforco",
            "can_be_main_lift": True,
        }
    )


def _privacy_catalog() -> Catalog:
    return Catalog(
        [
            _privacy_entry(
                PRIVACY_MAIN, "Agachamento com barra", equipment=("barra", "anilhas")
            ),
            _privacy_entry(PRIVACY_EXCLUDED, "Agachamento alfa"),
            _privacy_entry(PRIVACY_DUMBBELL, "Agachamento beta", equipment=("halteres",)),
            _privacy_entry(
                PRIVACY_REGION, "Agachamento gama", regions=("coluna_lombar",)
            ),
            _privacy_entry(PRIVACY_AVAILABLE, "Agachamento delta"),
        ]
    )


def _privacy_exercise(main: str, alternatives: list[str]) -> dict[str, Any]:
    return {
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


def _privacy_plan_text(exercises: list[dict[str, Any]]) -> str:
    data = {
        "progression_weeks": 5,
        "days": [{"position": 1, "exercises": exercises}],
        "rationale": "Dois exercícios para conferir a privacidade dos avisos.",
    }
    return json.dumps(data, ensure_ascii=False)


def test_pipeline_approves_plan_with_only_alternative_errors(catalog: Catalog) -> None:
    # válido em tudo, menos em duas alternativas (unidade e UUID inexistente):
    # o conserto resolve as duas antes das camadas 2 e 3, e o plano volta aprovado
    def two_bad_alternatives(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][6]["alternatives"] = [DEAD_BUG]
        data["days"][0]["exercises"][5]["alternatives"] = [str(UNKNOWN)]

    outcome = validate_with_warnings(_text(two_bad_alternatives), _context(catalog))
    assert isinstance(outcome.plan, MesocyclePlan)
    assert outcome.violations == []
    assert [(warning.code, warning.path) for warning in outcome.warnings] == [
        (REMOVED, f"{MONDAY_PALLOF}.alternatives"),
        (REMOVED, f"{MONDAY_PLANK}.alternatives"),
    ]
    # o plano aprovado é o consertado, não o texto que entrou
    assert outcome.plan != example_plan()
    assert outcome.plan.days[0].exercises[5].alternatives == ()
    assert outcome.plan.days[0].exercises[6].alternatives == ()


def test_approved_plan_comes_without_the_note_and_with_the_warning(catalog: Catalog) -> None:
    def numbered_note(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["notes"] = "Faça 10 de cada lado."

    outcome = validate_with_warnings(_text(numbered_note), _context(catalog))
    assert isinstance(outcome.plan, MesocyclePlan)
    assert outcome.violations == []
    assert outcome.plan.days[0].exercises[2].notes == ""
    assert [(warning.code, warning.path) for warning in outcome.warnings] == [
        ("aviso.nota_com_numero", f"{MONDAY_SQUAT}.notes")
    ]


def test_repair_warnings_follow_the_violations_when_the_plan_is_rejected(
    catalog: Catalog,
) -> None:
    # a alternativa inexistente é consertada, mas o padrão do principal não: o plano
    # continua reprovado e os avisos do conserto vêm junto em warnings
    def alternative_and_pattern(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][5]["alternatives"] = [str(UNKNOWN)]
        data["days"][0]["exercises"][2]["pattern"] = "dominante_de_quadril"

    outcome = validate_with_warnings(_text(alternative_and_pattern), _context(catalog))
    assert outcome.plan is None
    assert "catalogo.padrao_divergente" in {violation.code for violation in outcome.violations}
    assert [warning.code for warning in outcome.warnings] == [REMOVED]


def test_repair_messages_never_cite_profile_values() -> None:
    # perfil com valores reconhecíveis — halteres que faltam, coluna_lombar que
    # bloqueia e a UUID do «Agachamento alfa» excluído — e um plano em que o
    # conserto retira uma alternativa por cada motivo e preenche as duas vagas
    # com a única candidata disponível: nenhuma mensagem de aviso do conserto
    # cita o equipamento que falta, a região que bloqueia (com underscore ou
    # espaço) nem a UUID do excluído; só plano e catálogo (T-086; spec §
    # Privacidade; o nome de catálogo pode conter «barra», porque é dado do
    # catálogo, não do perfil)
    catalog = _privacy_catalog()
    context = _context(
        catalog,
        equipment=ALL_EQUIPMENT - {MISSING_EQUIPMENT},
        restricted_regions={BLOCKED_REGION},
        excluded={PRIVACY_EXCLUDED},
    )
    text = _privacy_plan_text(
        [
            _privacy_exercise(PRIVACY_MAIN, alternatives=[PRIVACY_EXCLUDED]),
            _privacy_exercise(
                PRIVACY_MAIN, alternatives=[PRIVACY_DUMBBELL, PRIVACY_REGION]
            ),
        ]
    )
    outcome = validate_with_warnings(text, context)
    repair_codes = {REMOVED, ADDED, "aviso.metodo_corrigido"}
    repair_warnings = [warning for warning in outcome.warnings if warning.code in repair_codes]
    assert [warning.code for warning in repair_warnings] == [
        REMOVED,
        ADDED,
        REMOVED,
        REMOVED,
        ADDED,
    ]
    forbidden = [MISSING_EQUIPMENT.value, BLOCKED_REGION, "coluna lombar", PRIVACY_EXCLUDED]
    for warning in repair_warnings:
        for value in forbidden:
            assert value not in warning.message, warning.message
