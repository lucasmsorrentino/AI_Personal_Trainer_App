"""Exercício retirado do catálogo do planejador (T-187): o planejador não o vê, o Coach o lê.

O campo ``planner: false`` marca a entrada retirada. Ela segue no arquivo e em ``Catalog.get`` (o
plano em vigor ainda a usa), mas fica fora do que o planejador enxerga: o catálogo do prompt e o
filtro de disponibilidade. O oráculo das entradas reais são as UUIDs do wger.
"""

from pathlib import Path
from uuid import UUID

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.vocab import Equipment, MovementPattern
from coach.planner.planner import catalog_for_prompt
from coach.profile.model import AthleteProfile
from tests.planner.conftest import PERFIL_BASE

REPO = Path(__file__).resolve().parents[2]
CATALOGO = REPO / "catalog" / "exercises.yaml"
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"

ALL_EQUIPMENT = frozenset(Equipment)

RETIRED = "99999999-9999-4999-8999-999999999999"
TWIN = "88888888-8888-4888-8888-888888888888"

CAMINHADA_DO_FAZENDEIRO = "3393db0b-98b7-4d53-a0d4-985f97875295"
CAMINHADA_UNILATERAL = "b6c19c36-34be-4d9f-8c07-8bdf9ab3ba1a"
LEVANTAR_TURCO = "309bfd2b-1af4-49db-b64b-d7d7c7dd39bb"


def _body_weight_entry(uuid: str, name: str, **extra: bool) -> CatalogEntry:
    return CatalogEntry.model_validate(
        {
            "uuid": uuid,
            "name": name,
            "pattern": "core",
            "laterality": "bilateral",
            "unit": "segundos",
            "equipment": [],
            "level": "iniciante",
            "loaded_regions": [],
            "allowed_methods": ["por_tempo"],
            "suggested_method": "por_tempo",
            "can_be_main_lift": False,
            **extra,
        }
    )


def _catalog_with_a_retired_and_a_twin() -> Catalog:
    """O catálogo mini mais duas entradas iguais, só uma retirada: o gêmeo é o controle."""
    return Catalog(
        [
            *load_catalog(CATALOG_MINI),
            _body_weight_entry(RETIRED, "Prancha retirada", planner=False),
            _body_weight_entry(TWIN, "Prancha do gêmeo"),
        ]
    )


def test_an_entry_is_in_the_planner_catalog_unless_it_says_otherwise() -> None:
    assert _body_weight_entry(TWIN, "Sem a marca").planner is True


def test_get_finds_a_retired_exercise() -> None:
    catalog = _catalog_with_a_retired_and_a_twin()

    assert catalog.get(RETIRED).name == "Prancha retirada"
    assert catalog.get(UUID(RETIRED)).planner is False


def test_a_retired_exercise_is_not_in_the_catalog_the_planner_sees() -> None:
    catalog = _catalog_with_a_retired_and_a_twin()
    perfil = AthleteProfile.model_validate(PERFIL_BASE)

    prompt = catalog_for_prompt(perfil, catalog)

    assert TWIN in prompt, "o controle: o gêmeo não retirado tem que estar no prompt"
    assert RETIRED not in prompt
    assert "Prancha retirada" not in prompt


def test_a_retired_exercise_is_not_available_to_the_profile() -> None:
    catalog = _catalog_with_a_retired_and_a_twin()

    available = {str(e.uuid) for e in catalog.available(ALL_EQUIPMENT)}

    assert TWIN in available
    assert RETIRED not in available


def test_a_retired_exercise_is_not_in_the_compact_list_nor_in_the_pattern_list() -> None:
    catalog = _catalog_with_a_retired_and_a_twin()

    assert RETIRED not in {str(e.uuid) for e in catalog.compact_for_prompt()}
    assert RETIRED not in {str(e.uuid) for e in catalog.by_pattern(MovementPattern.CORE)}
    assert TWIN in {str(e.uuid) for e in catalog.by_pattern(MovementPattern.CORE)}


def test_the_three_carries_stay_in_the_file_marked_as_retired() -> None:
    catalog = load_catalog(CATALOGO)

    for uuid in (CAMINHADA_DO_FAZENDEIRO, CAMINHADA_UNILATERAL, LEVANTAR_TURCO):
        entry = catalog.get(uuid)
        assert entry.planner is False, f"«{entry.name}» devia estar marcado como retirado"
        assert entry.pattern == MovementPattern.CARRY


def test_the_planner_sees_no_carry_even_with_every_equipment() -> None:
    catalog = load_catalog(CATALOGO)

    seen = catalog.available(ALL_EQUIPMENT)
    carries = [e.name for e in seen if e.pattern == MovementPattern.CARRY]
    assert not carries
