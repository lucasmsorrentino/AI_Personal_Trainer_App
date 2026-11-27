"""Regra do nível do exercício (RF-18, spec revisão 45): fora do preparo, nada abaixo do aluno.

A costura é o plano de exemplo contra o catálogo mini, pela função da regra e pela porta inteira do
validador. O oráculo é a lista de exercícios do exemplo escrita à mão, com o bloco e o nível de
cada um no catálogo mini (``tests/fixtures/catalog_mini.yaml``).
"""

from pathlib import Path

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.plan import example_plan
from coach.domain.vocab import Equipment, Level
from coach.prompts import example_plan_text
from coach.validation import level
from coach.validation.pipeline import ValidationContext, validate_with_warnings

REPO = Path(__file__).resolve().parents[2]
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"
ALL_EQUIPMENT = frozenset(Equipment)

# O exemplo, exercício a exercício (bloco · nível no catálogo mini). Força, unilateral e
# estabilidade, anti-rotação e core são todos de nível intermediário, o do perfil de exemplo.
PREP_PATHS = {
    "days[0].exercises[0]",  # equilíbrio unipodal · preparo · iniciante
    "days[0].exercises[1]",  # mobilidade de quadril 90/90 · preparo · iniciante
    "days[1].exercises[0]",
    "days[1].exercises[1]",
    "days[2].exercises[0]",
    "days[2].exercises[1]",
}
# A prevenção da saúde articular (glúteo médio, panturrilha e tibial, manguito) é iniciante por
# natureza, sem progressão de nível: fica fora da regra (spec, revisão 49). O core não fica.
ARTICULAR_PREVENTION = {
    "days[1].exercises[5]",  # abdução de quadril deitado de lado · glúteo médio · iniciante
    "days[1].exercises[6]",  # elevação de tibial apoiado na parede · tibial · iniciante
    "days[2].exercises[6]",  # rotação externa de ombro com elástico · manguito · iniciante
}
INTERMEDIATE_OUTSIDE_PREP = {
    "days[0].exercises[2]",  # agachamento livre com barra · força
    "days[0].exercises[3]",  # supino reto com halteres · força
    "days[0].exercises[4]",  # terra unilateral com halter · unilateral e estabilidade
    "days[0].exercises[5]",  # Pallof press com elástico · anti-rotação
    "days[0].exercises[6]",  # prancha frontal · prevenção (core)
    "days[1].exercises[2]",  # barra fixa pronada · força
    "days[1].exercises[3]",  # terra romeno com barra · unilateral e estabilidade
    "days[1].exercises[4]",  # prancha com remada de kettlebell (um braço) · anti-rotação
    "days[2].exercises[2]",  # remada curvada com barra · força
    "days[2].exercises[3]",  # desenvolvimento com halteres em pé · força
    "days[2].exercises[4]",  # afundo reverso com halteres · unilateral e estabilidade
    "days[2].exercises[5]",  # Pallof press com elástico · anti-rotação
}


def _catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


def _paths(experience: Level | None) -> set[str]:
    violations = level.check(example_plan(), _catalog(), experience)
    assert all(violation.code == "regra.nivel_do_exercicio" for violation in violations)
    return {violation.path for violation in violations}


def test_an_exercise_below_the_athlete_level_outside_the_preparation_is_a_violation() -> None:
    assert _paths(Level.ADVANCED) == INTERMEDIATE_OUTSIDE_PREP


def test_the_example_plan_is_at_the_level_of_the_example_profile() -> None:
    assert _paths(Level.INTERMEDIATE) == set()


def test_the_preparation_never_counts_even_when_every_exercise_is_below_the_athlete() -> None:
    assert not _paths(Level.ADVANCED) & PREP_PATHS


def test_articular_prevention_is_never_below_the_level_not_even_for_an_advanced_athlete() -> None:
    assert not _paths(Level.ADVANCED) & ARTICULAR_PREVENTION


def test_core_prevention_still_follows_the_level_rule() -> None:
    assert "days[0].exercises[6]" in _paths(Level.ADVANCED)  # prancha frontal · core


def test_an_exercise_at_or_above_the_athlete_level_is_allowed() -> None:
    assert _paths(Level.BEGINNER) == set()
    assert _paths(Level.INTERMEDIATE) == set()


def test_a_profile_without_experience_has_no_level_rule() -> None:
    assert _paths(None) == set()


def test_the_message_says_which_exercise_and_why_in_plain_words() -> None:
    violations = level.check(example_plan(), _catalog(), Level.ADVANCED)
    bench_press = next(v for v in violations if v.path == "days[0].exercises[3]")

    assert "«Supino reto com halteres»" in bench_press.message
    assert "intermediário" in bench_press.message
    assert "avançado" in bench_press.message
    assert "preparo" in bench_press.message


def test_an_exercise_that_is_not_in_the_catalog_is_left_to_the_catalog_layer() -> None:
    without_bench_press = Catalog(
        [entry for entry in _catalog() if entry.name != "Supino reto com halteres"]
    )

    violations = level.check(example_plan(), without_bench_press, Level.ADVANCED)

    assert {violation.path for violation in violations} == INTERMEDIATE_OUTSIDE_PREP - {
        "days[0].exercises[3]"
    }


def _context(experience: Level | None) -> ValidationContext:
    return ValidationContext(
        catalog=_catalog(),
        session_minutes=70,
        equipment=ALL_EQUIPMENT,
        experience=experience,
    )


def test_the_validator_rejects_the_plan_with_the_level_violations() -> None:
    outcome = validate_with_warnings(example_plan_text(), _context(Level.ADVANCED))

    assert outcome.plan is None
    assert {v.path for v in outcome.violations if v.code == "regra.nivel_do_exercicio"} == (
        INTERMEDIATE_OUTSIDE_PREP
    )


def test_the_validator_accepts_the_plan_when_the_athlete_is_intermediate() -> None:
    outcome = validate_with_warnings(example_plan_text(), _context(Level.INTERMEDIATE))

    assert outcome.violations == []
    assert outcome.plan == example_plan()


def test_the_validator_does_not_ask_for_level_when_the_context_has_no_experience() -> None:
    outcome = validate_with_warnings(example_plan_text(), _context(None))

    assert outcome.violations == []
    assert outcome.plan == example_plan()
