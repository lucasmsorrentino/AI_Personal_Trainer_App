"""Planejador (T-023): texto sem JSON é violação da camada 1 e vale nova tentativa."""

from collections.abc import Callable
from typing import Any

from coach.catalog import Catalog
from coach.domain.plan import example_plan
from coach.planner.planner import plan
from coach.profile.model import AthleteProfile


def test_text_without_json_is_a_layer_1_violation_and_is_retried(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("lixo", "valido")
    result = plan(perfil, catalogo, llm=spy)
    assert result.ok is True
    assert result.plan == example_plan()
    assert result.attempts == 2
    assert [violation.code for violation in result.violations[0]] == ["schema.json_invalido"]
    assert result.violations[0][0].message in spy.texts(1)
