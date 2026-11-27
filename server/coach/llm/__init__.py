"""Camada de LLM do Coach: alias de tarefa, registro de chamadas e replay.

O código pede o alias da tarefa (``planner``, ``chat``, ``report``); nomes
de modelo vivem só em ``config/litellm.yaml``. Testes rodam com respostas
gravadas (``ReplayLlm``), sem rede e sem chave.
"""

from coach.llm.aliases import (
    AliasConfig,
    AliasNotFoundError,
    attempt_chain,
    load_aliases,
    resolve,
)
from coach.llm.client import LlmClient
from coach.llm.fixtures import (
    DEFAULT_FIXTURES_DIR,
    ENV_GRAVAR,
    FixtureNotFoundError,
    load_fixture,
    recording_enabled,
    save_fixture,
)
from coach.llm.records import LlmCallRecord, LlmCallRecorder, LlmResponse
from coach.llm.replay import ReplayLlm

__all__ = [
    "AliasConfig",
    "AliasNotFoundError",
    "DEFAULT_FIXTURES_DIR",
    "ENV_GRAVAR",
    "FixtureNotFoundError",
    "LlmCallRecord",
    "LlmCallRecorder",
    "LlmClient",
    "LlmResponse",
    "ReplayLlm",
    "attempt_chain",
    "load_aliases",
    "load_fixture",
    "recording_enabled",
    "resolve",
    "save_fixture",
]
