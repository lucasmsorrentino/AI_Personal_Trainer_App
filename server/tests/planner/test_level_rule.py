"""Planejador (T-175): a regra do nível do exercício vale para o perfil que pede o plano.

O perfil de teste é intermediário (``conftest``); o oráculo é o nível de cada exercício do plano
de exemplo no catálogo mini, que não tem exercício avançado.
"""

from collections.abc import Callable
from typing import Any

from coach.catalog import Catalog
from coach.planner.planner import plan
from coach.profile.model import AthleteProfile

LEVEL_CODE = "regra.nivel_do_exercicio"


def test_an_advanced_athlete_gets_the_level_violations_of_the_plan_below_his_level(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    advanced = AthleteProfile.model_validate(perfil_dict(experiencia="avancado"))

    result = plan(advanced, catalogo, llm=llm("valido", "valido", "valido"))

    assert result.ok is False
    codes = {violation.code for violation in result.violations[0]}
    assert LEVEL_CODE in codes


def test_the_level_violation_names_the_exercise_and_the_athlete_level(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    advanced = AthleteProfile.model_validate(perfil_dict(experiencia="avancado"))

    result = plan(advanced, catalogo, llm=llm("valido", "valido", "valido"))

    messages = [v.message for v in result.violations[0] if v.code == LEVEL_CODE]
    assert any("«Agachamento livre com barra»" in m and "avançado" in m for m in messages)
