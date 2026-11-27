"""Validador em 3 camadas (T-023): schema → catálogo → regras do motor.

A camada 1 que falha corta as outras; as violações das camadas 2 e 3 saem juntas, na ordem
das camadas.
"""

import json
from typing import Any

import pytest

from coach.catalog import Catalog
from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.rules import BalanceThresholds, PlanLimits
from coach.domain.vocab import Equipment
from coach.prompts import example_plan_text
from coach.validation import balance, catalog_check, schema_check
from coach.validation.pipeline import ValidationContext, validate


def _context(catalogo: Catalog, **overrides: Any) -> ValidationContext:
    values: dict[str, Any] = {
        "catalog": catalogo,
        "equipment": frozenset(Equipment),
        "restricted_regions": (),
        "excluded": (),
        "thresholds": BalanceThresholds(),
        "limits": PlanLimits(),
        "session_minutes": 70,
    }
    values.update(overrides)
    return ValidationContext(**values)


def _example_text_with(mutate: Any) -> str:
    data = example_plan().model_dump(mode="json")
    mutate(data)
    return json.dumps(data, ensure_ascii=False)


def _spy_layers(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Troca as 3 camadas por espiãs que anotam a ordem e delegam à original."""
    order: list[str] = []
    for name, module, attribute in (
        ("schema", schema_check, "parse_plan"),
        ("catalogo", catalog_check, "check"),
        ("regras", balance, "check"),
    ):
        original = getattr(module, attribute)

        def spy(*args: Any, _name: str = name, _original: Any = original, **kwargs: Any) -> Any:
            order.append(_name)
            return _original(*args, **kwargs)

        monkeypatch.setattr(module, attribute, spy)
    return order


def test_valid_text_becomes_the_plan(catalogo: Catalog) -> None:
    result = validate(example_plan_text(), _context(catalogo))
    assert isinstance(result, MesocyclePlan)
    assert result == example_plan()


def test_layers_run_in_order_schema_catalog_rules(
    catalogo: Catalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = _spy_layers(monkeypatch)
    validate(example_plan_text(), _context(catalogo))
    assert order == ["schema", "catalogo", "regras"]


def test_layer_1_failure_short_circuits_layers_2_and_3(
    catalogo: Catalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = _spy_layers(monkeypatch)
    result = validate("isto não é JSON", _context(catalogo))
    assert order == ["schema"]
    assert isinstance(result, list)
    assert [violation.code for violation in result] == ["schema.json_invalido"]


def test_layer_1_schema_violation_returns_only_schema_codes(catalogo: Catalog) -> None:
    def mutate(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][4]["sets"] = "4"  # número como texto: o modo estrito recusa

    result = validate(_example_text_with(mutate), _context(catalogo))
    assert isinstance(result, list)
    assert result
    assert all(violation.code.startswith("schema.") for violation in result)


def test_layer_2_and_3_violations_come_together_in_layer_order(catalogo: Catalog) -> None:
    def mutate(data: dict[str, Any]) -> None:
        # por_tempo não é permitido no agachamento, que aceita dois métodos: o
        # conserto (T-082) não escolhe e a camada 2 continua reprovando
        data["days"][0]["exercises"][2]["method"] = "por_tempo"
        data["days"][0]["exercises"][3]["sets"] = 6  # força acima do teto de 5 séries do motor

    result = validate(_example_text_with(mutate), _context(catalogo))
    assert isinstance(result, list)
    codes = [violation.code for violation in result]
    assert "catalogo.metodo_nao_permitido" in codes
    assert "regra.forca_series" in codes
    last_catalog = max(i for i, code in enumerate(codes) if code.startswith("catalogo."))
    first_rule = min(i for i, code in enumerate(codes) if code.startswith("regra."))
    assert last_catalog < first_rule


def test_profile_context_reaches_layers_2_and_3(catalogo: Catalog) -> None:
    context = _context(
        catalogo,
        equipment=frozenset(Equipment) - {Equipment.KETTLEBELL},
        session_minutes=55,
    )
    result = validate(example_plan_text(), context)
    assert isinstance(result, list)
    codes = {violation.code for violation in result}
    assert {"catalogo.equipamento_indisponivel", "regra.duracao"} <= codes
