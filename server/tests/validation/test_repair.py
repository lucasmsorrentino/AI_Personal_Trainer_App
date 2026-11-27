"""O conserto do plano antes das camadas 2 e 3 (T-082; SPEC-003-conserto).

O LLM escolhe os exercícios; o código conserta o que sabe conferir sozinho:
alternativa inválida sai, alternativa obrigatória que falta é preenchida do
catálogo disponível (ordem determinística) e método fora dos permitidos é
trocado quando o catálogo aceita um só. Cada mudança vira um aviso ``aviso.*``
que não reprova, o plano de entrada não muda e o conserto é idempotente.
"""

import json
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import MesocyclePlan
from coach.domain.vocab import BodyRegion, Equipment, ProgressionMethod
from coach.validation.catalog_check import check

try:
    from coach.validation import repair
except ImportError:  # o módulo chega no commit feat: vermelho por asserção
    repair = None  # type: ignore[assignment]

REPO = Path(__file__).resolve().parents[2]
EXAMPLE_PLAN = REPO / "coach" / "domain" / "examples" / "valid_3x_full_body.json"
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"

ALL_EQUIPMENT = frozenset(Equipment)

UNKNOWN = UUID("00000000-0000-4000-8000-000000000000")

# Índices do exemplo (coach/domain/examples/valid_3x_full_body.json):
MONDAY_BALANCE = "days[0].exercises[0]"  # equilíbrio unipodal, só o corpo
MONDAY_SQUAT = "days[0].exercises[2]"  # agachamento livre: barra, anilhas e rack
MONDAY_PALLOF = "days[0].exercises[5]"  # Pallof press com elástico
MONDAY_PLANK = "days[0].exercises[6]"  # prancha frontal, em segundos
TUESDAY_GLUTEUS = "days[1].exercises[5]"  # abdução de quadril; só dupla_progressao

FLOOR_PRESS = "e4966cb8-9089-4595-9c78-99a27821e6ff"  # supino no chão com halteres
DEAD_BUG = "d4db2355-4c99-4d80-a179-6aeced7c7fed"  # «Dead bug», em repetições
GOBLET_SQUAT = "b7c6a444-90ea-4f5b-9fea-748311606eaa"  # taça: mesma unidade do agachamento

REMOVED = "aviso.alternativa_retirada"
ADDED = "aviso.alternativa_incluida"
METHOD_FIXED = "aviso.metodo_corrigido"

# Catálogo sintético no molde do test_alternatives: dominante de joelho bilateral
# em repetições, diferindo só no equipamento (e na lateralidade quando pedido).
BARBELL_MAIN = "11111111-1111-4111-8111-111111111111"  # barra e anilhas
SAME_EQUIPMENT_ALT = "22222222-2222-4222-8222-222222222222"  # barra e anilhas de novo
OTHER_EQUIPMENT_ALT = "33333333-3333-4333-8333-333333333333"  # halteres
BODYWEIGHT_MAIN = "44444444-4444-4444-8444-444444444444"  # só o corpo
UNILATERAL_ALT = "55555555-5555-4555-8555-555555555555"  # só o corpo, unilateral
REGION_ALT = "66666666-6666-4666-8666-666666666666"  # carrega a região que o perfil bloqueia
EXCLUDED_ALT = "77777777-7777-4777-8777-777777777777"  # entra na lista de excluídos do perfil


def _repair_plan(
    plan: MesocyclePlan,
    catalog: Catalog,
    equipment: Collection[Equipment | str] = (),
    restricted_regions: Collection[BodyRegion | str] = (),
    excluded: Collection[UUID | str] = (),
) -> Any:  # RepairResult chega no commit feat
    """O conserto; falha por asserção enquanto o módulo falta (molde do T-058)."""
    assert repair is not None, "coach.validation.repair falta (commit feat)"
    return repair.repair_plan(plan, catalog, equipment, restricted_regions, excluded)


@pytest.fixture
def catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


@pytest.fixture
def plan() -> MesocyclePlan:
    return MesocyclePlan.model_validate_json(EXAMPLE_PLAN.read_text(encoding="utf-8"))


def _plan_changing(mutate: Callable[[dict[str, Any]], None]) -> MesocyclePlan:
    """O exemplo com uma mutação, revalidado como plano (o input do conserto)."""
    data: dict[str, Any] = json.loads(EXAMPLE_PLAN.read_text(encoding="utf-8"))
    mutate(data)
    return MesocyclePlan.model_validate(data)


def _entry(
    uuid: str,
    name: str,
    *,
    equipment: tuple[str, ...],
    laterality: str = "bilateral",
    regions: tuple[str, ...] = ("joelho",),
) -> CatalogEntry:
    return CatalogEntry.model_validate(
        {
            "uuid": uuid,
            "name": name,
            "pattern": "dominante_de_joelho",
            "laterality": laterality,
            "unit": "repeticoes",
            "equipment": list(equipment),
            "level": "intermediario",
            "loaded_regions": list(regions),
            "allowed_methods": ["carga_por_esforco", "dupla_progressao"],
            "suggested_method": "carga_por_esforco",
            "can_be_main_lift": True,
        }
    )


def _barbell_main() -> CatalogEntry:
    return _entry(
        BARBELL_MAIN, "Agachamento livre com barra", equipment=("barra", "anilhas")
    )


def _exercise(main: str, **overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "exercise_id": main,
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
        "alternatives": [],
    }
    values.update(overrides)
    return values


def _plan(*exercises: dict[str, Any]) -> MesocyclePlan:
    return MesocyclePlan.model_validate(
        {
            "progression_weeks": 5,
            "days": [{"position": 1, "exercises": list(exercises)}],
            "rationale": "Um exercício para o conserto.",
        }
    )


def _synthetic() -> Catalog:
    return Catalog(
        [
            _barbell_main(),
            _entry(
                SAME_EQUIPMENT_ALT,
                "Agachamento com barra guiada",
                equipment=("barra", "anilhas"),
            ),
            _entry(
                OTHER_EQUIPMENT_ALT, "Agachamento taça com halter", equipment=("halteres",)
            ),
            _entry(BODYWEIGHT_MAIN, "Agachamento sem carga", equipment=()),
        ]
    )


# --- alternativa inválida sai --------------------------------------------------------------------


def test_alternative_with_other_unit_is_removed(catalog: Catalog) -> None:
    # a prancha é em segundos e o «Dead bug», em repetições: a alternativa sai
    def other_unit(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][6]["alternatives"] = [DEAD_BUG]

    result = _repair_plan(_plan_changing(other_unit), catalog, ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[6].alternatives == ()
    assert [(change.code, change.path) for change in result.changes] == [
        (REMOVED, f"{MONDAY_PLANK}.alternatives")
    ]
    assert "Dead bug" in result.changes[0].message
    assert "Prancha" in result.changes[0].message


def test_alternative_with_other_pattern_is_removed(catalog: Catalog) -> None:
    def other_pattern(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][0]["alternatives"] = [FLOOR_PRESS]

    result = _repair_plan(_plan_changing(other_pattern), catalog, ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[0].alternatives == ()
    assert [(change.code, change.path) for change in result.changes] == [
        (REMOVED, f"{MONDAY_BALANCE}.alternatives")
    ]


def test_unknown_alternative_is_removed(catalog: Catalog) -> None:
    def unknown(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][5]["alternatives"] = [str(UNKNOWN)]

    result = _repair_plan(_plan_changing(unknown), catalog, ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[5].alternatives == ()
    assert [(change.code, change.path) for change in result.changes] == [
        (REMOVED, f"{MONDAY_PALLOF}.alternatives")
    ]
    assert str(UNKNOWN) in result.changes[0].message


def test_alternative_with_same_equipment_is_removed() -> None:
    # principal com barra: a alternativa no mesmo equipamento sai, a válida fica
    plan = _plan(
        _exercise(BARBELL_MAIN, alternatives=[SAME_EQUIPMENT_ALT, OTHER_EQUIPMENT_ALT])
    )
    result = _repair_plan(plan, _synthetic(), ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[0].alternatives == (UUID(OTHER_EQUIPMENT_ALT),)
    assert [(change.code, change.path) for change in result.changes] == [
        (REMOVED, "days[0].exercises[0].alternatives")
    ]
    assert "barra guiada" in result.changes[0].message


def test_valid_alternatives_are_kept_in_order() -> None:
    plan = _plan(
        _exercise(BARBELL_MAIN, alternatives=[OTHER_EQUIPMENT_ALT, BODYWEIGHT_MAIN])
    )
    result = _repair_plan(plan, _synthetic(), ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[0].alternatives == (
        UUID(OTHER_EQUIPMENT_ALT),
        UUID(BODYWEIGHT_MAIN),
    )
    assert result.changes == []


def test_alternative_with_unavailable_equipment_is_removed() -> None:
    # halteres fora do perfil: a alternativa sai com aviso; sem outra candidata
    # no catálogo disponível, o exercício fica sem alternativa (T-086)
    catalog = Catalog(
        [
            _barbell_main(),
            _entry(
                OTHER_EQUIPMENT_ALT, "Agachamento taça com halter", equipment=("halteres",)
            ),
        ]
    )
    plan = _plan(_exercise(BARBELL_MAIN, alternatives=[OTHER_EQUIPMENT_ALT]))
    result = _repair_plan(plan, catalog, ALL_EQUIPMENT - {Equipment.DUMBBELLS})
    assert result.plan.days[0].exercises[0].alternatives == ()
    assert [(change.code, change.path) for change in result.changes] == [
        (REMOVED, "days[0].exercises[0].alternatives")
    ]
    assert "taça com halter" in result.changes[0].message


def test_alternative_that_loads_blocked_region_is_removed() -> None:
    # coluna_lombar bloqueada no perfil: a alternativa que a carrega sai com aviso,
    # mesmo com o equipamento dela disponível (T-086)
    catalog = Catalog(
        [
            _barbell_main(),
            _entry(
                REGION_ALT,
                "Agachamento que carrega a lombar",
                equipment=("halteres",),
                regions=("coluna_lombar",),
            ),
        ]
    )
    plan = _plan(_exercise(BARBELL_MAIN, alternatives=[REGION_ALT]))
    result = _repair_plan(plan, catalog, ALL_EQUIPMENT, ("coluna_lombar",))
    assert result.plan.days[0].exercises[0].alternatives == ()
    assert [(change.code, change.path) for change in result.changes] == [
        (REMOVED, "days[0].exercises[0].alternatives")
    ]
    assert "carrega a lombar" in result.changes[0].message


def test_excluded_alternative_is_removed() -> None:
    # a alternativa está na lista de excluídos do perfil: sai com aviso (T-086)
    catalog = Catalog(
        [
            _barbell_main(),
            _entry(
                EXCLUDED_ALT, "Agachamento excluído do perfil", equipment=("halteres",)
            ),
        ]
    )
    plan = _plan(_exercise(BARBELL_MAIN, alternatives=[EXCLUDED_ALT]))
    result = _repair_plan(plan, catalog, ALL_EQUIPMENT, (), (EXCLUDED_ALT,))
    assert result.plan.days[0].exercises[0].alternatives == ()
    assert [(change.code, change.path) for change in result.changes] == [
        (REMOVED, "days[0].exercises[0].alternatives")
    ]
    assert "excluído do perfil" in result.changes[0].message


# --- alternativa obrigatória que falta é preenchida ----------------------------------------------


def test_required_alternative_is_filled_from_catalog() -> None:
    # barra pode estar ocupada: sem alternativa válida, o conserto inclui uma do
    # catálogo disponível — mesmo padrão, mesma unidade, outro equipamento
    minimal = Catalog(
        [
            _barbell_main(),
            _entry(
                OTHER_EQUIPMENT_ALT, "Agachamento taça com halter", equipment=("halteres",)
            ),
        ]
    )
    result = _repair_plan(_plan(_exercise(BARBELL_MAIN)), minimal, ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[0].alternatives == (UUID(OTHER_EQUIPMENT_ALT),)
    assert [(change.code, change.path) for change in result.changes] == [
        (ADDED, "days[0].exercises[0].alternatives")
    ]
    message = result.changes[0].message
    assert "Agachamento livre com barra" in message
    assert "Agachamento taça com halter" in message
    chosen = minimal.get(OTHER_EQUIPMENT_ALT)
    main = minimal.get(BARBELL_MAIN)
    assert chosen.pattern == main.pattern
    assert chosen.unit == main.unit
    assert set(chosen.equipment) != set(main.equipment)


def test_fill_prefers_same_laterality_then_free_equipment() -> None:
    main = _barbell_main()
    # 1) mesma lateralidade primeiro, mesmo com nome «maior»
    laterality = Catalog(
        [
            main,
            _entry(UNILATERAL_ALT, "Alfa unilateral", equipment=(), laterality="unilateral"),
            _entry(BODYWEIGHT_MAIN, "Zeta bilateral", equipment=()),
        ]
    )
    first = _repair_plan(_plan(_exercise(BARBELL_MAIN)), laterality, ALL_EQUIPMENT)
    assert first.plan.days[0].exercises[0].alternatives == (UUID(BODYWEIGHT_MAIN),)
    # 2) equipamento sem barra, polia, rack nem banco vem antes, mesmo com nome «maior»
    equipment = Catalog(
        [
            main,
            _entry(SAME_EQUIPMENT_ALT, "Alfa com banco", equipment=("banco",)),
            _entry(OTHER_EQUIPMENT_ALT, "Beta livre", equipment=()),
        ]
    )
    second = _repair_plan(_plan(_exercise(BARBELL_MAIN)), equipment, ALL_EQUIPMENT)
    assert second.plan.days[0].exercises[0].alternatives == (UUID(OTHER_EQUIPMENT_ALT),)


def test_fill_prefers_candidate_that_is_not_a_main_of_the_same_day() -> None:
    main = _barbell_main()
    catalog = Catalog(
        [
            main,
            _entry(BODYWEIGHT_MAIN, "Alfa sem carga", equipment=()),
            _entry(UNILATERAL_ALT, "Zeta sem carga", equipment=()),
        ]
    )
    plan = _plan(
        _exercise(BARBELL_MAIN),
        _exercise(BODYWEIGHT_MAIN, block="unilateral_estabilidade"),
    )
    result = _repair_plan(plan, catalog, ALL_EQUIPMENT)
    # «Alfa sem carga» é o principal do segundo exercício do dia: a preferência
    # entrega «Zeta sem carga», mesmo com nome depois
    assert result.plan.days[0].exercises[0].alternatives == (UUID(UNILATERAL_ALT),)


def test_no_candidate_leaves_empty_and_rule_still_blocks() -> None:
    # sem candidata no catálogo disponível, fica sem alternativa e a camada 2
    # continua reprovando com regra.sem_alternativa — o conserto não afrouxa a regra
    catalog = Catalog(
        [
            _barbell_main(),
            _entry(
                SAME_EQUIPMENT_ALT,
                "Agachamento com barra guiada",
                equipment=("barra", "anilhas"),
            ),
        ]
    )
    plan = _plan(_exercise(BARBELL_MAIN))
    result = _repair_plan(plan, catalog, ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[0].alternatives == ()
    assert result.changes == []
    assert [
        violation.code for violation in check(result.plan, catalog, ALL_EQUIPMENT)
    ] == ["regra.sem_alternativa"]


def test_fill_skips_candidate_with_unavailable_equipment() -> None:
    # halteres fora do perfil: a «Alfa com halter» não é candidata, mesmo com o
    # nome antes do «Zeta sem carga» na ordem de preferência (T-086)
    catalog = Catalog(
        [
            _barbell_main(),
            _entry(OTHER_EQUIPMENT_ALT, "Alfa com halter", equipment=("halteres",)),
            _entry(BODYWEIGHT_MAIN, "Zeta sem carga", equipment=()),
        ]
    )
    result = _repair_plan(
        _plan(_exercise(BARBELL_MAIN)), catalog, ALL_EQUIPMENT - {Equipment.DUMBBELLS}
    )
    assert result.plan.days[0].exercises[0].alternatives == (UUID(BODYWEIGHT_MAIN),)
    assert [(change.code, change.path) for change in result.changes] == [
        (ADDED, "days[0].exercises[0].alternatives")
    ]
    assert "Zeta sem carga" in result.changes[0].message


def test_fill_skips_candidate_that_loads_blocked_region() -> None:
    # coluna_lombar bloqueada: a «Alfa» que a carrega não é candidata, mesmo com
    # o nome antes do «Zeta sem carga» na ordem de preferência (T-086)
    catalog = Catalog(
        [
            _barbell_main(),
            _entry(
                REGION_ALT,
                "Alfa que carrega a lombar",
                equipment=("halteres",),
                regions=("coluna_lombar",),
            ),
            _entry(BODYWEIGHT_MAIN, "Zeta sem carga", equipment=()),
        ]
    )
    result = _repair_plan(
        _plan(_exercise(BARBELL_MAIN)), catalog, ALL_EQUIPMENT, ("coluna_lombar",)
    )
    assert result.plan.days[0].exercises[0].alternatives == (UUID(BODYWEIGHT_MAIN),)
    assert [(change.code, change.path) for change in result.changes] == [
        (ADDED, "days[0].exercises[0].alternatives")
    ]
    assert "Zeta sem carga" in result.changes[0].message


def test_fill_skips_excluded_candidate() -> None:
    # a «Alfa» está na lista de excluídos do perfil: não é candidata, mesmo com o
    # nome antes do «Zeta sem carga» na ordem de preferência (T-086)
    catalog = Catalog(
        [
            _barbell_main(),
            _entry(EXCLUDED_ALT, "Alfa excluída do perfil", equipment=("halteres",)),
            _entry(BODYWEIGHT_MAIN, "Zeta sem carga", equipment=()),
        ]
    )
    result = _repair_plan(
        _plan(_exercise(BARBELL_MAIN)), catalog, ALL_EQUIPMENT, (), (EXCLUDED_ALT,)
    )
    assert result.plan.days[0].exercises[0].alternatives == (UUID(BODYWEIGHT_MAIN),)
    assert [(change.code, change.path) for change in result.changes] == [
        (ADDED, "days[0].exercises[0].alternatives")
    ]
    assert "Zeta sem carga" in result.changes[0].message


# --- método único é corrigido --------------------------------------------------------------------


def test_single_allowed_method_is_fixed(catalog: Catalog) -> None:
    # a abdução de quadril aceita só dupla_progressao: o conserto troca o método e avisa
    def wrong_method(data: dict[str, Any]) -> None:
        data["days"][1]["exercises"][5]["method"] = "carga_por_esforco"

    broken = _plan_changing(wrong_method)
    result = _repair_plan(broken, catalog, ALL_EQUIPMENT)
    assert result.plan.days[1].exercises[5].method == ProgressionMethod.DOUBLE_PROGRESSION
    assert [(change.code, change.path) for change in result.changes] == [
        (METHOD_FIXED, f"{TUESDAY_GLUTEUS}.method")
    ]
    assert "Abdução" in result.changes[0].message
    assert "dupla_progressao" in result.changes[0].message
    assert broken.days[1].exercises[5].method == ProgressionMethod.LOAD_BY_EFFORT


def test_method_with_two_allowed_is_left_alone(catalog: Catalog) -> None:
    # o agachamento aceita dois métodos: por_tempo não é um deles, mas o conserto
    # não escolhe — a camada 2 continua reprovando com catalogo.metodo_nao_permitido
    def wrong_method(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["method"] = "por_tempo"

    broken = _plan_changing(wrong_method)
    result = _repair_plan(broken, catalog, ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[2].method == ProgressionMethod.TIME
    assert METHOD_FIXED not in {change.code for change in result.changes}
    codes = {violation.code for violation in check(result.plan, catalog, ALL_EQUIPMENT)}
    assert codes == {"catalogo.metodo_nao_permitido"}


# --- o contrato do conserto ----------------------------------------------------------------------


def test_repair_is_idempotent(catalog: Catalog) -> None:
    def three_problems(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["alternatives"] = []  # barra sem alternativa
        data["days"][0]["exercises"][5]["alternatives"] = [str(UNKNOWN)]  # inexistente
        data["days"][1]["exercises"][5]["method"] = "carga_por_esforco"  # método único

    first = _repair_plan(_plan_changing(three_problems), catalog, ALL_EQUIPMENT)
    assert [change.code for change in first.changes] == [ADDED, REMOVED, METHOD_FIXED]
    second = _repair_plan(first.plan, catalog, ALL_EQUIPMENT)
    assert second.plan == first.plan
    assert second.changes == []


def test_input_plan_is_untouched(catalog: Catalog) -> None:
    def three_problems(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][2]["alternatives"] = []
        data["days"][0]["exercises"][5]["alternatives"] = [str(UNKNOWN)]
        data["days"][1]["exercises"][5]["method"] = "carga_por_esforco"

    broken = _plan_changing(three_problems)
    before = broken.model_copy(deep=True)
    result = _repair_plan(broken, catalog, ALL_EQUIPMENT)
    assert broken == before
    assert result.plan != before


def test_plan_with_unknown_main_comes_back_unchanged(catalog: Catalog) -> None:
    # principal fora do catálogo é assunto do LLM: nada de conserto, nada de erro
    def unknown_main(data: dict[str, Any]) -> None:
        data["days"][0]["exercises"][4]["exercise_id"] = str(UNKNOWN)

    broken = _plan_changing(unknown_main)
    result = _repair_plan(broken, catalog, ALL_EQUIPMENT)
    assert result.plan == broken
    assert result.changes == []


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        ("Carga leve; também serve de ativação de escápulas.",
         "Carga leve; também serve de ativação de escápulas."),
        ("Tronco alto, sem inclinar para o lado da carga.",
         "Tronco alto, sem inclinar para o lado da carga."),
        ("", ""),
        ("Faça 10 de cada lado.", ""),
        ("3x12, descanso de 60 s", ""),
        ("Banco a 30 graus.", ""),
        ("Segure ２ segundos no alto.", ""),
        ("Segure ² segundos no alto.", ""),
        ("Faça dez de cada lado.", "Faça dez de cada lado."),
    ],
)
def test_note_repair_removes_digits_and_keeps_other_text(note: str, expected: str) -> None:
    plan = _plan(_exercise(BODYWEIGHT_MAIN, notes=note))
    result = _repair_plan(plan, _synthetic(), ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[0].notes == expected
    assert [change.code for change in result.changes] == (
        ["aviso.nota_com_numero"] if note != expected else []
    )
    assert plan.days[0].exercises[0].notes == note


def test_note_removed_warning_names_the_exercise_and_the_notes_path() -> None:
    plan = _plan(
        _exercise(BODYWEIGHT_MAIN),
        _exercise(BODYWEIGHT_MAIN, notes="Faça 10 de cada lado."),
    )
    result = _repair_plan(plan, _synthetic(), ALL_EQUIPMENT)
    assert [(change.code, change.path, change.message) for change in result.changes] == [
        (
            "aviso.nota_com_numero",
            "days[0].exercises[1].notes",
            "a observação de «Agachamento sem carga» trazia número e foi retirada: "
            "séries, repetições e descanso saem só da prescrição",
        )
    ]
    assert repair.NOTE_REMOVED == "aviso.nota_com_numero"


def test_note_with_digit_is_removed_even_outside_the_catalog() -> None:
    plan = _plan(_exercise(str(UNKNOWN), notes="3x12", alternatives=[SAME_EQUIPMENT_ALT]))
    result = _repair_plan(plan, _synthetic(), ALL_EQUIPMENT)
    assert result.plan == _plan(_exercise(str(UNKNOWN), alternatives=[SAME_EQUIPMENT_ALT]))
    assert [(change.code, change.path, change.message) for change in result.changes] == [
        (
            "aviso.nota_com_numero",
            "days[0].exercises[0].notes",
            f"a observação de «{UNKNOWN}» trazia número e foi retirada: "
            "séries, repetições e descanso saem só da prescrição",
        )
    ]


def test_note_with_digit_is_removed_even_when_excluded() -> None:
    plan = _plan(_exercise(BARBELL_MAIN, notes="3x12", alternatives=[SAME_EQUIPMENT_ALT]))
    result = _repair_plan(plan, _synthetic(), ALL_EQUIPMENT, excluded=[BARBELL_MAIN])
    assert result.plan == _plan(_exercise(BARBELL_MAIN, alternatives=[SAME_EQUIPMENT_ALT]))
    assert [(change.code, change.path) for change in result.changes] == [
        ("aviso.nota_com_numero", "days[0].exercises[0].notes")
    ]


def test_note_repair_is_idempotent() -> None:
    plan = _plan(_exercise(BODYWEIGHT_MAIN, notes="3x12"))
    first = _repair_plan(plan, _synthetic(), ALL_EQUIPMENT)
    assert first.plan.days[0].exercises[0].notes == ""
    second = _repair_plan(first.plan, _synthetic(), ALL_EQUIPMENT)
    assert second.plan == first.plan
    assert second.changes == []


def test_note_repair_leaves_alternatives_and_method_alone(catalog: Catalog) -> None:
    plan = _plan(_exercise(BARBELL_MAIN, notes="3x12", alternatives=[SAME_EQUIPMENT_ALT]))
    result = _repair_plan(plan, _synthetic(), ALL_EQUIPMENT)
    assert result.plan == _plan(_exercise(BARBELL_MAIN, alternatives=[BODYWEIGHT_MAIN]))
    assert [(change.code, change.path) for change in result.changes
            if change.code != "aviso.nota_com_numero"] == [
        (REMOVED, "days[0].exercises[0].alternatives"),
        (ADDED, "days[0].exercises[0].alternatives"),
    ]

    def wrong_method_and_note(data: dict[str, Any]) -> None:
        data["days"][1]["exercises"][5]["method"] = "carga_por_esforco"
        data["days"][1]["exercises"][5]["notes"] = "3x12"

    fixed = _repair_plan(_plan_changing(wrong_method_and_note), catalog, ALL_EQUIPMENT)
    exercise = fixed.plan.days[1].exercises[5]
    assert exercise.notes == ""
    assert exercise.method == ProgressionMethod.DOUBLE_PROGRESSION
    assert [(change.code, change.path) for change in fixed.changes
            if change.code != "aviso.nota_com_numero"] == [
        (METHOD_FIXED, f"{TUESDAY_GLUTEUS}.method")
    ]


# --- a alternativa de outra lateralidade sai e a incluída é feita do mesmo jeito (RF-18, T-161) ---
# Oráculo: entradas reais do catálogo, pela UUID (nome na linha).

REAL_CATALOG = REPO / "catalog" / "exercises.yaml"
BENT_OVER_BARBELL_ROW = "4af6dbd9-8991-484b-9810-68f117c21edf"  # «Remada curvada com barra»
SINGLE_ARM_DUMBBELL_ROW = "94a5c406-7bcd-47f3-9687-bdf92a763932"  # «Remada unilateral c/ halter»
INVERTED_ROW = "8d56eb18-b000-41ff-8b31-c74df3a4b34b"  # «Remada invertida»: bilateral, barra fixa
PALLOF_CABLE = "e56f2970-e4c9-45eb-8e8c-52abb590e7a6"  # «Pallof press na polia»: bilateral
BIRD_DOG = "6349365e-e901-4280-a1b7-65734986f47d"  # «Bird dog»: unilateral e alternado


def _row_plan(alternatives: list[str]) -> MesocyclePlan:
    return _plan(
        _exercise(
            BENT_OVER_BARBELL_ROW,
            pattern="puxar_horizontal",
            range_min=5,
            range_max=8,
            alternatives=alternatives,
        )
    )


def test_an_alternative_of_another_laterality_is_removed_with_the_warning() -> None:
    real = load_catalog(REAL_CATALOG)
    result = _repair_plan(_row_plan([SINGLE_ARM_DUMBBELL_ROW]), real, ALL_EQUIPMENT)
    assert UUID(SINGLE_ARM_DUMBBELL_ROW) not in result.plan.days[0].exercises[0].alternatives
    assert result.changes[0].code == REMOVED
    assert result.changes[0].path == "days[0].exercises[0].alternatives"
    assert "Remada unilateral com um halter" in result.changes[0].message


def test_the_alternative_included_in_place_of_it_has_the_same_laterality() -> None:
    real = load_catalog(REAL_CATALOG)
    result = _repair_plan(_row_plan([SINGLE_ARM_DUMBBELL_ROW]), real, ALL_EQUIPMENT)
    # só «Remada sentada na polia» e «Remada invertida» são bilaterais com outro equipamento; a
    # invertida (barra fixa) vem antes porque o equipamento dela não é disputado
    assert [change.code for change in result.changes] == [REMOVED, ADDED]
    assert result.plan.days[0].exercises[0].alternatives == (UUID(INVERTED_ROW),)


def test_a_candidate_of_another_laterality_is_never_included() -> None:
    # com barra, anilhas, halteres e banco só sobra a remada unilateral com halter como outra
    # remada de outro equipamento: o exercício fica sem alternativa em vez de ganhá-la
    real = load_catalog(REAL_CATALOG)
    equipment = {Equipment.BARBELL, Equipment.PLATES, Equipment.DUMBBELLS, Equipment.BENCH}
    result = _repair_plan(_row_plan([]), real, equipment)
    assert result.plan.days[0].exercises[0].alternatives == ()
    assert result.changes == []


def test_an_alternating_alternative_of_a_bilateral_exercise_is_removed() -> None:
    real = load_catalog(REAL_CATALOG)
    plan = _plan(
        _exercise(
            PALLOF_CABLE,
            block="prevencao",
            pattern="anti_rotacao",
            method="dupla_progressao",
            alternatives=[BIRD_DOG],
        )
    )
    result = _repair_plan(plan, real, ALL_EQUIPMENT)
    assert UUID(BIRD_DOG) not in result.plan.days[0].exercises[0].alternatives
    assert result.changes[0].code == REMOVED


def test_an_alternative_of_the_same_laterality_is_kept() -> None:
    real = load_catalog(REAL_CATALOG)
    result = _repair_plan(_row_plan([INVERTED_ROW]), real, ALL_EQUIPMENT)
    assert result.plan.days[0].exercises[0].alternatives == (UUID(INVERTED_ROW),)
    assert result.changes == []


def test_an_alternating_candidate_is_never_included_for_a_non_alternating_exercise() -> None:
    # guarda (nasce verde): «Remada unilateral com um halter» troca de lado só ao fim da série; com
    # halteres e banco só restam a «gorila alternada» e a «do renegado», que são alternadas
    real = load_catalog(REAL_CATALOG)
    plan = _plan(
        _exercise(
            SINGLE_ARM_DUMBBELL_ROW,
            pattern="puxar_horizontal",
            laterality="unilateral",
            starting_side="esquerdo",
            method="dupla_progressao",
            range_min=8,
            range_max=12,
        )
    )
    result = _repair_plan(plan, real, {Equipment.DUMBBELLS, Equipment.BENCH})
    assert result.plan.days[0].exercises[0].alternatives == ()
    assert result.changes == []
