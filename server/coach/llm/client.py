"""Cliente de LLM: alias de tarefa, registro de cada chamada e fallback.

``LlmClient.complete`` pede o alias da tarefa — ``planner``, ``chat``,
``report`` — e nunca o nome do modelo (eles vivem só no YAML do LiteLLM).
Toda chamada, com sucesso ou erro, gera um ``LlmCallRecord`` entregue ao
``recorder`` injetado; gravar no banco é papel da composição (T-026). Com
``schema``, a saída estruturada viaja como ``response_format`` estrito no
``extra_body`` — o modo medido como mais confiável no spike T-010 — ou como
``output_config.format`` com só ``type`` e ``schema``, o modo da API da
Anthropic (T-136): essa API também recusa restrição numérica, de tamanho de
texto e ``maxItems`` no schema, então o cliente as tira (numa cópia) e
escreve cada uma na ``description`` do campo, como os SDKs oficiais do
provedor (T-185); as restrições originais seguem valendo no validador do
Coach, que confere a resposta.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, cast
from zoneinfo import ZoneInfo

from coach.llm.aliases import AliasConfig, attempt_chain, load_aliases
from coach.llm.fixtures import recording_enabled, save_fixture
from coach.llm.records import LlmCallRecord, LlmCallRecorder, LlmResponse

_TIMEZONE = ZoneInfo("America/Sao_Paulo")

#: Restrições que a saída estruturada da API da Anthropic recusa no schema
#: (documentação «Structured outputs», lida em 23/11/2026, T-185). A resposta
#: continua validada pelo validador do Coach, que confere as restrições
#: originais: aqui elas só saem do payload, escritas na ``description``.
_REFUSED_CONSTRAINTS = frozenset(
    {
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "minLength",
        "maxLength",
        "maxItems",
    }
)

#: Transporte de chamada (o padrão é o ``completion`` do LiteLLM).
Transport = Callable[..., Any]


class LlmProviderError(Exception):
    """Todas as tentativas de uma chamada (fallback incluído) falharam.

    Carrega ``model``, o modelo real da última tentativa, e ``original``, o
    erro do transporte que a derrubou. A classe concreta também herda do tipo
    do erro original, então quem captura ``TimeoutError`` & cia. — o tipo que
    o cliente levantava antes — continua funcionando. A inicialização nunca
    delega ao construtor do tipo original (as exceções do LiteLLM, por
    exemplo, exigem ``model`` e ``llm_provider`` posicionais); da hierarquia
    de terceiro interessa só a captura.
    """

    model: str
    original: Exception

    def __init__(self, message: str, *, model: str, original: Exception) -> None:
        # ``Exception.__init__`` direto: ``super()`` cairia no construtor do
        # tipo original quando a classe concreta é uma subclasse dinâmica.
        Exception.__init__(self, message)
        self.model = model
        self.original = original


_WRAPPED: dict[type[Exception], type[LlmProviderError]] = {}


def _provider_error(model: str, original: Exception) -> LlmProviderError:
    """Envolve o erro final preservando o tipo original na hierarquia.

    A instância é montada aqui — ``cls.__new__(cls)`` sem argumentos e o
    ``__init__`` de ``LlmProviderError`` — sem passar pelos construtores do
    tipo original, cuja assinatura não nos pertence (as do LiteLLM pedem
    ``model`` e ``llm_provider``). O ``__str__``/``__repr__`` de terceiro
    também fica de fora: podem ler atributos que só o construtor deles define
    (o ``self.message`` do LiteLLM), e ``BaseException`` lê ``args``, que o
    nosso ``__init__`` preenche. Da hierarquia de terceiro interessa só a
    captura; a classe é criada uma vez por tipo e reusada.
    """
    base = type(original)
    cls = _WRAPPED.get(base)
    if cls is None:
        make_class = cast("Callable[..., type[LlmProviderError]]", type(base))
        cls = make_class(
            f"LlmProviderError_{base.__name__}",
            (LlmProviderError, base),
            {"__str__": BaseException.__str__, "__repr__": BaseException.__repr__},
        )
        _WRAPPED[base] = cls
    error = cls.__new__(cls)
    LlmProviderError.__init__(
        error, f"{base.__name__}: {original}", model=model, original=original
    )
    return error

def _text(raw: Any) -> str:
    """Extrai o texto da primeira escolha da resposta (formato OpenAI)."""
    content = raw.choices[0].message.content
    if isinstance(content, str):
        return content
    return str(content) if content else ""


def _finish_reason(raw: Any) -> str | None:
    """Extrai o ``finish_reason`` da primeira escolha; sem o atributo, ``None``.

    ``"length"`` marca resposta cortada no limite de tokens (T-072); o transporte
    padrão (LiteLLM, formato OpenAI) sempre traz, mas respostas gravadas antigas
    e transportes de teste podem não trazer.
    """
    reason = getattr(raw.choices[0], "finish_reason", None)
    return reason if isinstance(reason, str) else None


def _tokens(raw: Any) -> tuple[int, int]:
    """Extrai (entrada, saída) do uso da resposta; sem uso, (0, 0)."""
    usage = getattr(raw, "usage", None)
    prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", 0) or 0)
    return prompt, completion


def _strip_refused_constraints(node: Any) -> Any:
    """Remove as restrições que a API recusa, num nó de schema qualquer.

    Reconstrói o nó (nada é mutado): as chaves recusadas saem e cada uma vai
    para a ``description`` do mesmo nó, depois do texto que já estava lá — o
    mesmo recurso dos SDKs oficiais do provedor. ``minItems`` só é recusado
    acima de 1, e fica quando é 0 ou 1.
    """
    if isinstance(node, dict):
        stripped = {
            key: value
            for key, value in node.items()
            if key in _REFUSED_CONSTRAINTS or (key == "minItems" and value > 1)
        }
        kept = {
            key: _strip_refused_constraints(value)
            for key, value in node.items()
            if key not in stripped
        }
        if stripped:
            text = json.dumps(stripped, ensure_ascii=False)
            kept["description"] = (
                f"{kept['description']} {text}" if "description" in kept else text
            )
        return kept
    if isinstance(node, list):
        return [_strip_refused_constraints(item) for item in node]
    return node


def _schema_for_output_config(schema: dict[str, Any]) -> dict[str, Any]:
    """O schema como a saída estruturada da Anthropic aceita, numa cópia.

    T-185: a API recusa ``minimum``/``maximum`` & cia. no schema (400
    ``invalid_request_error``, sem gastar token) e aceita o schema do plano
    com essas chaves escritas na ``description`` de cada campo. O schema do
    chamador não muda — quem confere as restrições é o validador do Coach.
    """
    return cast("dict[str, Any]", _strip_refused_constraints(schema))


class LlmClient:
    """Cliente das tarefas de LLM, com registro de cada chamada e fallback."""

    def __init__(
        self,
        config_path: Path | str = "config/litellm.yaml",
        *,
        recorder: LlmCallRecorder | None = None,
        transport: Transport | None = None,
        fixtures_dir: Path | None = None,
        timeout_s: float = 300.0,
        max_retries: int = 0,
    ) -> None:
        self._aliases = load_aliases(config_path)
        self._recorder = recorder
        self._transport = transport
        self._fixtures_dir = fixtures_dir
        self._timeout_s = timeout_s
        self._max_retries = max_retries

    def complete(
        self,
        alias: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        """Chama o modelo do alias e devolve texto, tokens, latência e custo.

        Com ``schema``, pede saída estruturada estrita. Erros do transporte
        (timeout, erro do provedor, limite) tentam o fallback e, se todos
        falharem, são registrados e reerguidos como ``LlmProviderError``, que
        carrega o modelo real da última tentativa e o erro original. O
        ``recorder`` é chamado uma vez por chamada; alias desconhecido é erro
        de programação e não gera registro.
        """
        start = time.perf_counter()
        last_model: str | None = None
        last_error: Exception | None = None
        for config in attempt_chain(self._aliases, alias):
            last_model = config.model
            try:
                raw = self._call_transport(config, messages, schema)
            except Exception as exc:
                last_error = exc
                continue
            return self._succeed(alias, config, raw, start)
        assert last_error is not None and last_model is not None, "cadeia de tentativas vazia"
        self._record(
            alias=alias,
            model=last_model,
            ok=False,
            error=f"{type(last_error).__name__}: {last_error}",
            latency=time.perf_counter() - start,
            tokens_input=0,
            tokens_output=0,
            cost=None,
            text=None,
        )
        raise _provider_error(last_model, last_error) from last_error

    def _succeed(self, alias: str, config: AliasConfig, raw: Any, start: float) -> LlmResponse:
        """Monta a resposta e o registro de uma tentativa bem-sucedida."""
        tokens_input, tokens_output = _tokens(raw)
        latency = time.perf_counter() - start
        cost = config.reference_cost(tokens_input, tokens_output)
        response = LlmResponse(
            text=_text(raw),
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            latency_s=latency,
            cost_usd=cost,
            model=config.model,
            finish_reason=_finish_reason(raw),
        )
        self._record(
            alias=alias,
            model=config.model,
            ok=True,
            error=None,
            latency=latency,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            cost=cost,
            text=response.text,
        )
        if recording_enabled():
            save_fixture(self._fixtures_dir, alias, response)
        return response

    def _call_transport(
        self,
        config: AliasConfig,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None,
    ) -> Any:
        """Monta os argumentos e chama o transporte (LiteLLM por padrão)."""
        kwargs: dict[str, Any] = {
            "model": config.model,
            "messages": messages,
            "api_base": config.api_base,
            "api_key": os.environ.get(config.api_key_env),
            "timeout": self._timeout_s,
            "max_retries": self._max_retries,
            **self._transport_extra_params(config),
        }
        if schema is not None:
            if config.structured_output == "output_config":
                # Saída estruturada como a API da Anthropic pede no LiteLLM
                # (T-136): o format só tem type e schema — strict é de
                # definição de ferramenta e a API recusa (T-185) — e o schema
                # sai sem as restrições que ela recusa.
                kwargs["output_config"] = {
                    "format": {
                        "type": "json_schema",
                        "schema": _schema_for_output_config(schema),
                    }
                }
            else:
                kwargs["extra_body"] = {
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": config.name,
                            "schema": schema,
                            "strict": True,
                        },
                    }
                }
        transport = self._transport
        if transport is None:
            import litellm  # import tardio: pesado, e só a chamada real precisa

            transport = litellm.completion
        return transport(**kwargs)

    @staticmethod
    def _transport_extra_params(config: AliasConfig) -> dict[str, Any]:
        """``extra_params`` que chegam ao transporte neste modo de saída.

        No modo ``output_config`` (API da Anthropic, T-136), ``thinking`` com
        ``type: disabled`` é recusado com 400 — o raciocínio desses modelos não
        desliga — e o cliente não manda o parâmetro, mesmo que um YAML errado o
        declare.
        """
        params = dict(config.extra_params)
        thinking = params.get("thinking")
        if config.structured_output == "output_config" and (
            isinstance(thinking, dict) and thinking.get("type") == "disabled"
        ):
            del params["thinking"]
        return params

    def _record(
        self,
        *,
        alias: str,
        model: str | None,
        ok: bool,
        error: str | None,
        latency: float,
        tokens_input: int,
        tokens_output: int,
        cost: float | None,
        text: str | None,
    ) -> None:
        """Entrega um ``LlmCallRecord`` ao recorder injetado, se houver."""
        if self._recorder is None:
            return
        record = LlmCallRecord(
            alias=alias,
            model=model,
            ok=ok,
            error=error,
            latency_s=latency,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            cost_usd=cost,
            text=text,
            finished_at=datetime.now(_TIMEZONE),
        )
        self._recorder(record)
