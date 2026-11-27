"""Contexto mínimo para o LLM: faixa etária e nada que identifique (RF-14; spec § Privacidade)."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from coach.profile.llm_context import faixa_etaria, to_llm_context
from coach.profile.loader import load_profile
from coach.profile.model import AthleteProfile

CHAVES_DO_CONTEXTO = {
    "faixa_etaria",
    "experiencia",
    "objetivos",
    "treinos_por_semana",
    "minutos_por_sessao",
    "equipamentos",
    "restricoes",
    "enfase",
}


def test_o_contexto_so_tem_as_chaves_permitidas(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    perfil = AthleteProfile.model_validate(
        perfil_dict(
            balance_thresholds={"max_knee_hip_imbalance": 0.1},
            plan_limits={"strength_sets_max": 4},
        )
    )
    contexto = to_llm_context(perfil)
    assert set(contexto) == CHAVES_DO_CONTEXTO
    texto = json.dumps(contexto, ensure_ascii=False, default=str)
    assert "max_knee_hip_imbalance" not in texto
    assert "strength_sets_max" not in texto


def test_identificadores_do_yaml_nunca_saem_no_contexto(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    dados = perfil_dict()
    dados["nome"] = "Lucas Mascarenhas"
    dados["email"] = "lucas@exemplo.com"
    dados["data_nascimento"] = "01/04/1989"
    arquivo = tmp_path / "profile.yaml"
    arquivo.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")

    perfil = load_profile(arquivo)
    contexto = to_llm_context(perfil)

    texto = json.dumps(contexto, ensure_ascii=False, default=str)
    for particular in ("Lucas Mascarenhas", "lucas@exemplo.com", "01/04/1989"):
        assert particular not in texto
    assert not hasattr(perfil, "nome")


def test_a_idade_vira_faixa_etaria(perfil_dict: Callable[..., dict[str, Any]]) -> None:
    contexto = to_llm_context(AthleteProfile.model_validate(perfil_dict(idade=37)))
    assert contexto["faixa_etaria"] == "35–44"
    assert "idade" not in contexto


@pytest.mark.parametrize(
    ("idade", "faixa"),
    [
        (13, "13–17"),
        (17, "13–17"),
        (18, "18–24"),
        (24, "18–24"),
        (25, "25–34"),
        (34, "25–34"),
        (35, "35–44"),
        (44, "35–44"),
        (45, "45–54"),
        (54, "45–54"),
        (55, "55–64"),
        (64, "55–64"),
        (65, "65+"),
        (83, "65+"),
    ],
)
def test_faixa_etaria_por_idade(idade: int, faixa: str) -> None:
    assert faixa_etaria(idade) == faixa


def test_idade_abaixo_do_piso_levanta_value_error_com_a_idade_na_mensagem() -> None:
    with pytest.raises(ValueError, match=r"\b12\b"):
        faixa_etaria(12)


def test_o_resto_do_perfil_chega_inteiro(perfil_dict: Callable[..., dict[str, Any]]) -> None:
    contexto = to_llm_context(AthleteProfile.model_validate(perfil_dict()))
    assert contexto["experiencia"] == "intermediario"
    assert contexto["objetivos"] == {"forca_geral": 5, "equilibrio": 4, "recomposicao_corporal": 2}
    assert contexto["treinos_por_semana"] == 3
    assert contexto["minutos_por_sessao"] == 60
    assert contexto["equipamentos"] == ["barra", "anilhas", "rack", "banco", "halteres"]
    assert contexto["restricoes"] == [
        {
            "regiao": "ombro",
            "nota": "cirurgia em 2024; evitar abrir acima da cabeça",
            "bloqueia": True,  # padrão: quem já tem restrição continua bloqueando (T-050)
        }
    ]


def test_the_planner_context_carries_the_emphasis(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    # T-189: a ênfase vai ao planejador; não é dado pessoal
    contexto = to_llm_context(AthleteProfile.model_validate(perfil_dict(enfase="pernas")))
    assert contexto["enfase"] == "pernas"


def test_the_planner_context_carries_the_default_emphasis(
    perfil_dict: Callable[..., dict[str, Any]],
) -> None:
    contexto = to_llm_context(AthleteProfile.model_validate(perfil_dict()))
    assert contexto["enfase"] == "equilibrado"
