"""Violation: o tipo único de erro do validador (SPEC-001 § Violation)."""

import pytest
from pydantic import ValidationError

from coach.domain.violations import Violation, json_path


def test_violation_holds_code_path_and_message() -> None:
    v = Violation(
        code="catalogo.exercicio_inexistente",
        path="days[1].exercises[3].exercise_id",
        message="O exercício não está no catálogo.",
    )
    assert v.code == "catalogo.exercicio_inexistente"
    assert v.path == "days[1].exercises[3].exercise_id"
    assert str(v) == (
        "days[1].exercises[3].exercise_id: O exercício não está no catálogo. "
        "[catalogo.exercicio_inexistente]"
    )


def test_root_violation_names_the_plan() -> None:
    v = Violation(code="schema.json_invalido", path="", message="A resposta não é JSON.")
    assert str(v) == "plano: A resposta não é JSON. [schema.json_invalido]"


@pytest.mark.parametrize(
    "code",
    ["semponto", "Schema.campo", "schema.", ".campo", "schema.campo-faltando", "schema campo"],
)
def test_unstable_codes_are_refused(code: str) -> None:
    with pytest.raises(ValidationError):
        Violation(code=code, path="", message="x")


def test_empty_message_is_refused() -> None:
    with pytest.raises(ValidationError):
        Violation(code="regra.puxar_empurrar", path="", message="")


def test_violation_is_immutable() -> None:
    v = Violation(code="regra.puxar_empurrar", path="", message="x")
    with pytest.raises(ValidationError):
        v.code = "regra.outra"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("loc", "expected"),
    [
        ((), ""),
        (("progression_weeks",), "progression_weeks"),
        (("days", 1, "exercises", 3, "sets"), "days[1].exercises[3].sets"),
        (("days", 0, "exercises"), "days[0].exercises"),
        ((2, "uuid"), "[2].uuid"),
    ],
)
def test_json_path_from_pydantic_location(loc: tuple[str | int, ...], expected: str) -> None:
    assert json_path(loc) == expected
