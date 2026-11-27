"""O ``planner_v9`` e o ``conhecimento_treino_v3`` ensinam o preparo do dia e o nível (T-176).

O ``v9`` ainda não rodou em produção, então muda no próprio arquivo. Dois pedaços: o catálogo que
o planejador recebe passa a dizer o nível de cada exercício e a região de cada exercício de
preparo (sem isso ele só descobriria pelo retorno do validador), e o texto explica as regras com
a fonte (RAMP, Jeffreys 2007). O oráculo é o catálogo mini (``tests/fixtures/catalog_mini.yaml``),
lido à mão.
"""

import json
from collections.abc import Callable
from typing import Any

from coach import prompts
from coach.catalog import Catalog
from coach.planner.planner import plan
from coach.profile.model import AthleteProfile

SQUAT = "ba481fe3-f2f7-4165-979f-c7d6bddd3c61"  # agachamento livre com barra · intermediário
CUFF_ROTATION = "1a1397d4-a7e2-498d-818c-16cf5d161041"  # rotação externa com elástico · iniciante
HIP_90_90 = "95829678-c0bc-4e40-a52a-c2f9a307b7c7"  # mobilidade de quadril 90/90 · quadril


def _catalog_lines(perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]) -> dict:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v9")
    system: str = spy.texts(0)
    lines = [line for line in system.splitlines() if line.startswith('{"uuid"')]
    assert lines, "o prompt não trouxe o catálogo"
    return {json.loads(line)["uuid"]: json.loads(line) for line in lines}


def test_the_catalog_in_the_prompt_tells_the_level_of_each_exercise(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    lines = _catalog_lines(perfil, catalogo, llm)
    assert lines[SQUAT]["level"] == "intermediario"
    assert lines[CUFF_ROTATION]["level"] == "iniciante"


def test_the_catalog_in_the_prompt_tells_the_region_of_each_preparation_exercise(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    lines = _catalog_lines(perfil, catalogo, llm)
    assert lines[HIP_90_90]["mobility_region"] == "quadril"
    assert lines[SQUAT]["mobility_region"] is None


def test_v9_explains_the_workout_preparation_with_its_source() -> None:
    text = prompts.load("planner", "v9")
    assert "Preparo do dia" in text
    assert "RAMP" in text
    assert "Jeffreys" in text
    assert "2 a 3 exercícios" in text
    assert "no máximo 2 treinos" in text
    assert "mobility_region" in text
    for region in ("tornozelo", "quadril", "coluna torácica", "ombro e escápula"):
        assert region in text


def test_v9_tells_the_level_rule_and_its_exception() -> None:
    text = prompts.load("planner", "v9")
    assert "Nível do exercício" in text
    assert "só o preparo aceita" in text
    for pattern in ("manguito", "glúteo médio", "panturrilha e tibial"):
        assert pattern in text.split("Nível do exercício", 1)[1].split("\n\n", 2)[1]


def test_v9_checks_the_preparation_before_answering() -> None:
    text = prompts.load("planner", "v9")
    checks = text.split("## Conferência antes de responder", 1)[1].split("## Formato de saída")[0]
    assert "preparo" in checks.lower()
    assert "quatro regiões" in checks


def test_knowledge_v3_explains_the_workout_preparation_with_its_source() -> None:
    v3 = prompts.load("conhecimento_treino", "v3")
    assert "RAMP" in v3
    assert "Jeffreys" in v3
    assert "Professional Strength and Conditioning" in v3
    assert "2007" in v3
    assert "preparo do dia" in v3.lower()
    assert "$" not in v3  # sem cifrão, para não virar placeholder no render
