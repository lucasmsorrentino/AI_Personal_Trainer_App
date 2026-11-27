"""Camada 1 do validador: o texto do LLM vira plano ou violações de schema (T-018).

Cobre o aceite do T-018: JSON puro ou dentro de bloco ```` ```json ```` é aceito; texto sem
JSON, JSON quebrado e erro de schema viram ``Violation`` com o caminho (nomes em inglês do
T-014) e mensagem em PT-BR; a validação é estrita nos tipos — número como texto e número
com casa decimal em campo inteiro são violação de schema.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from coach.domain.plan import MesocyclePlan
from coach.domain.violations import Violation
from coach.validation.schema_check import parse_plan

REPO = Path(__file__).resolve().parents[2]
EXAMPLE_PLAN = REPO / "coach" / "domain" / "examples" / "valid_3x_full_body.json"


@pytest.fixture
def example_json() -> str:
    """O plano de exemplo como texto, do jeito que o LLM deveria mandar."""
    return EXAMPLE_PLAN.read_text(encoding="utf-8")


def _mutated(example_json: str, mutate: Callable[[dict[str, Any]], None]) -> str:
    """O exemplo com uma mutação, de volta a texto JSON."""
    data: dict[str, Any] = json.loads(example_json)
    mutate(data)
    return json.dumps(data, ensure_ascii=False)


def test_plain_json_returns_the_plan(example_json: str) -> None:
    result = parse_plan(example_json)
    assert isinstance(result, MesocyclePlan)
    assert result.progression_weeks == 5


def test_json_inside_a_code_fence_returns_the_plan(example_json: str) -> None:
    fenced = f"Aqui está o plano:\n```json\n{example_json}```\nBom treino!"
    result = parse_plan(fenced)
    assert isinstance(result, MesocyclePlan)
    assert result.progression_weeks == 5


def test_text_without_json_becomes_one_violation_for_the_whole_plan() -> None:
    result = parse_plan("Hoje é alongamento leve; nada de plano estruturado.")
    assert isinstance(result, list)
    assert len(result) == 1
    violation = result[0]
    assert violation.code == "schema.json_invalido"
    assert violation.path == ""
    assert "não deu para ler" in violation.message


def test_json_with_a_stray_comma_becomes_one_violation(example_json: str) -> None:
    broken = example_json.replace('"progression_weeks": 5,', '"progression_weeks": 5,,', 1)
    result = parse_plan(broken)
    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0].code == "schema.json_invalido"
    assert result[0].path == ""


def test_missing_field_reports_the_full_path(example_json: str) -> None:
    def drop_sets(data: dict[str, Any]) -> None:
        del data["days"][1]["exercises"][3]["sets"]

    result = parse_plan(_mutated(example_json, drop_sets))
    assert isinstance(result, list)
    with_path = [v for v in result if v.path == "days[1].exercises[3].sets"]
    assert len(with_path) == 1
    assert with_path[0].code == "schema.campo_faltante"
    assert "obrigatório" in with_path[0].message


def test_integer_field_as_text_is_a_type_violation(example_json: str) -> None:
    def rir_as_text(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][0]["target_rir"] = "2"

    result = parse_plan(_mutated(example_json, rir_as_text))
    assert isinstance(result, list)
    with_path = [v for v in result if v.path == "days[0].exercises[0].target_rir"]
    assert len(with_path) == 1
    assert with_path[0].code == "schema.tipo_invalido"
    assert "inteiro" in with_path[0].message


def test_integer_field_as_decimal_number_is_a_type_violation(example_json: str) -> None:
    def weeks_as_float(data: dict[str, Any]) -> None:
        data["progression_weeks"] = 5.0

    result = parse_plan(_mutated(example_json, weeks_as_float))
    assert isinstance(result, list)
    with_path = [v for v in result if v.path == "progression_weeks"]
    assert len(with_path) == 1
    assert with_path[0].code == "schema.tipo_invalido"
    assert isinstance(with_path[0], Violation)
