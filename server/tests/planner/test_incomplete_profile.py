"""Planejador (T-023): perfil incompleto é recusado sem chamar o LLM (RF-14)."""

from collections.abc import Callable
from typing import Any

from coach.catalog import Catalog
from coach.domain.plan import example_plan
from coach.planner.planner import plan
from coach.profile.model import AthleteProfile


def test_incomplete_profile_is_refused_with_zero_calls(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    perfil = AthleteProfile.model_validate(perfil_dict(remover=("idade", "equipamentos")))
    previous = example_plan()
    spy = llm("valido")
    result = plan(perfil, catalogo, previous, llm=spy)
    assert spy.calls == []
    assert result.ok is False
    assert result.attempts == 0
    assert result.calls == []
    assert result.plan is previous
    assert result.missing_fields == ("idade", "equipamentos")


def test_refusal_names_the_missing_fields_in_portuguese(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    perfil = AthleteProfile.model_validate(perfil_dict(remover=("minutos_por_sessao",)))
    result = plan(perfil, catalogo, llm=llm())
    assert result.warning is not None
    assert "perfil incompleto" in result.warning.lower()
    assert "minutos_por_sessao" in result.warning


def test_complete_profile_has_no_missing_fields(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    result = plan(perfil, catalogo, llm=llm("valido"))
    assert result.missing_fields == ()
