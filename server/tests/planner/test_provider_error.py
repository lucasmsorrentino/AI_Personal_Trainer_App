"""Planejador (T-023): falha do provedor mantém o plano anterior, registra a chamada e avisa.

O ``LlmClient`` já tenta o fallback do YAML antes de erguer; o planejador não insiste no
provedor que caiu, mas não perde o registro das chamadas anteriores.
"""

from collections.abc import Callable
from typing import Any

from litellm.exceptions import Timeout as LitellmTimeout

from coach.catalog import Catalog
from coach.domain.plan import example_plan
from coach.llm import LlmResponse
from coach.llm.client import LlmClient
from coach.planner.planner import plan
from coach.profile.model import AthleteProfile


class FailingAfter:
    """Serve ``ok_calls`` respostas gravadas de ``spy`` e depois erra como o provedor caído."""

    def __init__(self, spy: Any, ok_calls: int) -> None:
        self._spy = spy
        self._left = ok_calls
        self.calls = 0

    def complete(
        self,
        alias: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        self.calls += 1
        if self._left == 0:
            raise TimeoutError("o provedor não respondeu a tempo")
        self._left -= 1
        response: LlmResponse = self._spy.complete(alias, messages, schema)
        return response


def test_provider_error_keeps_previous_plan_and_records_the_failed_call(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    previous = example_plan()
    failing = FailingAfter(llm("viola_joelho_quadril"), ok_calls=1)
    result = plan(perfil, catalogo, previous, llm=failing)
    assert failing.calls == 2  # não insiste depois da falha
    assert result.ok is False
    assert result.plan is previous
    assert result.attempts == 2
    assert [record.ok for record in result.calls] == [True, False]
    failed = result.calls[1]
    assert failed.alias == "planner"
    assert failed.error is not None
    assert "TimeoutError" in failed.error
    assert [len(attempt) for attempt in result.violations] == [1, 0]
    assert result.warning is not None
    assert "plano anterior" in result.warning


def test_provider_error_record_carries_the_fallback_model(
    perfil: AthleteProfile, catalogo: Catalog
) -> None:
    """T-056: com principal e fallback no chão, o registro de falha guarda o modelo
    real da última tentativa (a do fallback) e o erro do transporte original."""
    models: list[str] = []

    def transport_down(**kwargs: Any) -> Any:
        models.append(kwargs["model"])
        raise RuntimeError("provedor fora do ar")

    client = LlmClient(transport=transport_down)
    result = plan(perfil, catalogo, None, llm=client)

    assert models == [  # principal e reservas tentados (T-188: Claude, GLM-5.4, Flash)
        "anthropic/claude-opus-5-5",
        "zai/glm-5.4",
        "zai/glm-5.3-flash",
    ]
    assert result.ok is False
    assert result.attempts == 1  # o laço para na primeira falha do provedor
    [failed] = result.calls  # um só registro por chamada
    assert failed.ok is False
    assert failed.alias == "planner"
    assert failed.model == "zai/glm-5.3-flash"  # a última tentativa: o fallback
    assert "RuntimeError" in (failed.error or "")
    assert "provedor fora do ar" in (failed.error or "")
    assert "(RuntimeError)" in (result.warning or "")  # tipo real do transporte


def test_provider_error_record_with_real_litellm_error(
    perfil: AthleteProfile, catalogo: Catalog
) -> None:
    """T-056, retorno 1: com exceção real do LiteLLM (``Timeout``, cujo construtor
    exige ``model`` e ``llm_provider``), a falha não vira erro de construtor — o
    registro traz o modelo do fallback, o erro do transporte original e é único."""
    original = LitellmTimeout(
        message="provedor fora do ar", llm_provider="test", model="transport-model"
    )
    models: list[str] = []

    def transport_down(**kwargs: Any) -> Any:
        models.append(kwargs["model"])
        raise original

    client = LlmClient(transport=transport_down)
    result = plan(perfil, catalogo, None, llm=client)

    assert models == [  # principal e reservas tentados (T-188: Claude, GLM-5.4, Flash)
        "anthropic/claude-opus-5-5",
        "zai/glm-5.4",
        "zai/glm-5.3-flash",
    ]
    assert result.ok is False
    assert result.attempts == 1  # o laço para na primeira falha do provedor
    [failed] = result.calls  # um só registro por chamada
    assert failed.ok is False
    assert failed.alias == "planner"
    assert failed.model == "zai/glm-5.3-flash"  # a última tentativa: o fallback
    assert (failed.error or "").startswith("Timeout:")  # o erro do transporte original…
    assert "provedor fora do ar" in (failed.error or "")  # …não um erro de construtor
    assert "(Timeout)" in (result.warning or "")  # aviso com o tipo real do transporte
