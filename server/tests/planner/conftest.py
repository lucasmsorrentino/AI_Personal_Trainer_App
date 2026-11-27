"""Suíte do planejador (T-023): sem rede, com respostas gravadas em ``tests/planner/respostas/``.

O perfil de teste é o que faz o plano de exemplo do domínio cumprir as 3 camadas com o
``catalog_mini.yaml``: segunda, quarta e sexta, 70 minutos por sessão, o equipamento que o
exemplo usa e nenhuma restrição.
"""

from __future__ import annotations

import socket
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from coach.catalog import Catalog, load_catalog
from coach.llm import LlmResponse, ReplayLlm
from coach.profile.model import AthleteProfile

REPO = Path(__file__).resolve().parents[2]
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"
RESPOSTAS = Path(__file__).resolve().parent / "respostas"

PERFIL_BASE: dict[str, Any] = {
    "idade": 41,
    "altura_cm": 183,
    "experiencia": "intermediario",
    "objetivos": {"forca_geral": 5, "equilibrio": 4, "recomposicao_corporal": 2},
    "treinos_por_semana": 3,
    "minutos_por_sessao": 70,
    "equipamentos": [
        "barra",
        "anilhas",
        "rack",
        "banco",
        "halteres",
        "kettlebell",
        "barra_fixa",
        "elastico",
        "polia",
    ],
    "incremento_anilha_kg": 1.25,
    "incremento_halter_kg": 2.0,
}


class SpyLlm:
    """``ReplayLlm`` que guarda as mensagens e o schema de cada chamada."""

    def __init__(self, *nomes: str) -> None:
        self._replay = ReplayLlm(*nomes, fixtures=RESPOSTAS)
        self.calls: list[dict[str, Any]] = []

    def complete(
        self,
        alias: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        self.calls.append({"alias": alias, "messages": messages, "schema": schema})
        return self._replay.complete(alias, messages, schema)

    def texts(self, call: int) -> str:
        """Todo o texto enviado na chamada ``call`` (0 = primeira)."""
        assert call < len(self.calls), f"o LLM recebeu {len(self.calls)} chamada(s), não {call + 1}"
        return "\n".join(message["content"] for message in self.calls[call]["messages"])


@pytest.fixture(autouse=True)
def sem_rede_nem_gravacao(monkeypatch: pytest.MonkeyPatch) -> None:
    """O planejador nunca abre socket nos testes e nunca grava fixture."""

    def socket_bloqueado(*args: object, **kwargs: object) -> socket.socket:
        raise RuntimeError("teste do planejador tentou abrir socket; a suíte roda sem rede")

    monkeypatch.setattr(socket, "socket", socket_bloqueado)
    monkeypatch.delenv("COACH_LLM_GRAVAR", raising=False)


@pytest.fixture
def perfil() -> AthleteProfile:
    """Perfil completo com o qual o plano de exemplo passa nas 3 camadas."""
    return AthleteProfile.model_validate(PERFIL_BASE)


@pytest.fixture
def perfil_dict() -> Callable[..., dict[str, Any]]:
    """O dict do perfil de teste; ``remover`` tira campos e kwargs substituem valores."""

    def montar(remover: tuple[str, ...] = (), **substituir: Any) -> dict[str, Any]:
        dados = dict(PERFIL_BASE)
        for campo in remover:
            dados.pop(campo, None)
        dados.update(substituir)
        return dados

    return montar


@pytest.fixture
def catalogo() -> Catalog:
    return load_catalog(CATALOG_MINI)


@pytest.fixture
def llm() -> Callable[..., SpyLlm]:
    """Fábrica do cliente gravado: um nome de resposta por chamada, em ordem."""
    return SpyLlm
