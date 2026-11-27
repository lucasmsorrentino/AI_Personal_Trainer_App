"""O ``planner_v8`` e o ``conhecimento_treino_v2``: o plano em sequência de treinos (spec rev. 45).

O ``v8`` parte do ``v7`` e troca o dia da semana pela sequência (Treino A, B, …) e a semana pela
volta; a base ``v2`` parte da ``v1`` com a mesma troca. As versões anteriores ficam no
repositório, sem edição: a ``plan_version`` registra qual prompt fez cada plano.
"""

from collections.abc import Callable
from string import Template
from typing import Any

import pytest

from coach import prompts
from coach.catalog import Catalog
from coach.planner.planner import plan
from coach.profile.model import AthleteProfile


def _system(spy: Any) -> str:
    assert spy.calls, "o planejador não chamou o LLM"
    system: str = spy.calls[0]["messages"][0]["content"]
    return system


def test_v8_asks_for_a_sequence_of_workouts_without_weekdays() -> None:
    v8 = prompts.load("planner", "v8")
    assert "weekday" not in v8
    assert "segunda" not in v8
    assert "`days[].position`" in v8
    assert "Treino A" in v8
    assert "volta" in v8


def test_v8_forbids_heavy_legs_in_consecutive_workouts_including_last_and_first() -> None:
    v8 = prompts.load("planner", "v8")
    assert "Perna pesada em treinos seguidos é proibida." in v8
    assert "o último e o primeiro também são seguidos" in v8
    assert "dias seguidos" not in v8


def test_v8_keeps_every_placeholder_of_v7() -> None:
    v7 = set(Template(prompts.load("planner", "v7")).get_identifiers())
    v8 = set(Template(prompts.load("planner", "v8")).get_identifiers())
    assert v8 == v7


def test_knowledge_v2_explains_the_sequence_and_the_turn() -> None:
    v2 = prompts.load("conhecimento_treino", "v2")
    assert "Base de conhecimento de treino · v2" in v2
    assert "volta" in v2
    assert "treinos seguidos" in v2
    assert "dias seguidos" not in v2
    assert "$" not in v2  # sem cifrão, para não virar placeholder no render


@pytest.mark.parametrize(
    ("name", "version"),
    [*(("planner", f"v{n}") for n in range(1, 8)), ("conhecimento_treino", "v1")],
)
def test_the_previous_versions_stay(name: str, version: str) -> None:
    assert prompts.load(name, version)


def test_v8_sends_the_knowledge_v2(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    result = plan(perfil, catalogo, llm=spy, prompt_version="v8")
    assert result.prompt_version == "v8"
    system = _system(spy)
    assert "Planejador de mesociclo · v8" in system
    assert prompts.load("conhecimento_treino", "v2") in system
    assert "Base de conhecimento de treino · v1" not in system


def test_v7_still_sends_the_knowledge_v1(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v7")
    assert prompts.load("conhecimento_treino", "v1") in _system(spy)


def test_the_profile_sent_has_the_workouts_per_week_and_no_weekday(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    dados = perfil_dict()
    dados.pop("dias", None)
    perfil = AthleteProfile.model_validate({**dados, "treinos_por_semana": 5})
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v8")
    system = _system(spy)
    assert '"treinos_por_semana": 5' in system
    assert "dias_por_semana" not in system
