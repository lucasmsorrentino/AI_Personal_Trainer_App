"""Contratos de dados da camada de LLM.

``LlmResponse`` é o que ``LlmClient.complete`` devolve; ``LlmCallRecord`` é
o registro de auditoria de cada chamada (sucesso ou erro), que a composição
(T-026) persiste na tabela ``llm_call``; ``LlmCallRecorder`` é o protocolo
simples de quem recebe cada registro.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel


class LlmResponse(BaseModel):
    """Resposta de uma tarefa de LLM, com as métricas da chamada.

    ``finish_reason`` é o da primeira escolha (formato OpenAI): ``"length"``
    significa que a resposta parou no limite de tokens antes de terminar —
    o chamador trata o texto como cortado. Sem o campo (resposta gravada
    antiga, transporte que não traz), fica ``None``: fim natural (``"stop"``).
    """

    text: str
    tokens_input: int
    tokens_output: int
    latency_s: float
    cost_usd: float | None = None
    model: str
    finish_reason: str | None = None


class LlmCallRecord(BaseModel):
    """Registro de uma chamada ao LLM, para a tabela ``llm_call``.

    ``ok=False`` cobre timeout, erro do provedor e limite; ``model`` é o
    modelo real da última tentativa (pode ser o do fallback).
    """

    alias: str
    model: str | None
    ok: bool
    error: str | None = None
    latency_s: float
    tokens_input: int = 0
    tokens_output: int = 0
    cost_usd: float | None = None
    text: str | None = None
    finished_at: datetime


class LlmCallRecorder(Protocol):
    """Protocolo de quem recebe cada ``LlmCallRecord``."""

    def __call__(self, record: LlmCallRecord) -> None: ...
