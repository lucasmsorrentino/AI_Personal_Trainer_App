"""A suíte de tests/llm/ passa com o socket bloqueado: sem rede e sem custo.

O bloqueio em si é a guarda do ``conftest.py`` (autouse em toda a suíte);
aqui se prova que ele morde e que o caminho feliz do cliente roda sob ele.
"""

from __future__ import annotations

import socket
from types import SimpleNamespace
from typing import Any

import pytest

from coach.llm.client import LlmClient


def test_suite_blocks_sockets() -> None:
    with pytest.raises(RuntimeError, match="socket"):
        socket.socket()


def test_client_answers_with_blocked_socket() -> None:
    def transporte(**kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="relatório pronto"))],
            usage=SimpleNamespace(prompt_tokens=3, completion_tokens=7),
        )

    client = LlmClient(transport=transporte)

    resposta = client.complete("report", [{"role": "user", "content": "relatório"}])

    assert resposta.text == "relatório pronto"
    assert resposta.model == "zai/glm-5.3"
