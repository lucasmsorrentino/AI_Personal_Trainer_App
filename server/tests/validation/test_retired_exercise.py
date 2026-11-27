"""Exercício retirado do catálogo do planejador no plano novo e no conserto (T-187).

O plano em vigor pode ter exercício retirado, mas o plano novo não: o validador o reprova, como
principal ou como alternativa, e o conserto nunca o escolhe nem o mantém como alternativa.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import MesocyclePlan
from coach.domain.vocab import Equipment
from coach.validation import repair
from coach.validation.catalog_check import check

REPO = Path(__file__).resolve().parents[2]
EXAMPLE_PLAN = REPO / "coach" / "domain" / "examples" / "valid_3x_full_body.json"
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"

ALL_EQUIPMENT = frozenset(Equipment)

AGACHAMENTO = UUID("ba481fe3-f2f7-4165-979f-c7d6bddd3c61")  # barra, anilhas e rack; joelho
RETIRED_SQUAT = "99999999-9999-4999-8999-999999999999"  # gêmeo retirado do agachamento
MONDAY_SQUAT = "days[0].exercises[2]"

BARBELL_MAIN = "11111111-1111-4111-8111-111111111111"
RETIRED_ALT = "22222222-2222-4222-8222-222222222222"
FREE_ALT = "33333333-3333-4333-8333-333333333333"

RETIRED_CODE = "catalogo.exercicio_fora_do_catalogo_do_planejador"
RETIRED_ALTERNATIVE_CODE = "catalogo.alternativa_fora_do_catalogo_do_planejador"


def _catalog_with_a_retired_squat() -> Catalog:
    mini = load_catalog(CATALOG_MINI)
    retired = mini.get(AGACHAMENTO).model_copy(
        update={"uuid": UUID(RETIRED_SQUAT), "name": "Agachamento retirado", "planner": False}
    )
    return Catalog([*mini, retired])


def _plan_changing(mutate: Callable[[dict[str, Any]], None]) -> MesocyclePlan:
    data: dict[str, Any] = json.loads(EXAMPLE_PLAN.read_text(encoding="utf-8"))
    mutate(data)
    return MesocyclePlan.model_validate(data)


def test_a_new_plan_with_a_retired_exercise_is_a_violation() -> None:
    def use_the_retired_squat(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["exercise_id"] = RETIRED_SQUAT

    result = check(
        _plan_changing(use_the_retired_squat), _catalog_with_a_retired_squat(), ALL_EQUIPMENT
    )

    assert [(v.code, v.path) for v in result] == [(RETIRED_CODE, f"{MONDAY_SQUAT}.exercise_id")]
    assert "Agachamento retirado" in result[0].message
    assert "saiu do catálogo do planejador" in result[0].message


def test_a_new_plan_with_a_retired_alternative_is_a_violation() -> None:
    def use_the_retired_squat_as_alternative(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["alternatives"] = [RETIRED_SQUAT]

    result = check(
        _plan_changing(use_the_retired_squat_as_alternative),
        _catalog_with_a_retired_squat(),
        ALL_EQUIPMENT,
    )

    retired = [v for v in result if v.code == RETIRED_ALTERNATIVE_CODE]
    assert [v.path for v in retired] == [f"{MONDAY_SQUAT}.alternatives[0]"]
    assert "saiu do catálogo do planejador" in retired[0].message
    assert "Agachamento retirado" in retired[0].message


def _entry(
    uuid: str, name: str, equipment: tuple[str, ...], *, planner: bool = True
) -> CatalogEntry:
    return CatalogEntry.model_validate(
        {
            "uuid": uuid,
            "name": name,
            "pattern": "dominante_de_joelho",
            "laterality": "bilateral",
            "unit": "repeticoes",
            "equipment": list(equipment),
            "level": "intermediario",
            "loaded_regions": ["joelho"],
            "allowed_methods": ["carga_por_esforco", "dupla_progressao"],
            "suggested_method": "carga_por_esforco",
            "can_be_main_lift": True,
            "planner": planner,
        }
    )


def _plan_of_the_barbell_main(alternatives: list[str]) -> MesocyclePlan:
    return MesocyclePlan.model_validate(
        {
            "progression_weeks": 5,
            "days": [
                {
                    "position": 1,
                    "exercises": [
                        {
                            "exercise_id": BARBELL_MAIN,
                            "block": "forca",
                            "pattern": "dominante_de_joelho",
                            "laterality": "bilateral",
                            "starting_side": "ambos",
                            "method": "carga_por_esforco",
                            "unit": "repeticoes",
                            "sets": 3,
                            "range_min": 3,
                            "range_max": 6,
                            "target_rir": 2,
                            "rest_seconds": 120,
                            "superset_group": "",
                            "notes": "",
                            "version": "curta",
                            "alternatives": alternatives,
                        }
                    ],
                }
            ],
            "rationale": "Um exercício para o conserto.",
        }
    )


def test_a_retired_exercise_is_never_a_repair_candidate() -> None:
    # «Alfa» vem antes de «Zeta» na ordem de preferência; só a retirada fica de fora.
    catalog = Catalog(
        [
            _entry(BARBELL_MAIN, "Agachamento livre com barra", ("barra", "anilhas")),
            _entry(RETIRED_ALT, "Alfa retirada do planejador", ("halteres",), planner=False),
            _entry(FREE_ALT, "Zeta sem carga", ()),
        ]
    )

    result = repair.repair_plan(_plan_of_the_barbell_main([]), catalog, ALL_EQUIPMENT)

    assert result.plan.days[0].exercises[0].alternatives == (UUID(FREE_ALT),)


def test_the_repair_takes_a_retired_alternative_out_of_a_new_plan() -> None:
    catalog = Catalog(
        [
            _entry(BARBELL_MAIN, "Agachamento livre com barra", ("barra", "anilhas")),
            _entry(RETIRED_ALT, "Alfa retirada do planejador", ("halteres",), planner=False),
        ]
    )

    result = repair.repair_plan(_plan_of_the_barbell_main([RETIRED_ALT]), catalog, ALL_EQUIPMENT)

    assert UUID(RETIRED_ALT) not in result.plan.days[0].exercises[0].alternatives
    assert [c.code for c in result.changes] == ["aviso.alternativa_retirada"]
