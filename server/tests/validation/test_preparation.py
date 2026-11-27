"""Preparo do dia que varia ao longo da volta (RF-17, spec § Regras de equilíbrio, revisão 45).

A costura é o validador do plano pela porta inteira (``validate_with_warnings``), com planos de
teste escritos à mão sobre o plano de exemplo e o catálogo mini
(``tests/fixtures/catalog_mini.yaml``, com a região da mobilidade em cada exercício de preparo).
O oráculo é a lista de exercícios de cada treino, anotada à mão:

- Treino A (força: agachamento livre e supino; unilateral: terra unilateral e Pallof) carrega
  joelho, quadril, coluna lombar, ombro e cotovelo, e pede preparo de tornozelo, quadril, posterior
  de coxa, ombro e escápula ou coluna torácica;
- Treino B (barra fixa, terra romeno com barra, prancha com remada) carrega ombro, cotovelo,
  quadril e coluna lombar, e pede quadril, posterior de coxa, ombro e escápula ou coluna torácica;
  não pede tornozelo;
- Treino C (remada, desenvolvimento, afundo reverso, Pallof) carrega ombro, coluna lombar, cotovelo
  e joelho, e pede ombro e escápula, coluna torácica, tornozelo ou quadril.

O equilíbrio é obrigatório em todo preparo (R5) e conta como o tornozelo da volta.
"""

import copy
import json
from pathlib import Path
from typing import Any

from coach.catalog.loader import load_catalog
from coach.domain.violations import Violation
from coach.domain.vocab import Equipment
from coach.prompts import example_plan_text
from coach.validation.pipeline import ValidationContext, validate_with_warnings

CATALOG_MINI = Path(__file__).resolve().parents[1] / "fixtures" / "catalog_mini.yaml"
SESSION_MINUTES = 70

QUANTITY = "regra.preparo_quantidade"
REGION = "regra.preparo_regiao"
REPEATED = "regra.preparo_repetido"
COVERAGE = "regra.preparo_cobertura"
PREPARATION_CODES = {QUANTITY, REGION, REPEATED, COVERAGE}

BALANCE_UNIPODAL = "25f682f0-6148-49da-83d5-6bd340e4c8de"
BALANCE_EYES_CLOSED = "f9880802-e5bd-4143-97f6-d0ee82ba9dd2"
ANKLE_MOBILITY = "60ae88f3-581a-40cc-aa41-da7cf52cab1a"
THORACIC_ROTATION = "823eb01b-5d5b-4d6b-b930-8027d4d5586e"
HIP_90_90 = "95829678-c0bc-4e40-a52a-c2f9a307b7c7"
SCAPULAR_SLIDE = "18222eda-70df-4019-a06c-3959dd9090ba"

# Como cada exercício de preparo entra no plano: o molde é a prescrição do exemplo.
PRESCRIPTION: dict[str, dict[str, Any]] = {
    BALANCE_UNIPODAL: {"pattern": "equilibrio", "laterality": "unilateral", "unit": "segundos"},
    BALANCE_EYES_CLOSED: {"pattern": "equilibrio", "laterality": "unilateral", "unit": "segundos"},
    ANKLE_MOBILITY: {"pattern": "mobilidade", "laterality": "unilateral", "unit": "repeticoes"},
    THORACIC_ROTATION: {"pattern": "mobilidade", "laterality": "unilateral", "unit": "repeticoes"},
    HIP_90_90: {"pattern": "mobilidade", "laterality": "unilateral", "unit": "repeticoes"},
    SCAPULAR_SLIDE: {"pattern": "mobilidade", "laterality": "bilateral", "unit": "repeticoes"},
}
# O preparo do exemplo, treino a treino: o mesmo equilíbrio nos três e uma mobilidade por treino.
EXAMPLE_PREPARATION = (
    (BALANCE_UNIPODAL, HIP_90_90),
    (BALANCE_UNIPODAL, SCAPULAR_SLIDE),
    (BALANCE_UNIPODAL, THORACIC_ROTATION),
)
# Um preparo que cumpre as quatro regras: o equilíbrio varia e cada região de mobilidade aparece.
VARIED_PREPARATION = (
    (BALANCE_UNIPODAL, HIP_90_90),
    (BALANCE_EYES_CLOSED, SCAPULAR_SLIDE),
    (BALANCE_UNIPODAL, THORACIC_ROTATION),
)


def _prescription(template: dict[str, Any], exercise_id: str) -> dict[str, Any]:
    exercise = copy.deepcopy(template)
    exercise["exercise_id"] = exercise_id
    exercise.update(PRESCRIPTION[exercise_id])
    exercise["alternatives"] = []
    if exercise["unit"] == "segundos":
        exercise.update(method="por_dificuldade", range_min=20, range_max=30, rest_seconds=15)
    else:
        exercise.update(method="por_amplitude", range_min=5, range_max=6, rest_seconds=0)
    if exercise["laterality"] == "bilateral":
        exercise["starting_side"] = "ambos"
    return exercise


def _plan(preparation: tuple[tuple[str, ...], ...]) -> dict[str, Any]:
    """O plano de exemplo com o preparo de cada treino trocado pelos exercícios dados."""
    data: dict[str, Any] = json.loads(example_plan_text())
    template = next(
        exercise
        for exercise in data["days"][0]["exercises"]
        if exercise["block"] == "preparo" and exercise["pattern"] == "mobilidade"
    )
    for day, wanted in zip(data["days"], preparation, strict=True):
        rest = [exercise for exercise in day["exercises"] if exercise["block"] != "preparo"]
        day["exercises"] = [_prescription(template, exercise_id) for exercise_id in wanted] + rest
    return data


def _violations(data: dict[str, Any]) -> list[Violation]:
    ctx = ValidationContext(
        catalog=load_catalog(CATALOG_MINI),
        session_minutes=SESSION_MINUTES,
        equipment=frozenset(Equipment),
    )
    outcome = validate_with_warnings(json.dumps(data, ensure_ascii=False), ctx)
    # O plano de teste tem de passar do schema e do catálogo, senão o teste não olha o preparo.
    assert not [v for v in outcome.violations if v.code.startswith(("schema.", "catalogo."))]
    return [v for v in outcome.violations if v.code in PREPARATION_CODES]


def _codes(preparation: tuple[tuple[str, ...], ...]) -> list[str]:
    return [violation.code for violation in _violations(_plan(preparation))]


# --- guardas: nascem verdes ------------------------------------------------------------------


def test_a_varied_preparation_that_follows_the_workouts_has_no_violation() -> None:
    assert _violations(_plan(VARIED_PREPARATION)) == []


def test_two_or_three_exercises_are_both_a_valid_preparation_size() -> None:
    three = (
        (BALANCE_UNIPODAL, HIP_90_90, ANKLE_MOBILITY),
        (BALANCE_EYES_CLOSED, SCAPULAR_SLIDE),
        (BALANCE_UNIPODAL, THORACIC_ROTATION),
    )
    assert QUANTITY not in _codes(three)


# --- 1. quantidade -----------------------------------------------------------------------------


def test_a_preparation_needs_two_or_three_exercises() -> None:
    one = (
        (BALANCE_UNIPODAL,),
        (BALANCE_EYES_CLOSED, SCAPULAR_SLIDE),
        (BALANCE_UNIPODAL, THORACIC_ROTATION),
    )
    violations = _violations(_plan(one))
    quantity = [v for v in violations if v.code == QUANTITY]
    assert [v.path for v in quantity] == ["days[0]"]
    assert "Treino A" in quantity[0].message
    assert "1 exercício" in quantity[0].message
    assert "2 a 3" in quantity[0].message

    four = (
        (BALANCE_UNIPODAL, HIP_90_90),
        (BALANCE_EYES_CLOSED, SCAPULAR_SLIDE, THORACIC_ROTATION, HIP_90_90),
        (BALANCE_UNIPODAL, THORACIC_ROTATION),
    )
    quantity = [v for v in _violations(_plan(four)) if v.code == QUANTITY]
    assert [v.path for v in quantity] == ["days[1]"]
    assert "Treino B" in quantity[0].message
    assert "4 exercícios" in quantity[0].message
    assert "tire" in quantity[0].message


# --- 2. região ---------------------------------------------------------------------------------


def test_a_preparation_exercise_must_work_a_region_the_workout_loads() -> None:
    # O Treino B não carrega tornozelo: a mobilidade de tornozelo ali não serve ao treino.
    ankle_in_b = (
        (BALANCE_UNIPODAL, HIP_90_90),
        (BALANCE_EYES_CLOSED, ANKLE_MOBILITY),
        (BALANCE_UNIPODAL, THORACIC_ROTATION),
    )
    region = [v for v in _violations(_plan(ankle_in_b)) if v.code == REGION]
    assert [v.path for v in region] == ["days[1].exercises[1]"]
    message = region[0].message
    assert "Treino B" in message
    assert "Mobilidade de tornozelo com joelho à parede" in message
    assert "ombro e escápula" in message  # o que trocar: uma região que o treino carrega
    assert "troque" in message


def test_the_balance_exercise_is_not_held_to_the_regions_of_the_workout() -> None:
    # O equilíbrio é obrigatório em todo preparo (R5), mesmo no treino que não carrega tornozelo.
    assert REGION not in _codes(VARIED_PREPARATION)


# --- 3. exercício repetido ---------------------------------------------------------------------


def test_the_same_preparation_exercise_in_more_than_two_workouts_of_a_turn_is_a_violation() -> None:
    # O exemplo repete o mesmo equilíbrio nos três treinos.
    repeated = [v for v in _violations(_plan(EXAMPLE_PREPARATION)) if v.code == REPEATED]
    assert [v.path for v in repeated] == ["days[2].exercises[0]"]
    message = repeated[0].message
    assert "Equilíbrio unipodal" in message
    assert "3 treinos" in message
    assert "Treino C" in message
    assert "troque" in message


def test_the_same_preparation_exercise_in_exactly_two_workouts_is_allowed() -> None:
    assert REPEATED not in _codes(VARIED_PREPARATION)


# --- 4. cobertura da volta ---------------------------------------------------------------------


def test_a_turn_must_cover_ankle_hip_thoracic_spine_and_shoulder() -> None:
    # Sem a coluna torácica em nenhum treino: o Treino C leva o quadril de novo.
    no_thoracic = (
        (BALANCE_UNIPODAL, HIP_90_90),
        (BALANCE_EYES_CLOSED, SCAPULAR_SLIDE),
        (BALANCE_UNIPODAL, HIP_90_90),
    )
    coverage = [v for v in _violations(_plan(no_thoracic)) if v.code == COVERAGE]
    assert len(coverage) == 1
    assert coverage[0].path == ""
    assert "coluna torácica" in coverage[0].message
    assert "troque" in coverage[0].message
    assert "Treino" in coverage[0].message


def test_a_turn_without_shoulder_and_scapula_names_that_region() -> None:
    no_shoulder = (
        (BALANCE_UNIPODAL, HIP_90_90),
        (BALANCE_EYES_CLOSED, THORACIC_ROTATION),
        (BALANCE_UNIPODAL, HIP_90_90),
    )
    coverage = [v for v in _violations(_plan(no_shoulder)) if v.code == COVERAGE]
    assert len(coverage) == 1
    assert "ombro e escápula" in coverage[0].message
    assert "coluna torácica" not in coverage[0].message
