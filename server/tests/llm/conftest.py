"""Suíte da camada de LLM: roda sem rede (socket bloqueado) e sem gravar.

Regra da spec («Guia para agentes de código › Testes»: chamadas ao LLM com
respostas gravadas, sem rede e sem custo). O bloqueio também isolia a suíte
do ``COACH_LLM_GRAVAR`` do ambiente de quem roda os testes.
"""

from __future__ import annotations

import socket

import pytest

_ENV_GRAVAR = "COACH_LLM_GRAVAR"


@pytest.fixture(autouse=True)
def sem_rede_nem_gravacao(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bloqueia ``socket.socket`` e desliga o modo de gravação na suíte."""

    def socket_bloqueado(*args: object, **kwargs: object) -> socket.socket:
        raise RuntimeError("teste da camada de LLM tentou abrir socket; a suíte roda sem rede")

    monkeypatch.setattr(socket, "socket", socket_bloqueado)
    monkeypatch.delenv(_ENV_GRAVAR, raising=False)
