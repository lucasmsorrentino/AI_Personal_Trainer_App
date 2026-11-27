"""Restrição que só avisa (T-050): o campo ``bloqueia`` e o que dele chega ao LLM.

Padrão ``True``: quem já tem restrição no ``profile.yaml`` não muda de comportamento.
Com ``False``, a restrição é só atenção — região, nota e a flag seguem juntas ao
contexto da IA, sem nenhum dado pessoal.
"""

from collections.abc import Callable
from typing import Any

from coach.profile.llm_context import to_llm_context
from coach.profile.model import AthleteProfile, Restricao


def test_restricao_sem_flag_bloqueia_por_padrao() -> None:
    restricao = Restricao(regiao="ombro", nota="cirurgia em 2024")
    assert restricao.bloqueia is True


def test_restricao_que_so_avisa_carrega(perfil_dict: Callable[..., dict[str, Any]]) -> None:
    dados = perfil_dict(
        restricoes=[
            {"regiao": "ombro", "bloqueia": False, "nota": "dor por postura; fazer com cuidado"}
        ]
    )
    perfil = AthleteProfile.model_validate(dados)
    assert perfil.restricoes[0].bloqueia is False


def test_toda_restricao_chega_ao_contexto_com_regiao_nota_e_se_bloqueia(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    dados = perfil_dict(
        restricoes=[
            {"regiao": "ombro", "bloqueia": False, "nota": "dor por postura"},
            {"regiao": "joelho", "nota": "desconforto ao descer fundo"},  # padrão: bloqueia
        ]
    )
    contexto = to_llm_context(AthleteProfile.model_validate(dados))
    assert contexto["restricoes"] == [
        {"regiao": "ombro", "nota": "dor por postura", "bloqueia": False},
        {"regiao": "joelho", "nota": "desconforto ao descer fundo", "bloqueia": True},
    ]
