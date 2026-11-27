"""O ``planner_v9`` e o ``conhecimento_treino_v3`` (T-173): o superset que economiza tempo.

O ``v9`` parte do ``v8`` com a conta da duração calibrada com a duração real dos treinos
(medida de 24/11/2026): 280 s por exercício de preparo e 60 s por série fora do preparo —
arrumar a carga, marcar a série, descanso que passa. O superset passa a economizar o
descanso: os exercícios da rodada somam o trabalho e a rodada tem **um** descanso só, com o
par de antagonistas (empurrar com puxar) como forma preferida de caber no teto (Robbins et
al. 2010; Iversen et al. 2021). A base ``v3`` parte da ``v2`` com a mesma regra.

A tabela de custo é conferida contra o estimador do validador (``duration.exercise_seconds``,
com ``PlanLimits()`` padrão): o número no texto não pode divergir da conta.
"""

from __future__ import annotations

from collections.abc import Callable
from string import Template
from typing import Any

import pytest

from coach import prompts
from coach.catalog import Catalog
from coach.domain.plan import ExercisePrescription, example_plan
from coach.domain.rules import PlanLimits
from coach.domain.vocab import Laterality, Unit
from coach.planner.planner import plan
from coach.profile.model import AthleteProfile
from coach.validation.duration import exercise_seconds


def _v9() -> str:
    return prompts.load("planner", "v9")


def _system(spy: Any) -> str:
    assert spy.calls, "o planejador não chamou o LLM"
    system: str = spy.calls[0]["messages"][0]["content"]
    return system


def test_v9_keeps_every_placeholder_of_v8() -> None:
    v8 = set(Template(prompts.load("planner", "v8")).get_identifiers())
    v9 = set(Template(_v9()).get_identifiers())
    assert v9 == v8


def test_v9_teaches_the_measured_estimate() -> None:
    # as constantes medidas em 24/11/2026 (T-173): 280 s por exercício de preparo e 60 s por
    # série fora do preparo; o superset ganha o descanso econômico, e a leitura antiga sai
    text = _v9()
    assert "Preparo: 280 s por exercício" in text
    assert "60 s por série" in text
    assert "um descanso só" in text
    assert "Superset não desconta" not in text


def test_v9_prefers_the_antagonist_pair_to_fit_the_ceiling() -> None:
    # spec, revisão 45 (linha «Encurtar a sessão»): pares de antagonistas em superset, a
    # forma preferida de caber no teto, com as fontes
    text = _v9()
    assert "empurrar com puxar" in text
    assert "forma preferida" in text
    assert "Robbins" in text
    assert "Iversen" in text


def test_knowledge_v3_explains_the_preferred_way_to_shorten_the_session() -> None:
    v3 = prompts.load("conhecimento_treino", "v3")
    assert "Base de conhecimento de treino · v3" in v3
    assert "antagonistas" in v3
    assert "empurrar com puxar" in v3
    assert "Robbins" in v3
    assert "Iversen" in v3
    assert "$" not in v3  # sem cifrão, para não virar placeholder no render


# Esperado à mão: séries × (trabalho + descanso + 60 s por série) + 60 s de transição; o
# trabalho é o topo × 4 s (repetições), o topo em segundos (segundos) e ×2 no unilateral.
# Ex.: 4 × (6 × 4 + 150 + 60) + 60 = 996 s = 16,6 min.
COST_TABLE = [
    pytest.param(Laterality.BILATERAL, Unit.REPETITIONS, 4, 4, 6, 150, "16,6", id="basico-4x4a6"),
    pytest.param(Laterality.BILATERAL, Unit.REPETITIONS, 3, 3, 5, 120, "11,0", id="basico-3x3a5"),
    pytest.param(Laterality.UNILATERAL, Unit.REPETITIONS, 3, 8, 10, 60, "11,0", id="unilateral"),
    pytest.param(Laterality.BILATERAL, Unit.REPETITIONS, 3, 10, 12, 60, "9,4", id="acessorio"),
    pytest.param(Laterality.BILATERAL, Unit.SECONDS, 3, 20, 30, 30, "7,0", id="isometria"),
    pytest.param(Laterality.BILATERAL, Unit.REPETITIONS, 2, 12, 15, 30, "6,0", id="prevencao"),
]


@pytest.mark.parametrize(
    ("laterality", "unit", "sets", "range_min", "range_max", "rest", "literal"), COST_TABLE
)
def test_v9_cost_table_matches_the_estimator(
    laterality: Laterality,
    unit: Unit,
    sets: int,
    range_min: int,
    range_max: int,
    rest: int,
    literal: str,
) -> None:
    base = example_plan().days[0].exercises[0]
    exercise: ExercisePrescription = base.model_copy(
        update={
            "laterality": laterality,
            "unit": unit,
            "sets": sets,
            "range_min": range_min,
            "range_max": range_max,
            "rest_seconds": rest,
        }
    )
    minutes = exercise_seconds(exercise, PlanLimits()) / 60
    formatted = f"{minutes:.1f}".replace(".", ",")
    assert formatted == literal  # o esperado à mão bate com o estimador
    assert f"{formatted} min" in _v9()


def test_v9_sends_the_knowledge_v3(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    result = plan(perfil, catalogo, llm=spy, prompt_version="v9")
    assert result.prompt_version == "v9"
    system = _system(spy)
    assert "Planejador de mesociclo · v9" in system
    assert prompts.load("conhecimento_treino", "v3") in system
    assert "Base de conhecimento de treino · v2" not in system
