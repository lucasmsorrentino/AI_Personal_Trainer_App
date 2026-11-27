"""Alias de tarefa → modelo, lido do YAML do LiteLLM.

Nomes de modelo vivem só em ``config/litellm.yaml``: o código pede o alias
da tarefa (``planner``, ``chat``, ``report``) e recebe o modelo, o endpoint
e a referência da chave. A chave nunca fica no arquivo: cada entrada traz
``os.environ/<NOME>`` e o cliente lê a variável na hora da chamada.
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

_ENV_PREFIX = "os.environ/"
# litellm_params tratados pelo cliente; o resto vai direto ao transporte.
_CLIENT_FIELDS = {
    "model",
    "api_base",
    "api_key",
    "input_cost_per_token",
    "output_cost_per_token",
    "structured_output",
}
#: Modos de saída estruturada que o cliente conhece (T-136). O provedor fica no
#: YAML, não no código: ``response_format`` (padrão, medido no spike T-010 para
#: a Z.ai) manda o schema estrito em ``extra_body.response_format``;
#: ``output_config`` manda em ``output_config.format``, como pede a API da
#: Anthropic no LiteLLM, e nunca manda ``thinking: disabled``, que ela recusa.
STRUCTURED_OUTPUT_MODES = ("response_format", "output_config")


class AliasNotFoundError(ValueError):
    """Alias de tarefa que não está no YAML do LiteLLM."""


class AliasConfig(BaseModel):
    """Um alias de tarefa do ``config/litellm.yaml``."""

    name: str
    model: str
    api_base: str
    api_key_env: str
    fallbacks: list[str] = Field(default_factory=list)
    extra_params: dict[str, Any] = Field(default_factory=dict)
    input_cost_per_token: float | None = None
    output_cost_per_token: float | None = None
    structured_output: str = "response_format"

    def reference_cost(self, tokens_input: int, tokens_output: int) -> float | None:
        """Custo de referência em USD, ou ``None`` sem preço no YAML."""
        if self.input_cost_per_token is None or self.output_cost_per_token is None:
            return None
        return tokens_input * self.input_cost_per_token + tokens_output * self.output_cost_per_token


def load_aliases(path: Path | str = "config/litellm.yaml") -> dict[str, AliasConfig]:
    """Lê o ``model_list`` do YAML e devolve alias → configuração."""
    raw: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("model_list"), list):
        raise ValueError(f"{path}: config do LiteLLM sem model_list válido")
    aliases: dict[str, AliasConfig] = {}
    for index, item in enumerate(raw["model_list"]):
        config = _entry(item, index, path)
        aliases[config.name] = config
    for config in aliases.values():
        for fallback in config.fallbacks:
            if fallback not in aliases:
                msg = f"{path}: fallback {fallback!r} de {config.name!r} não está no model_list"
                raise ValueError(msg)
    return aliases


def _entry(item: Any, index: int, path: Path | str) -> AliasConfig:
    """Valida uma entrada do ``model_list`` e monta o ``AliasConfig``."""
    if not isinstance(item, dict):
        raise ValueError(f"{path}: item {index} do model_list não é um mapa")
    name = item.get("model_name")
    if not isinstance(name, str) or not name:
        raise ValueError(f"{path}: item {index} do model_list sem model_name")
    params = item.get("litellm_params")
    if not isinstance(params, dict):
        raise ValueError(f"{path}: alias {name!r} sem litellm_params válido")
    model = params.get("model")
    api_base = params.get("api_base")
    if not isinstance(model, str) or not model:
        raise ValueError(f"{path}: alias {name!r} sem model")
    if not isinstance(api_base, str) or not api_base:
        raise ValueError(f"{path}: alias {name!r} sem api_base")
    api_key = params.get("api_key")
    if not isinstance(api_key, str) or not api_key.startswith(_ENV_PREFIX):
        msg = f"{path}: api_key de {name!r} deve ser os.environ/<NOME>, nunca a chave em si"
        raise ValueError(msg)
    api_key_env = api_key.removeprefix(_ENV_PREFIX)
    if not api_key_env:
        raise ValueError(f"{path}: api_key de {name!r} sem nome de variável após os.environ/")
    fallbacks = item.get("fallbacks") or []
    if not isinstance(fallbacks, list):
        raise ValueError(f"{path}: fallbacks de {name!r} devem ser uma lista")
    structured_output = params.get("structured_output", "response_format")
    if structured_output not in STRUCTURED_OUTPUT_MODES:
        known = ", ".join(STRUCTURED_OUTPUT_MODES)
        msg = (
            f"{path}: structured_output de {name!r} é {structured_output!r}; "
            f"deve ser um de: {known}"
        )
        raise ValueError(msg)
    return AliasConfig(
        name=name,
        model=model,
        api_base=api_base,
        api_key_env=api_key_env,
        fallbacks=[str(fallback) for fallback in fallbacks],
        input_cost_per_token=params.get("input_cost_per_token"),
        output_cost_per_token=params.get("output_cost_per_token"),
        structured_output=structured_output,
        extra_params={key: value for key, value in params.items() if key not in _CLIENT_FIELDS},
    )


def resolve(aliases: dict[str, AliasConfig], alias: str) -> AliasConfig:
    """Devolve a configuração do alias; desconhecido dá erro com os conhecidos."""
    config = aliases.get(alias)
    if config is None:
        known = ", ".join(sorted(aliases)) or "(nenhum)"
        raise AliasNotFoundError(f"alias desconhecido: {alias!r}; conhecidos: {known}")
    return config


def attempt_chain(aliases: dict[str, AliasConfig], alias: str) -> list[AliasConfig]:
    """Alias e fallbacks na ordem de tentativa, com guarda de ciclo."""
    chain: list[AliasConfig] = []
    pending: deque[AliasConfig] = deque([resolve(aliases, alias)])
    seen: set[str] = set()
    while pending:
        config = pending.popleft()
        if config.name in seen:
            continue
        seen.add(config.name)
        chain.append(config)
        pending.extend(resolve(aliases, fallback) for fallback in config.fallbacks)
    return chain
