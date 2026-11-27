"""Fábrica do perfil completo usado pelos testes do T-015."""

from collections.abc import Callable
from typing import Any

import pytest

_BASE: dict[str, Any] = {
    "idade": 37,
    "altura_cm": 178,
    "experiencia": "intermediario",
    "objetivos": {"forca_geral": 5, "equilibrio": 4, "recomposicao_corporal": 2},
    "treinos_por_semana": 3,
    "minutos_por_sessao": 60,
    "equipamentos": ["barra", "anilhas", "rack", "banco", "halteres"],
    "incremento_anilha_kg": 1.25,
    "incremento_halter_kg": 2.0,
    "restricoes": [{"regiao": "ombro", "nota": "cirurgia em 2024; evitar abrir acima da cabeça"}],
    "exercicios_excluidos": ["6b0f3b47-2f9f-4a2e-8f0e-0c9f6a1b3d21"],
}


@pytest.fixture
def perfil_dict() -> Callable[..., dict[str, Any]]:
    """Monta o dict do perfil completo; ``remover`` tira campos e kwargs substituem valores."""

    def montar(remover: tuple[str, ...] = (), **substituir: Any) -> dict[str, Any]:
        dados = dict(_BASE)
        for campo in remover:
            dados.pop(campo, None)
        dados.update(substituir)
        return dados

    return montar
