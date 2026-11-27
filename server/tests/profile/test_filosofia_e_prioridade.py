"""Filosofia de treino e prioridade da fase: opcionais, limpas e lidas pela IA (RF-19).

Nenhuma regra em código depende dos dois textos: eles existem para o contexto
do LLM, que os recebe como escritos — sem nome, contato ou outro dado que
identifique (spec § Privacidade).
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from coach.profile.llm_context import to_llm_context
from coach.profile.loader import ProfileLoadError, load_profile
from coach.profile.model import AthleteProfile, missing_fields

FILOSOFIA = "força, mobilidade e equilíbrio para a vida toda"
PRIORIDADE = "voltar à rotina depois de uma pausa"


def test_aceita_filosofia_e_prioridade_da_fase(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    perfil = AthleteProfile.model_validate(
        perfil_dict(filosofia=FILOSOFIA, prioridade_atual=PRIORIDADE)
    )
    assert perfil.filosofia == FILOSOFIA
    assert perfil.prioridade_atual == PRIORIDADE


def test_tira_espacos_das_pontas(perfil_dict: Callable[..., dict[str, Any]]) -> None:
    perfil = AthleteProfile.model_validate(
        perfil_dict(filosofia=f"  {FILOSOFIA}  ", prioridade_atual=f"\t{PRIORIDADE}\n")
    )
    assert perfil.filosofia == FILOSOFIA
    assert perfil.prioridade_atual == PRIORIDADE


@pytest.mark.parametrize("campo", ["filosofia", "prioridade_atual"])
def test_vazio_ou_so_espacos_vira_none(
    perfil_dict: Callable[..., dict[str, Any]], campo: str
) -> None:
    for valor in ("", "   ", "\t\n"):
        perfil = AthleteProfile.model_validate(perfil_dict(**{campo: valor}))
        assert getattr(perfil, campo) is None


@pytest.mark.parametrize("campo", ["filosofia", "prioridade_atual"])
def test_acima_de_500_caracteres_e_recusado_com_o_campo_na_mensagem(
    perfil_dict: Callable[..., dict[str, Any]], campo: str
) -> None:
    with pytest.raises(ValidationError, match=campo):
        AthleteProfile.model_validate(perfil_dict(**{campo: "a" * 501}))


@pytest.mark.parametrize("campo", ["filosofia", "prioridade_atual"])
def test_500_caracteres_exatos_passam(
    perfil_dict: Callable[..., dict[str, Any]], campo: str
) -> None:
    texto = "a" * 500
    perfil = AthleteProfile.model_validate(perfil_dict(**{campo: texto}))
    assert getattr(perfil, campo) == texto


def test_perfil_com_os_dois_continua_completo(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    """RF-14 + RF-19: preencher os textos livres não abre falta nenhuma."""
    perfil = AthleteProfile.model_validate(
        perfil_dict(filosofia=FILOSOFIA, prioridade_atual=PRIORIDADE)
    )
    assert missing_fields(perfil) == ()


def test_o_contexto_leva_os_dois_textos_quando_existem(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    contexto = to_llm_context(
        AthleteProfile.model_validate(
            perfil_dict(filosofia=FILOSOFIA, prioridade_atual=PRIORIDADE)
        )
    )
    assert contexto.get("filosofia") == FILOSOFIA
    assert contexto.get("prioridade_atual") == PRIORIDADE


def test_o_contexto_nao_leva_as_chaves_quando_o_campo_e_none(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    contexto = to_llm_context(AthleteProfile.model_validate(perfil_dict()))
    assert "filosofia" not in contexto
    assert "prioridade_atual" not in contexto


def test_yaml_com_texto_acima_de_500_diz_o_campo_no_erro_de_carga(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    dados = perfil_dict(filosofia="a" * 501)
    arquivo = tmp_path / "profile.yaml"
    arquivo.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")

    with pytest.raises(ProfileLoadError, match="filosofia"):
        load_profile(arquivo)
