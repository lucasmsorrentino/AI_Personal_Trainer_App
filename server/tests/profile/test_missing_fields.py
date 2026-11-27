"""Completude do perfil: o que falta para o primeiro plano (RF-14)."""

from collections.abc import Callable
from typing import Any

from coach.profile.model import AthleteProfile, missing_fields

CAMPOS_PARA_O_PRIMEIRO_PLANO = (
    "idade",
    "altura_cm",
    "experiencia",
    "objetivos",
    "minutos_por_sessao",
    "equipamentos",
    "incremento_anilha_kg",
    "incremento_halter_kg",
)


def test_sem_treinos_por_semana_vale_o_padrao_da_spec_e_o_perfil_segue_completo(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    """A spec dá o padrão inicial de 3 treinos por semana: a falta dele não trava o plano."""
    perfil = AthleteProfile.model_validate(perfil_dict(remover=("treinos_por_semana",)))
    assert perfil.treinos_por_semana == 3
    assert "treinos_por_semana" not in missing_fields(perfil)


def test_sem_equipamentos_o_perfil_fica_incompleto(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    perfil = AthleteProfile.model_validate(perfil_dict(remover=("equipamentos",)))
    assert "equipamentos" in missing_fields(perfil)


def test_perfil_vazio_carrega_e_lista_todo_obrigatorio() -> None:
    perfil = AthleteProfile()
    faltando = missing_fields(perfil)
    for campo in CAMPOS_PARA_O_PRIMEIRO_PLANO:
        assert campo in faltando


def test_perfil_completo_nao_falta_nada(perfil_dict: Callable[..., dict[str, Any]]) -> None:
    assert missing_fields(AthleteProfile.model_validate(perfil_dict())) == ()


def test_restricao_e_excluidos_sao_opcionais(perfil_dict: Callable[..., dict[str, Any]]) -> None:
    perfil = AthleteProfile.model_validate(
        perfil_dict(remover=("restricoes", "exercicios_excluidos"))
    )
    assert missing_fields(perfil) == ()


def test_filosofia_e_prioridade_nao_contam_como_falta(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    """RF-19: os dois textos são opcionais; com ou sem eles, nada falta a mais."""
    sem_os_textos = AthleteProfile.model_validate(perfil_dict())
    com_os_textos = AthleteProfile.model_validate(
        perfil_dict(filosofia="força para a vida toda", prioridade_atual="rotina")
    )
    assert missing_fields(sem_os_textos) == ()
    assert missing_fields(com_os_textos) == ()
