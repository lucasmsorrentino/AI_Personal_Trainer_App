"""Falha depois do fallback: quem chamou descobre qual foi o último modelo.

Quando todas as tentativas de uma chamada falham, o ``LlmClient`` reergue o
erro do transporte carregando o modelo real da última tentativa (a do
fallback) e o erro original — o caminho até quem chamou é a própria exceção
(T-056), sem expor estado interno do cliente.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from litellm.exceptions import (
    APIConnectionError,
    RateLimitError,
    ServiceUnavailableError,
    Timeout,
)

from coach.llm.client import LlmClient, LlmProviderError

_MENSAGENS = [{"role": "user", "content": "plano"}]


def _sempre_falha(erro: Exception) -> Callable[..., Any]:
    """Transporte que erra sempre com o mesmo erro do provedor."""

    def transporte(**kwargs: Any) -> Any:
        raise erro

    return transporte


def test_excecao_depois_do_fallback_traz_o_modelo_do_fallback() -> None:
    chamadas: list[dict[str, Any]] = []

    def transporte_fora_do_ar(**kwargs: Any) -> Any:
        chamadas.append(kwargs)
        raise RuntimeError("provedor fora do ar")

    client = LlmClient(transport=transporte_fora_do_ar)

    with pytest.raises(RuntimeError) as info:
        client.complete("planner", _MENSAGENS)

    # principal e reservas foram tentados, nessa ordem (T-188: Claude, GLM-5.4, Flash)
    assert [chamada["model"] for chamada in chamadas] == [
        "anthropic/claude-opus-5-5",
        "zai/glm-5.4",
        "zai/glm-5.3-flash",
    ]
    assert getattr(info.value, "model", None) == "zai/glm-5.3-flash"  # a última tentativa
    original = getattr(info.value, "original", None)
    assert isinstance(original, RuntimeError)  # carrega o erro original
    assert str(original) == "provedor fora do ar"
    assert info.value.__cause__ is original  # encadeada com from


def test_excecao_depois_do_fallback_mantem_o_tipo_original() -> None:
    """Guarda de compat: quem captura ``TimeoutError`` (o tipo levantado até
    aqui quando o transporte erra assim) continua funcionando."""
    client = LlmClient(transport=_sempre_falha(TimeoutError("demorou 300s")))

    with pytest.raises(TimeoutError):
        client.complete("planner", _MENSAGENS)


@pytest.mark.parametrize(
    "kind",
    [APIConnectionError, Timeout, RateLimitError, ServiceUnavailableError],
    ids=lambda kind: kind.__name__,
)
def test_erro_real_do_litellm_preserva_tipo_modelo_e_original(
    kind: type[Exception],
) -> None:
    """T-056, retorno 1: os erros reais do LiteLLM (construtores que exigem
    ``model`` e ``llm_provider``) não podem derrubar a montagem da exceção —
    ela continua capturável pelo tipo original e carrega modelo, erro original
    e encadeamento."""
    original = kind(message="provedor fora do ar", llm_provider="test", model="transport-model")
    client = LlmClient(transport=_sempre_falha(original))

    try:
        client.complete("planner", _MENSAGENS)
    except Exception as exc:  # a suíte roda sem rede: só a exceção do cliente sobe
        error = exc
    else:
        pytest.fail("a chamada deveria ter falhado com as duas tentativas no chão")

    assert isinstance(error, kind)  # quem capturava pelo tipo original continua capturando
    assert isinstance(error, LlmProviderError)  # …e pela exceção da camada de LLM
    assert error.model == "zai/glm-5.3-flash"  # a última tentativa
    assert error.original is original  # carrega o erro do transporte, não uma cópia
    assert error.__cause__ is original  # encadeada com from
    assert str(error).startswith(f"{kind.__name__}:")  # vai a log/traceback sem quebrar
    assert "LlmProviderError" in repr(error)
