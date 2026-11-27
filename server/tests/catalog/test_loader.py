"""Carregador do catálogo: o mini carrega; a incoerência falha com a posição (T-016)."""

from pathlib import Path

import pytest

from coach.catalog.loader import Catalog, CatalogError, load_catalog

REPO = Path(__file__).resolve().parents[2]
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_catalog_mini_loads_in_file_order() -> None:
    catalog = load_catalog(CATALOG_MINI)
    assert isinstance(catalog, Catalog)
    # 24 do T-014 + as 24 alternativas do exemplo que entraram no T-052 (RF-18)
    assert len(catalog) == 48
    assert catalog.entries[0].name == "Agachamento livre com barra"
    assert catalog.entries[-1].name == "Canoinha (hollow)"


def test_catalog_is_immutable() -> None:
    catalog = load_catalog(CATALOG_MINI)
    with pytest.raises(AttributeError):
        catalog.novo_atributo = 1


def test_repeated_uuid_is_refused_with_both_positions() -> None:
    with pytest.raises(CatalogError) as caught:
        load_catalog(FIXTURES / "uuid_repetida.yaml")
    message = str(caught.value)
    assert "exercises[1]" in message
    assert "exercises[0]" in message
    assert "UUID" in message


def test_repeated_name_is_refused_with_both_positions() -> None:
    with pytest.raises(CatalogError) as caught:
        load_catalog(FIXTURES / "nome_repetido.yaml")
    message = str(caught.value)
    assert "exercises[1]" in message
    assert "exercises[0]" in message
    assert "nome" in message


def test_isometry_with_repetition_unit_is_refused_with_position() -> None:
    with pytest.raises(CatalogError) as caught:
        load_catalog(FIXTURES / "isometria_repeticoes.yaml")
    message = str(caught.value)
    assert "exercises[1]" in message
    assert "isometria" in message
    assert "segundos" in message


def test_suggested_method_outside_allowed_is_refused_with_position() -> None:
    with pytest.raises(CatalogError) as caught:
        load_catalog(FIXTURES / "metodo_sugerido_fora.yaml")
    message = str(caught.value)
    assert "exercises[1]" in message
    assert "suggested_method" in message


def test_mobility_without_range_of_motion_method_is_refused_with_position() -> None:
    with pytest.raises(CatalogError) as caught:
        load_catalog(FIXTURES / "mobilidade_metodo_errado.yaml")
    message = str(caught.value)
    assert "exercises[1]" in message
    assert "mobilidade" in message


def test_yaml_entry_without_the_field_is_not_alternating() -> None:
    """Entrada sem a marca carrega com «alternating» False (T-131)."""
    catalog = load_catalog(CATALOG_MINI)
    assert catalog.entries[0].alternating is False


def test_alternating_on_bilateral_is_a_catalog_error() -> None:
    with pytest.raises(CatalogError) as caught:
        load_catalog(FIXTURES / "alternado_bilateral.yaml")
    message = str(caught.value)
    assert "exercises[1]" in message
    assert "só exercício unilateral pode ser marcado como alternado" in message


def test_prompt_catalog_does_not_carry_alternating() -> None:
    """A marca não vai à IA: o CompactEntry não ganha «alternating» (T-131).

    O nível e a região do preparo entraram no T-176.
    """
    compact = load_catalog(CATALOG_MINI).compact_for_prompt()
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


def test_catalog_without_exercises_list_is_refused() -> None:
    with pytest.raises(CatalogError) as caught:
        load_catalog(FIXTURES / "sem_lista_exercises.yaml")
    assert "exercises" in str(caught.value)


def test_unreadable_catalog_file_is_refused_with_path(tmp_path: Path) -> None:
    missing = tmp_path / "missing.yaml"

    with pytest.raises(CatalogError) as caught:
        load_catalog(missing)

    assert str(missing) in str(caught.value)


def test_invalid_yaml_is_refused_with_path(tmp_path: Path) -> None:
    invalid = tmp_path / "invalid.yaml"
    invalid.write_text("exercises: [\n", encoding="utf-8")

    with pytest.raises(CatalogError) as caught:
        load_catalog(invalid)

    assert str(invalid) in str(caught.value)
