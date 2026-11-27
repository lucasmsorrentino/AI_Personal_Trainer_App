"""Treinos por semana no perfil (spec § Estrutura do mesociclo, rev. 45).

O plano é uma sequência de treinos, sem dia da semana: o perfil diz quantos treinos por semana a
pessoa espera fazer, só para estimar o calendário. O perfil antigo, com a lista ``dias``, ainda
carrega: a contagem dos dias vira os treinos por semana. Sem nenhum dos dois, vale o padrão da
spec, 3 por semana (decisão do arquiteto, 23/11/2026).
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from coach.profile.llm_context import to_llm_context
from coach.profile.loader import ProfileLoadError, load_profile
from coach.profile.model import missing_fields


def _gravar(tmp_path: Path, dados: dict[str, Any]) -> Path:
    arquivo = tmp_path / "profile.yaml"
    arquivo.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    return arquivo


def test_an_old_profile_with_weekdays_still_loads(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    dados = perfil_dict(
        remover=("treinos_por_semana",), dias=["segunda", "terca", "quarta", "quinta", "sexta"]
    )
    perfil = load_profile(_gravar(tmp_path, dados))
    assert perfil.treinos_por_semana == 5
    assert missing_fields(perfil) == ()


def test_the_profile_says_the_workouts_per_week(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    dados = perfil_dict(remover=("dias",), treinos_por_semana=4)
    perfil = load_profile(_gravar(tmp_path, dados))
    assert perfil.treinos_por_semana == 4
    assert missing_fields(perfil) == ()


@pytest.mark.parametrize("dias", [None, []], ids=["sem-dias", "dias-vazio"])
def test_without_workouts_per_week_the_profile_takes_the_spec_default_of_three(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]], dias: list[str] | None
) -> None:
    dados = perfil_dict(remover=("dias", "treinos_por_semana"))
    if dias is not None:
        dados["dias"] = dias
    perfil = load_profile(_gravar(tmp_path, dados))
    assert perfil.treinos_por_semana == 3
    assert missing_fields(perfil) == ()
    assert to_llm_context(perfil).get("treinos_por_semana") == 3


@pytest.mark.parametrize("treinos", [0, 8])
def test_workouts_per_week_goes_from_one_to_seven(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]], treinos: int
) -> None:
    dados = perfil_dict(remover=("dias",), treinos_por_semana=treinos)
    with pytest.raises(ProfileLoadError, match="treinos_por_semana"):
        load_profile(_gravar(tmp_path, dados))


def test_the_llm_sees_the_workouts_per_week_and_no_weekday(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    dados = perfil_dict(remover=("dias",), treinos_por_semana=5)
    contexto = to_llm_context(load_profile(_gravar(tmp_path, dados)))
    assert contexto.get("treinos_por_semana") == 5
    assert "dias_por_semana" not in contexto
