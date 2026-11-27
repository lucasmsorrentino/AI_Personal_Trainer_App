"""Buscas e filtros do catálogo: get, by_pattern, available e compact (T-016)."""

from pathlib import Path
from uuid import UUID

import pytest

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.vocab import BodyRegion, Equipment, MovementPattern

REPO = Path(__file__).resolve().parents[2]
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"

ALL_EQUIPMENT = frozenset(Equipment)

AGACHAMENTO = UUID("ba481fe3-f2f7-4165-979f-c7d6bddd3c61")  # carrega joelho, barra/rack
SUPINO = UUID("030a1214-7efe-4c48-9441-208a452b77cd")  # halteres, sem joelho
PALLOF = UUID("c7f55ab9-915d-4edc-afb1-d09dbe5e5a2c")  # elástico
EQUILIBRIO = UUID("25f682f0-6148-49da-83d5-6bd340e4c8de")  # só o corpo
PRANCHA = UUID("b43d6239-db1e-42e2-9506-70af449fa356")  # só o corpo
UNKNOWN = UUID("00000000-0000-4000-8000-000000000000")


@pytest.fixture
def catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


def test_get_returns_the_entry_of_the_uuid(catalog: Catalog) -> None:
    assert catalog.get(SUPINO).name == "Supino reto com halteres"


def test_get_accepts_the_uuid_as_text(catalog: Catalog) -> None:
    assert catalog.get(str(SUPINO)).name == "Supino reto com halteres"


def test_get_unknown_uuid_raises_key_error(catalog: Catalog) -> None:
    with pytest.raises(KeyError):
        catalog.get(UNKNOWN)


def test_by_pattern_keeps_file_order(catalog: Catalog) -> None:
    knee = catalog.by_pattern(MovementPattern.KNEE_DOMINANT)
    assert [entry.name for entry in knee] == [
        "Agachamento livre com barra",
        "Agachamento búlgaro com halteres",
        "Afundo reverso com halteres",
        # alternativas do exemplo (T-052), na ordem em que entraram no arquivo
        "Agachamento taça com halter",
        "Agachamento em passada com halteres",
        "Agachamento búlgaro com apoio no banco",
    ]


def test_by_pattern_of_other_pattern_is_empty(catalog: Catalog) -> None:
    only_supino = Catalog(catalog.entries[2:3])
    assert only_supino.by_pattern(MovementPattern.KNEE_DOMINANT) == ()


def test_without_dumbbells_the_dumbbell_exercises_disappear(catalog: Catalog) -> None:
    available = catalog.available(equipment=ALL_EQUIPMENT - {Equipment.DUMBBELLS})
    uuids = {entry.uuid for entry in available}
    assert SUPINO not in uuids
    assert AGACHAMENTO in uuids
    # 48 do mini (24 do T-014 + 24 alternativas do T-052) menos as 14 que precisam de halteres
    assert len(available) == 34
    assert all(Equipment.DUMBBELLS not in entry.equipment for entry in available)


def test_bodyweight_exercises_are_available_without_equipment(catalog: Catalog) -> None:
    bare = catalog.available()
    uuids = {entry.uuid for entry in bare}
    assert EQUILIBRIO in uuids
    assert PRANCHA in uuids
    assert all(not entry.equipment for entry in bare)


def test_knee_restriction_removes_exercises_that_load_knee(catalog: Catalog) -> None:
    available = catalog.available(
        equipment=ALL_EQUIPMENT, restricted_regions=[BodyRegion.KNEE]
    )
    uuids = {entry.uuid for entry in available}
    assert AGACHAMENTO not in uuids
    assert SUPINO in uuids
    assert all(BodyRegion.KNEE not in entry.loaded_regions for entry in available)


def test_excluded_exercise_disappears(catalog: Catalog) -> None:
    available = catalog.available(equipment=ALL_EQUIPMENT, excluded=[SUPINO])
    uuids = {entry.uuid for entry in available}
    assert SUPINO not in uuids
    assert len(available) == 47  # 48 do mini menos o supino excluído


def test_filters_combine(catalog: Catalog) -> None:
    available = catalog.available(
        equipment=ALL_EQUIPMENT - {Equipment.DUMBBELLS, Equipment.RESISTANCE_BAND},
        restricted_regions=[BodyRegion.KNEE],
        excluded=[PRANCHA],
    )
    uuids = {entry.uuid for entry in available}
    assert SUPINO not in uuids  # sem halteres
    assert PALLOF not in uuids  # sem elástico
    assert AGACHAMENTO not in uuids  # carrega joelho
    assert PRANCHA not in uuids
    assert EQUILIBRIO in uuids  # satisfaz os filtros combinados  # excluído
    for entry in available:
        assert not {Equipment.DUMBBELLS, Equipment.RESISTANCE_BAND} & set(entry.equipment)
        assert BodyRegion.KNEE not in entry.loaded_regions


def test_compact_for_prompt_is_stable_between_calls(catalog: Catalog) -> None:
    first = catalog.compact_for_prompt()
    second = catalog.compact_for_prompt()
    assert first == second
    assert len(first) == 48  # 24 do T-014 + 24 alternativas do T-052


def test_compact_for_prompt_keeps_file_order_with_only_prompt_fields(
    catalog: Catalog,
) -> None:
    compact = catalog.compact_for_prompt()
    assert len(compact) == 48
    assert [item.uuid for item in compact] == [entry.uuid for entry in catalog.entries]
    assert set(compact[0].model_dump()) == {
        "uuid",
        "name",
        "pattern",
        "laterality",
        "unit",
        "level",
        "mobility_region",
        "allowed_methods",
    }
