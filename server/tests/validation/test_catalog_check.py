"""Camada 2 do validador: o plano contra o catálogo e as restrições do perfil (T-018).

Cobre o aceite do T-018 com a fixture ``tests/fixtures/catalog_mini.yaml``: exercício fora
do catálogo; padrão, lateralidade ou unidade diferentes do catálogo; equipamento
indisponível; região restrita; exercício excluído; método fora dos permitidos. Cada regra
tem código estável (``catalogo.…``) e a mensagem não expõe dado do perfil.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.plan import MesocyclePlan
from coach.domain.vocab import Equipment
from coach.profile.model import Restricao
from coach.validation.catalog_check import RESTRICTED_REGION, blocking_regions, check

REPO = Path(__file__).resolve().parents[2]
EXAMPLE_PLAN = REPO / "coach" / "domain" / "examples" / "valid_3x_full_body.json"
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"

ALL_EQUIPMENT = frozenset(Equipment)

AGACHAMENTO = UUID("ba481fe3-f2f7-4165-979f-c7d6bddd3c61")  # barra, anilhas e rack; joelho
BULGARO = UUID("a3f53507-f032-406d-a75f-e1b06a31901e")  # joelho; só dupla_progressao
UNKNOWN = UUID("00000000-0000-4000-8000-000000000000")

MONDAY_SQUAT = "days[0].exercises[2]"  # agachamento livre com barra
TUESDAY_RDL = "days[1].exercises[3]"  # levantamento terra romeno com barra
TUESDAY_GLUTEUS = "days[1].exercises[5]"  # abdução de quadril: só dupla_progressao
FRIDAY_ROW = "days[2].exercises[2]"  # remada curvada com barra
FRIDAY_ROTATOR = "days[2].exercises[6]"  # rotação externa com elástico: repetições no catálogo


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


def test_example_plan_with_all_equipment_has_no_violations(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    assert check(plan, catalog, ALL_EQUIPMENT) == []


def test_exercise_outside_the_catalog_is_reported_with_its_path(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    def swap_uuid(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["exercise_id"] = str(UNKNOWN)

    result = check(_plan_changing(swap_uuid), catalog, ALL_EQUIPMENT)
    assert len(result) == 1
    assert result[0].code == "catalogo.exercicio_inexistente"
    assert result[0].path == f"{MONDAY_SQUAT}.exercise_id"
    assert str(UNKNOWN) in result[0].message


def test_pattern_diverging_from_the_catalog_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    def other_pattern(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["pattern"] = "dominante_de_quadril"

    result = check(_plan_changing(other_pattern), catalog, ALL_EQUIPMENT)
    assert len(result) == 1
    assert result[0].code == "catalogo.padrao_divergente"
    assert result[0].path == f"{MONDAY_SQUAT}.pattern"
    assert "dominante_de_joelho" in result[0].message


def test_laterality_diverging_from_the_catalog_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    def other_laterality(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["laterality"] = "unilateral"
        data["days"][0]["exercises"][2]["starting_side"] = "esquerdo"

    result = check(_plan_changing(other_laterality), catalog, ALL_EQUIPMENT)
    assert len(result) == 1
    assert result[0].code == "catalogo.lateralidade_divergente"
    assert result[0].path == f"{MONDAY_SQUAT}.laterality"


def test_unit_diverging_from_the_catalog_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    def other_unit(data: dict[str, Any]) -> None:
        data["days"][2]["exercises"][6]["unit"] = "segundos"

    result = check(_plan_changing(other_unit), catalog, ALL_EQUIPMENT)
    assert len(result) == 1
    assert result[0].code == "catalogo.unidade_divergente"
    assert result[0].path == f"{FRIDAY_ROTATOR}.unit"


def test_unavailable_equipment_is_reported_without_naming_the_equipment(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    result = check(plan, catalog, ALL_EQUIPMENT - {Equipment.BARBELL})
    # sem a barra, caem os básicos com barra e as duas alternativas que a pedem (T-052):
    # o supino reto com barra do supino de halteres e o desenvolvimento em pé com barra
    assert {(v.code, v.path) for v in result} == {
        ("catalogo.equipamento_indisponivel", f"{MONDAY_SQUAT}.exercise_id"),
        ("catalogo.equipamento_indisponivel", f"{TUESDAY_RDL}.exercise_id"),
        ("catalogo.equipamento_indisponivel", f"{FRIDAY_ROW}.exercise_id"),
        ("catalogo.alternativa_equipamento_indisponivel", "days[0].exercises[3].alternatives[0]"),
        ("catalogo.alternativa_equipamento_indisponivel", "days[2].exercises[3].alternatives[0]"),
    }
    # O que falta e o que o perfil tem não aparecem: é dado do perfil, não do plano.
    assert all("rack" not in v.message and "anilhas" not in v.message for v in result)
    assert all("halteres" not in v.message for v in result)


def test_restricted_region_is_reported_without_naming_the_region(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    result = check(plan, catalog, ALL_EQUIPMENT, restricted_regions={"joelho"})
    # além dos principais, as alternativas que carregam joelho também saem (T-052): a taça
    # do agachamento e o búlgaro com apoio do afundo (o preparo não tem alternativa)
    assert {(v.code, v.path) for v in result} == {
        ("catalogo.regiao_restrita", f"{MONDAY_SQUAT}.exercise_id"),
        ("catalogo.regiao_restrita", "days[2].exercises[4].exercise_id"),  # afundo reverso
        ("catalogo.alternativa_regiao_restrita", f"{MONDAY_SQUAT}.alternatives[0]"),  # taça
        ("catalogo.alternativa_regiao_restrita", "days[2].exercises[4].alternatives[0]"),
    }
    assert all("joelho" not in v.message for v in result)


def test_excluded_exercise_is_reported(catalog: Catalog, plan: MesocyclePlan) -> None:
    result = check(plan, catalog, ALL_EQUIPMENT, excluded={str(AGACHAMENTO)})
    assert len(result) == 1
    assert result[0].code == "catalogo.exercicio_excluido"
    assert result[0].path == f"{MONDAY_SQUAT}.exercise_id"


def test_method_outside_the_allowed_ones_is_reported(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    def other_method(data: dict[str, Any]) -> None:
        data["days"][1]["exercises"][5]["method"] = "carga_por_esforco"

    result = check(_plan_changing(other_method), catalog, ALL_EQUIPMENT)
    assert len(result) == 1
    assert result[0].code == "catalogo.metodo_nao_permitido"
    assert result[0].path == f"{TUESDAY_GLUTEUS}.method"
    assert "dupla_progressao" in result[0].message


def test_the_same_exercise_can_break_two_rules_at_once(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    result = check(
        plan,
        catalog,
        ALL_EQUIPMENT - {Equipment.BARBELL},
        restricted_regions={"joelho"},
    )
    same_exercise = [v for v in result if v.path == f"{MONDAY_SQUAT}.exercise_id"]
    # 5 violações dos principais e 4 das alternativas (2 de região e 2 de equipamento)
    assert len(result) == 9
    assert len(same_exercise) == 2
    assert {v.code for v in same_exercise} == {
        "catalogo.equipamento_indisponivel",
        "catalogo.regiao_restrita",
    }


DESENVOLVIMENTO = "days[2].exercises[3]"  # desenvolvimento com halteres em pé: carrega ombro
BARRA_FIXA = "days[1].exercises[2]"  # barra fixa pronada: carrega ombro


def _check_com_restricoes(
    catalog: Catalog, plan: MesocyclePlan, restricoes: list[Restricao]
) -> list[object]:
    """O ``check`` com as regiões que as restrições do perfil bloqueiam (T-050)."""
    return check(plan, catalog, ALL_EQUIPMENT, restricted_regions=blocking_regions(restricoes))


def test_restriction_that_only_warns_blocks_no_exercise_of_the_region(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    so_avisa = [
        Restricao(regiao="ombro", nota="dor por postura; fazer com cuidado", bloqueia=False)
    ]
    result = _check_com_restricoes(catalog, plan, so_avisa)
    assert all(v.code != RESTRICTED_REGION for v in result)


def test_blocking_restriction_still_blocks_overhead_press_and_pull_up(
    catalog: Catalog, plan: MesocyclePlan
) -> None:
    bloqueante = [Restricao(regiao="ombro", nota="cirurgia em 2024", bloqueia=True)]
    result = _check_com_restricoes(catalog, plan, bloqueante)
    restricted = {v.path for v in result if v.code == RESTRICTED_REGION}
    assert {f"{DESENVOLVIMENTO}.exercise_id", f"{BARRA_FIXA}.exercise_id"} <= restricted
    # com ombro bloqueado, as alternativas que carregam ombro também saem (T-052)
    assert {v.code for v in result} <= {RESTRICTED_REGION, "catalogo.alternativa_regiao_restrita"}
