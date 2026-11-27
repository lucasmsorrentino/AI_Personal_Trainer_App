"""O ``planner_v6`` (T-083): o ``v5`` sem ``$erros_anteriores``, com a seção de correção,
a tabela de custo da duração e a conferência final.

A tabela de custo é conferida contra o estimador do validador (``duration.exercise_seconds``,
com ``PlanLimits()`` padrão): o número no texto não pode divergir da conta.
"""

from __future__ import annotations

from string import Template

import pytest

from coach import prompts
from coach.domain.plan import ExercisePrescription, example_plan
from coach.domain.rules import PlanLimits
from coach.domain.vocab import Laterality, Unit
from coach.validation.duration import exercise_seconds


def _v6() -> str:
    return prompts.load("planner", "v6")


def _placeholders(template: str) -> set[str]:
    return set(Template(template).get_identifiers())


def test_v6_has_no_previous_errors_placeholder() -> None:
    assert "erros_anteriores" not in _placeholders(_v6())
    assert "$erros_anteriores" not in _v6()


def test_v6_keeps_the_other_v5_placeholders() -> None:
    v5 = _placeholders(prompts.load("planner", "v5"))
    assert _placeholders(_v6()) == v5 - {"erros_anteriores"}


def test_v6_has_the_correction_section() -> None:
    text = _v6()
    assert "## Quando o plano volta com erros" in text
    assert "## Erros da tentativa anterior" not in text


def test_v6_has_the_final_check_section() -> None:
    text = _v6()
    check = text.index("## Conferência antes de responder")
    assert check < text.index("## Formato de saída")


# Esperado à mão: séries × (trabalho + descanso) + 60 s; trabalho = topo × 4 s (repetições),
# o topo em segundos (segundos) e ×2 no unilateral. Ex.: 4 × (6 × 4 + 150) + 60 = 756 s =
# 12,6 min. Os limites são os da época do v6 (T-083): sem o termo por série da medida de
# 24/11/2026 (T-173), que o v6 congelado não conhece.
V6_LIMITS = PlanLimits().overridden({"set_overhead_seconds": 0})
COST_TABLE = [
    pytest.param(Laterality.BILATERAL, Unit.REPETITIONS, 4, 4, 6, 150, "12,6", id="basico-4x4a6"),
    pytest.param(Laterality.BILATERAL, Unit.REPETITIONS, 3, 3, 5, 120, "8,0", id="basico-3x3a5"),
    pytest.param(Laterality.UNILATERAL, Unit.REPETITIONS, 3, 8, 10, 60, "8,0", id="unilateral"),
    pytest.param(Laterality.BILATERAL, Unit.REPETITIONS, 3, 10, 12, 60, "6,4", id="acessorio"),
    pytest.param(Laterality.BILATERAL, Unit.SECONDS, 3, 20, 30, 30, "4,0", id="isometria"),
    pytest.param(Laterality.BILATERAL, Unit.REPETITIONS, 2, 12, 15, 30, "4,0", id="prevencao"),
]


@pytest.mark.parametrize(
    ("laterality", "unit", "sets", "range_min", "range_max", "rest", "literal"), COST_TABLE
)
def test_v6_cost_table_matches_the_estimator(
    laterality: Laterality,
    unit: Unit,
    sets: int,
    range_min: int,
    range_max: int,
    rest: int,
    literal: str,
) -> None:
    base = example_plan().days[0].exercises[0]
    exercise: ExercisePrescription = base.model_copy(
        update={
            "laterality": laterality,
            "unit": unit,
            "sets": sets,
            "range_min": range_min,
            "range_max": range_max,
            "rest_seconds": rest,
        }
    )
    minutes = exercise_seconds(exercise, V6_LIMITS) / 60
    formatted = f"{minutes:.1f}".replace(".", ",")
    assert formatted == literal  # o esperado à mão bate com o estimador
    assert f"{formatted} min" in _v6()
