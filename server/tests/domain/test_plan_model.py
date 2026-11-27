"""MesocyclePlan → DayPlan → ExercisePrescription (SPEC-001 § Contrato)."""

import json
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from coach.domain.plan import MesocyclePlan, example_plan, recalibration_sets
from coach.domain.violations import json_path

Mutation = Callable[[dict[str, Any]], None]


def _exercise(data: dict[str, Any], day: int, index: int) -> dict[str, Any]:
    exercise: dict[str, Any] = data["days"][day]["exercises"][index]
    return exercise


def _error_paths(data: dict[str, Any]) -> list[str]:
    with pytest.raises(ValidationError) as caught:
        MesocyclePlan.model_validate(data)
    return [json_path(error["loc"]) for error in caught.value.errors()]


def test_example_plan_loads() -> None:
    plan = example_plan()
    assert plan.progression_weeks == 5
    assert [day.position for day in plan.days] == [1, 2, 3]
    assert [day.label for day in plan.days] == ["Treino A", "Treino B", "Treino C"]
    assert plan.rationale


def test_example_file_round_trips_without_coercion(example_data: dict[str, Any]) -> None:
    plan = MesocyclePlan.model_validate_json(json.dumps(example_data))
    assert plan.model_dump(mode="json") == example_data


def test_recalibration_is_derived_not_given(example_data: dict[str, Any]) -> None:
    plan = MesocyclePlan.model_validate(example_data)
    assert "recalibration" not in json.dumps(example_data)
    assert plan.recalibration_week == 6
    assert plan.total_weeks == 6


@pytest.mark.parametrize(("sets", "expected"), [(1, 1), (2, 1), (3, 2), (4, 2), (5, 3), (6, 3)])
def test_recalibration_sets_is_half_rounded_up_minimum_one(sets: int, expected: int) -> None:
    assert recalibration_sets(sets) == expected


def test_prescription_exposes_its_recalibration_sets() -> None:
    first_strength = example_plan().days[0].exercises[2]
    assert first_strength.sets == 3
    assert first_strength.recalibration_sets == 2


def _drop(day: int, index: int, field: str) -> Mutation:
    return lambda d: _exercise(d, day, index).pop(field)


def _set(day: int, index: int, field: str, value: object) -> Mutation:
    return lambda d: _exercise(d, day, index).__setitem__(field, value)


def _invert_range(d: dict[str, Any]) -> None:
    exercise = _exercise(d, 0, 2)
    exercise["range_min"], exercise["range_max"] = 6, 4


def _duplicate_position(d: dict[str, Any]) -> None:
    d["days"][1]["position"] = 1


def _lonely_superset(d: dict[str, Any]) -> None:
    _exercise(d, 2, 3)["superset_group"] = ""


def _split_superset(d: dict[str, Any]) -> None:
    _exercise(d, 2, 2)["superset_group"] = "B"
    _exercise(d, 2, 5)["superset_group"] = "B"


REFUSALS: list[tuple[str, Mutation, str]] = [
    ("campo faltando", _drop(0, 2, "sets"), "days[0].exercises[2].sets"),
    (
        "padrão desconhecido",
        _set(1, 3, "pattern", "empurrar_diagonal"),
        "days[1].exercises[3].pattern",
    ),
    ("bloco desconhecido", _set(2, 2, "block", "aquecimento"), "days[2].exercises[2].block"),
    ("método desconhecido", _set(0, 4, "method", "piramide"), "days[0].exercises[4].method"),
    (
        "dia desconhecido",
        lambda d: d["days"][2].__setitem__("weekday", "sexta-feira"),
        "days[2].weekday",
    ),
    ("faixa invertida", _invert_range, "days[0].exercises[2].range_max"),
    ("semanas abaixo de 4", lambda d: d.__setitem__("progression_weeks", 3), "progression_weeks"),
    ("semanas acima de 6", lambda d: d.__setitem__("progression_weeks", 7), "progression_weeks"),
    ("RIR negativo", _set(0, 2, "target_rir", -1), "days[0].exercises[2].target_rir"),
    ("séries zero", _set(0, 2, "sets", 0), "days[0].exercises[2].sets"),
    ("descanso negativo", _set(0, 2, "rest_seconds", -30), "days[0].exercises[2].rest_seconds"),
    ("repetições acima de 30", _set(0, 1, "range_max", 40), "days[0].exercises[1].range_max"),
    ("UUID inválida", _set(0, 2, "exercise_id", "agachamento"), "days[0].exercises[2].exercise_id"),
    ("carga em kg", _set(0, 2, "load_kg", 60), "days[0].exercises[2].load_kg"),
    (
        "recalibração vinda do LLM",
        lambda d: d.__setitem__("recalibration_weeks", 1),
        "recalibration_weeks",
    ),
    (
        "unilateral sem lado",
        _set(0, 4, "starting_side", "ambos"),
        "days[0].exercises[4].starting_side",
    ),
    (
        "bilateral com lado",
        _set(0, 2, "starting_side", "esquerdo"),
        "days[0].exercises[2].starting_side",
    ),
    (
        "grupo de superset inválido",
        _set(2, 2, "superset_group", "Z1"),
        "days[2].exercises[2].superset_group",
    ),
    ("superset de um exercício só", _lonely_superset, "days[2].exercises"),
    ("superset não contíguo", _split_superset, "days[2].exercises"),
    ("posição repetida", _duplicate_position, "days"),
    ("posição fora da sequência", lambda d: d["days"][2].__setitem__("position", 5), "days"),
    ("posição zero", lambda d: d["days"][0].__setitem__("position", 0), "days[0].position"),
    ("dia sem exercício", lambda d: d["days"][0].__setitem__("exercises", []), "days[0].exercises"),
    ("plano sem dia", lambda d: d.__setitem__("days", []), "days"),
    ("justificativa vazia", lambda d: d.__setitem__("rationale", ""), "rationale"),
]


@pytest.mark.parametrize(
    ("mutate", "path"), [(m, p) for _, m, p in REFUSALS], ids=[name for name, _, _ in REFUSALS]
)
def test_invalid_plan_is_refused_with_error_path(
    example_data: dict[str, Any], mutate: Mutation, path: str
) -> None:
    mutate(example_data)
    assert path in _error_paths(example_data)


def test_plan_is_immutable() -> None:
    plan = example_plan()
    with pytest.raises(ValidationError):
        plan.progression_weeks = 6  # type: ignore[misc]
