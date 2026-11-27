"""O plano é uma sequência de treinos, sem dia da semana (spec § Estrutura do mesociclo, rev. 45).

Pela porta inteira do validador (``validate_with_warnings``): o plano de teste
``sequence_plan.json`` foi escrito à mão com três treinos — o A tem joelho pesado no bloco de
força, o B quadril pesado e o C só tronco. A ordem dos treinos é a da sequência: o próximo é o
seguinte ao último feito, e depois do último vem o primeiro.
"""

import copy
import json
from pathlib import Path
from typing import Any

from coach.catalog.loader import load_catalog
from coach.domain.plan import MesocyclePlan
from coach.domain.vocab import Equipment
from coach.validation.pipeline import ValidationContext, ValidationOutcome, validate_with_warnings

CATALOG_MINI = Path(__file__).resolve().parents[1] / "fixtures" / "catalog_mini.yaml"
SEQUENCE_PLAN = Path(__file__).resolve().parent / "sequence_plan.json"
SESSION_MINUTES = 70

KNEE_DAY, HIP_DAY, UPPER_DAY = 0, 1, 2
"""Os treinos do plano de teste, na ordem do arquivo."""
VALID_ORDER = (KNEE_DAY, UPPER_DAY, HIP_DAY, UPPER_DAY)
"""Quatro treinos que cumprem toda regra: perna pesada no A e no C, tronco no B e no D."""


def _data() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEQUENCE_PLAN.read_text(encoding="utf-8"))
    return data


def _in_order(*indexes: int) -> dict[str, Any]:
    """O plano de teste com os treinos do arquivo reordenados, renumerados de 1 em diante."""
    data = _data()
    days = [copy.deepcopy(data["days"][index]) for index in indexes]
    for position, day in enumerate(days, 1):
        day["position"] = position
    data["days"] = days
    return data


def _validate(data: dict[str, Any]) -> ValidationOutcome:
    ctx = ValidationContext(
        catalog=load_catalog(CATALOG_MINI),
        session_minutes=SESSION_MINUTES,
        equipment=frozenset(Equipment),
    )
    return validate_with_warnings(json.dumps(data, ensure_ascii=False), ctx)


def _codes(outcome: ValidationOutcome) -> list[str]:
    return [violation.code for violation in outcome.violations]


def test_a_plan_is_a_sequence_without_weekdays() -> None:
    outcome = _validate(_in_order(*VALID_ORDER))
    assert _codes(outcome) == []
    assert outcome.plan is not None
    assert [day.position for day in outcome.plan.days] == [1, 2, 3, 4]
    assert [day.label for day in outcome.plan.days] == [
        "Treino A",
        "Treino B",
        "Treino C",
        "Treino D",
    ]
    day_schema = MesocyclePlan.model_json_schema()["$defs"]["DayPlan"]
    assert "weekday" not in day_schema["properties"]
    assert "position" in day_schema["required"]


def test_a_plan_with_a_repeated_position_is_refused() -> None:
    data = _in_order(*VALID_ORDER)
    data["days"][2]["position"] = 2
    outcome = _validate(data)
    assert outcome.plan is None
    assert _codes(outcome) == ["schema.regra_do_contrato"]
    assert "repetida" in outcome.violations[0].message


def test_a_plan_with_a_gap_in_the_positions_is_refused() -> None:
    data = _in_order(*VALID_ORDER)
    data["days"][3]["position"] = 5
    outcome = _validate(data)
    assert outcome.plan is None
    assert _codes(outcome) == ["schema.regra_do_contrato"]
    assert "seguidas" in outcome.violations[0].message


def test_the_same_heavy_pattern_in_consecutive_workouts_is_a_violation() -> None:
    # A (joelho pesado) e B (quadril pesado) são seguidos: perna pesada em treinos seguidos
    outcome = _validate(_in_order(KNEE_DAY, HIP_DAY, UPPER_DAY))
    assert _codes(outcome) == ["regra.forca_dias_seguidos"]
    assert [v.path for v in outcome.violations] == ["days[1]"]
    assert outcome.violations[0].message == (
        "perna pesada (dominante de joelho ou de quadril) no bloco de força em Treino A e "
        "Treino B, treinos seguidos"
    )


def test_the_last_and_the_first_workout_are_consecutive() -> None:
    # A (quadril pesado), B (tronco), C (joelho pesado): A–B e B–C passam, mas depois do
    # último vem o primeiro, numa volta nova, e C–A é perna pesada em treinos seguidos
    outcome = _validate(_in_order(HIP_DAY, UPPER_DAY, KNEE_DAY))
    assert _codes(outcome) == ["regra.forca_dias_seguidos"]
    assert [v.path for v in outcome.violations] == ["days[0]"]
    assert outcome.violations[0].message == (
        "perna pesada (dominante de joelho ou de quadril) no bloco de força em Treino C e "
        "Treino A, treinos seguidos"
    )


def test_heavy_legs_two_workouts_apart_pass() -> None:
    assert _codes(_validate(_in_order(*VALID_ORDER))) == []
