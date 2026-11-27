"""Vocabulário de domínio: valores PT-BR estáveis (SPEC-001 § Vocabulário)."""

import re
from enum import StrEnum

import pytest

from coach.domain import vocab

STABLE_VALUE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")

EXPECTED = {
    "MovementPattern": {
        "dominante_de_joelho",
        "dominante_de_quadril",
        "empurrar_horizontal",
        "empurrar_vertical",
        "puxar_horizontal",
        "puxar_vertical",
        "carregar",
        "anti_rotacao",
        "equilibrio",
        "mobilidade",
        "manguito",
        "gluteo_medio",
        "panturrilha_tibial",
        "core",
    },
    "Block": {"preparo", "forca", "unilateral_estabilidade", "prevencao"},
    "Laterality": {"bilateral", "unilateral"},
    "Side": {"esquerdo", "direito", "ambos"},
    "ProgressionMethod": {
        "carga_por_esforco",
        "dupla_progressao",
        "por_dificuldade",
        "por_tempo",
        "por_amplitude",
    },
    "Unit": {"repeticoes", "segundos"},
    "Level": {"iniciante", "intermediario", "avancado"},
    "Weekday": {"segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"},
    "WorkoutVersion": {"curta", "media", "completa"},
}

ALL_ENUMS = [*EXPECTED, "Equipment", "BodyRegion"]


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_enum_has_exactly_the_spec_values(name: str) -> None:
    enum = getattr(vocab, name)
    assert {member.value for member in enum} == EXPECTED[name]


@pytest.mark.parametrize("name", ALL_ENUMS)
def test_enum_values_are_stable_ascii_snake_case(name: str) -> None:
    enum = getattr(vocab, name)
    assert issubclass(enum, StrEnum)
    assert len(enum) > 0
    for member in enum:
        assert STABLE_VALUE.match(member.value), member.value


def test_equipment_covers_free_weights_and_bodyweight_tools() -> None:
    values = {member.value for member in vocab.Equipment}
    assert {"barra", "anilhas", "halteres", "kettlebell", "barra_fixa", "elastico"} <= values


def test_body_region_covers_the_main_joints() -> None:
    values = {member.value for member in vocab.BodyRegion}
    assert {"ombro", "cotovelo", "coluna_lombar", "quadril", "joelho", "tornozelo_pe"} <= values


def test_block_order_follows_the_model_session() -> None:
    assert [block.value for block in vocab.BLOCK_ORDER] == [
        "preparo",
        "forca",
        "unilateral_estabilidade",
        "prevencao",
    ]
    assert vocab.Block("forca").order == 1


def test_workout_version_order_goes_from_short_to_full() -> None:
    assert [version.value for version in vocab.WORKOUT_VERSION_ORDER] == [
        "curta",
        "media",
        "completa",
    ]
    assert [version.order for version in vocab.WORKOUT_VERSION_ORDER] == [0, 1, 2]


def test_weekday_iso_numbers_start_on_monday() -> None:
    assert [day.iso for day in vocab.Weekday] == [1, 2, 3, 4, 5, 6, 7]
    assert vocab.Weekday.from_iso(5) is vocab.Weekday("sexta")
    with pytest.raises(ValueError):
        vocab.Weekday.from_iso(8)


def test_pattern_groups_follow_the_balance_rules() -> None:
    p = vocab.MovementPattern
    assert {x.value for x in vocab.PUSH_PATTERNS} == {"empurrar_horizontal", "empurrar_vertical"}
    assert {x.value for x in vocab.PULL_PATTERNS} == {"puxar_horizontal", "puxar_vertical"}
    assert {x.value for x in vocab.LEG_PATTERNS} == {"dominante_de_joelho", "dominante_de_quadril"}
    assert p("panturrilha_tibial") not in vocab.LEG_PATTERNS
    assert {x.value for x in vocab.PREVENTION_PATTERNS} == {
        "manguito",
        "gluteo_medio",
        "panturrilha_tibial",
        "core",
    }
