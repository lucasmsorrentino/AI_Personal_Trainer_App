"""Cliente (T-072): o ``finish_reason`` da primeira escolha chega ao ``LlmResponse``.

Quando a resposta para no limite de tokens (``finish_reason == "length"``), quem
chama precisa saber: o JSON cortado não é um erro de vírgula. Transporte que não
traz o atributo deixa o campo ``None`` — respostas gravadas antigas seguem valendo.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from coach.llm.client import LlmClient
from coach.llm.records import LlmResponse

_MESSAGES = [{"role": "user", "content": "plano"}]

_ABSENT = object()


def fake_response(finish_reason: str | object = _ABSENT) -> SimpleNamespace:
    """Resposta no formato OpenAI; o atributo só existe quando o transporte traz."""
    choice = SimpleNamespace(message=SimpleNamespace(content="resposta do modelo"))
    if finish_reason is not _ABSENT:
        choice.finish_reason = finish_reason  # type: ignore[assignment]
    return SimpleNamespace(
        choices=[choice],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
    )


def client_for(finish_reason: str | object) -> tuple[LlmClient, list[dict[str, Any]]]:
    """Cliente com transporte falso que devolve o ``finish_reason`` pedido."""
    calls: list[dict[str, Any]] = []

    def transport(**kwargs: Any) -> SimpleNamespace:
        calls.append(kwargs)
        return fake_response(finish_reason)

    return LlmClient(transport=transport), calls


def test_length_finish_reason_reaches_response_field() -> None:
    client, _ = client_for("length")

    response = client.complete("planner", _MESSAGES)

    assert isinstance(response, LlmResponse)
    assert getattr(response, "finish_reason", None) == "length"


def test_stop_finish_reason_reaches_response_field() -> None:
    client, _ = client_for("stop")

    response = client.complete("planner", _MESSAGES)

    assert getattr(response, "finish_reason", None) == "stop"


def test_transport_without_the_attribute_leaves_finish_reason_none() -> None:
    client, _ = client_for(_ABSENT)

    response = client.complete("planner", _MESSAGES)

    assert getattr(response, "finish_reason", None) is None
