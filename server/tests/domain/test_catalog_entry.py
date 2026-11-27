"""CatalogEntry e o catálogo mini de testes (SPEC-001 § CatalogEntry)."""

from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from coach.domain import vocab
from coach.domain.catalog import CatalogEntry
from coach.domain.violations import json_path


def _refusal_paths(entry: dict[str, Any]) -> list[str]:
    with pytest.raises(ValidationError) as caught:
        CatalogEntry.model_validate(entry)
    return [json_path(error["loc"]) for error in caught.value.errors()]


def test_catalog_mini_loads(catalog_data: list[dict[str, Any]]) -> None:
    entries = [CatalogEntry.model_validate(raw) for raw in catalog_data]
    # 24 entradas do T-014 + as alternativas do exemplo que entraram no T-052 (RF-18)
    assert 18 <= len(entries) <= 60
    assert all(isinstance(entry.uuid, UUID) for entry in entries)
    assert len({entry.uuid for entry in entries}) == len(entries)
    assert len({entry.name for entry in entries}) == len(entries)


def test_catalog_mini_covers_every_pattern(catalog_data: list[dict[str, Any]]) -> None:
    patterns = {CatalogEntry.model_validate(raw).pattern for raw in catalog_data}
    assert patterns == set(vocab.MovementPattern)


def test_catalog_mini_has_exercises_for_every_block(catalog_data: list[dict[str, Any]]) -> None:
    entries = [CatalogEntry.model_validate(raw) for raw in catalog_data]
    p = vocab.MovementPattern
    main_lifts = {e.pattern for e in entries if e.can_be_main_lift}
    unilateral_legs = {
        e.pattern
        for e in entries
        if e.laterality == "unilateral" and e.pattern in vocab.LEG_PATTERNS
    }
    assert {p("equilibrio"), p("mobilidade")} <= {e.pattern for e in entries}  # preparo
    assert main_lifts >= vocab.LEG_PATTERNS | vocab.PUSH_PATTERNS | vocab.PULL_PATTERNS  # força
    assert unilateral_legs == set(vocab.LEG_PATTERNS)  # unilateral e estabilidade
    assert {e.pattern for e in entries} >= vocab.PREVENTION_PATTERNS  # prevenção


def test_main_lifts_are_bilateral_and_progress_by_effort(
    catalog_data: list[dict[str, Any]],
) -> None:
    for raw in catalog_data:
        entry = CatalogEntry.model_validate(raw)
        if entry.can_be_main_lift:
            assert entry.laterality == "bilateral", entry.name
            assert "carga_por_esforco" in entry.allowed_methods, entry.name


def test_invalid_uuid_is_refused(catalog_data: list[dict[str, Any]]) -> None:
    entry = catalog_data[0] | {"uuid": "ba481fe3-nao-e-uuid"}
    assert "uuid" in _refusal_paths(entry)


def test_numeric_wger_id_is_not_accepted_as_uuid(catalog_data: list[dict[str, Any]]) -> None:
    entry = catalog_data[0] | {"uuid": 615}
    assert "uuid" in _refusal_paths(entry)


def test_suggested_method_outside_allowed_is_refused(catalog_data: list[dict[str, Any]]) -> None:
    entry = catalog_data[0] | {
        "allowed_methods": ["dupla_progressao"],
        "suggested_method": "carga_por_esforco",
    }
    assert "suggested_method" in _refusal_paths(entry)


def test_empty_allowed_methods_is_refused(catalog_data: list[dict[str, Any]]) -> None:
    entry = catalog_data[0] | {"allowed_methods": []}
    assert "allowed_methods" in _refusal_paths(entry)


def test_repeated_values_in_lists_are_refused(catalog_data: list[dict[str, Any]]) -> None:
    entry = catalog_data[0] | {"equipment": ["barra", "barra"]}
    assert "equipment" in _refusal_paths(entry)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("pattern", "agachar"),
        ("laterality", "alternado"),
        ("unit", "metros"),
        ("level", "elite"),
        ("equipment", ["esteira"]),
        ("loaded_regions", ["cabeca"]),
    ],
)
def test_unknown_vocabulary_is_refused(
    catalog_data: list[dict[str, Any]], field: str, value: object
) -> None:
    paths = _refusal_paths(catalog_data[0] | {field: value})
    assert any(path == field or path.startswith(f"{field}[") for path in paths)


def test_unknown_field_is_refused(catalog_data: list[dict[str, Any]]) -> None:
    assert "wger_id" in _refusal_paths(catalog_data[0] | {"wger_id": 615})


def test_alternating_defaults_to_false(catalog_data: list[dict[str, Any]]) -> None:
    """Sem a marca no YAML, nenhuma entrada é alternada (T-131)."""
    for raw in catalog_data:
        entry = CatalogEntry.model_validate(raw)
        assert entry.alternating is False, entry.name


def test_alternating_requires_unilateral(catalog_data: list[dict[str, Any]]) -> None:
    """«alternating» em bilateral é recusado com a mensagem da regra (T-131)."""
    entry = catalog_data[0] | {"laterality": "bilateral", "alternating": True}
    with pytest.raises(ValidationError) as caught:
        CatalogEntry.model_validate(entry)
    assert "só exercício unilateral pode ser marcado como alternado" in str(caught.value)


def test_entry_is_immutable(catalog_data: list[dict[str, Any]]) -> None:
    entry = CatalogEntry.model_validate(catalog_data[0])
    with pytest.raises(ValidationError):
        entry.name = "Outro"  # type: ignore[misc]
