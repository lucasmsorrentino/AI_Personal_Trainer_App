"""Versão de cada exercício e alternativas para máquina ocupada (RF-17, RF-18; SPEC-001 § Contrato).

Os campos têm padrão (``completa`` e a lista vazia) para que planos antigos continuem válidos; quem
exige as versões e as alternativas é o validador (T-052).
"""

from typing import Any

import pytest
from pydantic import ValidationError

from coach.domain import plan as plan_module
from coach.domain import vocab
from coach.domain.plan import DayPlan, MesocyclePlan
from coach.domain.violations import json_path

SQUAT = "days[0].exercises[2]"
OTHER_A = "b7c6a444-90ea-4f5b-9fea-748311606eaa"
OTHER_B = "65d12ecf-54b8-466d-a412-e55c396cad69"
OTHER_C = "0ecfec6f-5d0f-4e8a-8d37-f6203a8923b8"


def _squat(data: dict[str, Any]) -> dict[str, Any]:
    exercise: dict[str, Any] = data["days"][0]["exercises"][2]
    return exercise


def _error_paths(data: dict[str, Any]) -> list[str]:
    with pytest.raises(ValidationError) as caught:
        MesocyclePlan.model_validate(data)
    return [json_path(error["loc"]) for error in caught.value.errors()]


def _strip_new_fields(data: dict[str, Any]) -> None:
    for day in data["days"]:
        for exercise in day["exercises"]:
            exercise.pop("version", None)
            exercise.pop("alternatives", None)


def test_old_plan_without_the_new_fields_defaults_to_full_and_no_alternatives(
    example_data: dict[str, Any],
) -> None:
    _strip_new_fields(example_data)
    plan = MesocyclePlan.model_validate(example_data)
    for day in plan.days:
        for exercise in day.exercises:
            assert exercise.version == vocab.WorkoutVersion.FULL
            assert exercise.alternatives == ()


@pytest.mark.parametrize("version", ["curta", "media", "completa"])
def test_every_version_is_accepted(example_data: dict[str, Any], version: str) -> None:
    _squat(example_data)["version"] = version
    plan = MesocyclePlan.model_validate(example_data)
    assert plan.days[0].exercises[2].version == vocab.WorkoutVersion(version)


def test_unknown_version_is_refused(example_data: dict[str, Any]) -> None:
    _squat(example_data)["version"] = "rapida"
    assert f"{SQUAT}.version" in _error_paths(example_data)


@pytest.mark.parametrize("alternatives", [[], [OTHER_A], [OTHER_A, OTHER_B]])
def test_zero_to_two_distinct_alternatives_are_accepted(
    example_data: dict[str, Any], alternatives: list[str]
) -> None:
    _squat(example_data)["alternatives"] = alternatives
    plan = MesocyclePlan.model_validate(example_data)
    assert [str(uuid) for uuid in plan.days[0].exercises[2].alternatives] == alternatives


@pytest.mark.parametrize(
    "alternatives",
    [
        pytest.param([OTHER_A, OTHER_B, OTHER_C], id="três alternativas"),
        pytest.param([OTHER_A, OTHER_A], id="alternativa repetida"),
        pytest.param(["ba481fe3-f2f7-4165-979f-c7d6bddd3c61"], id="o próprio exercício"),
        pytest.param([OTHER_A, "ba481fe3-f2f7-4165-979f-c7d6bddd3c61"], id="o próprio na 2ª"),
        pytest.param(["agachamento"], id="UUID inválida"),
    ],
)
def test_invalid_alternatives_are_refused_with_error_path(
    example_data: dict[str, Any], alternatives: list[str]
) -> None:
    _squat(example_data)["alternatives"] = alternatives
    assert any(path.startswith(f"{SQUAT}.alternatives") for path in _error_paths(example_data))


def _day_with_versions(data: dict[str, Any], versions: list[str]) -> DayPlan:
    day = data["days"][0]
    assert len(versions) == len(day["exercises"])
    for exercise, version in zip(day["exercises"], versions, strict=True):
        exercise["version"] = version
    return DayPlan.model_validate(day)


# Treino A do exemplo: 2 preparo, 2 força, 2 unilateral, 1 prevenção.
MIXED = ["curta", "media", "curta", "curta", "media", "completa", "completa"]


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("curta", [0, 2, 3]),
        ("media", [0, 1, 2, 3, 4]),
        ("completa", list(range(7))),
    ],
)
def test_version_keeps_the_day_order_and_includes_the_shorter_versions(
    example_data: dict[str, Any], version: str, expected: list[int]
) -> None:
    day = _day_with_versions(example_data, MIXED)
    chosen = plan_module.exercises_for_version(day, vocab.WorkoutVersion(version))
    assert chosen == tuple(day.exercises[i] for i in expected)


def test_full_version_is_the_whole_day(example_data: dict[str, Any]) -> None:
    _strip_new_fields(example_data)
    day = DayPlan.model_validate(example_data["days"][1])
    assert plan_module.exercises_for_version(day, vocab.WorkoutVersion.FULL) == day.exercises
    assert plan_module.exercises_for_version(day, vocab.WorkoutVersion.SHORT) == ()


def test_short_version_is_a_beginning_of_the_full_one_when_versions_follow_priority(
    example_data: dict[str, Any],
) -> None:
    versions = ["curta"] * 4 + ["media"] + ["completa"] * 2
    day = _day_with_versions(example_data, versions)
    full = plan_module.exercises_for_version(day, vocab.WorkoutVersion.FULL)
    for version in (vocab.WorkoutVersion.SHORT, vocab.WorkoutVersion.MEDIUM):
        chosen = plan_module.exercises_for_version(day, version)
        assert chosen == full[: len(chosen)]
    assert len(plan_module.exercises_for_version(day, vocab.WorkoutVersion.SHORT)) == 4
    assert len(plan_module.exercises_for_version(day, vocab.WorkoutVersion.MEDIUM)) == 5
