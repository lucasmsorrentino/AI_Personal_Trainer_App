"""Fixtures de resposta gravada: o modo de teste e o modo de gravação.

Leitura (``ReplayLlm``): respostas de ``tests/fixtures/llm/<nome>.json``,
sem rede e sem chave. Gravação: com ``COACH_LLM_GRAVAR=1``, respostas reais
são salvas sem chave, sem cabeçalho de autenticação e sem dado pessoal —
só o que ``LlmResponse`` carrega.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, ValidationError

from coach.llm.records import LlmResponse

ENV_GRAVAR = "COACH_LLM_GRAVAR"
DEFAULT_FIXTURES_DIR = Path("tests/fixtures/llm")


class FixtureNotFoundError(FileNotFoundError):
    """Fixture de resposta gravada que não existe."""


class RecordedResponse(BaseModel):
    """Uma resposta gravada em ``tests/fixtures/llm/<nome>.json``."""

    alias: str
    response: LlmResponse


def recording_enabled() -> bool:
    """O modo de gravação está ligado? (``COACH_LLM_GRAVAR=1``)."""
    return os.environ.get(ENV_GRAVAR) == "1"


def save_fixture(directory: Path | None, name: str, response: LlmResponse) -> Path:
    """Salva a resposta como ``<name>.json``, sem segredo e sem dado pessoal."""
    fixture_path = _fixture_path(directory, name)
    fixture_path.parent.mkdir(parents=True, exist_ok=True)
    recorded = RecordedResponse(alias=name, response=response)
    fixture_path.write_text(
        json.dumps(recorded.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return fixture_path


def load_fixture(directory: Path | None, name: str) -> RecordedResponse:
    """Lê a fixture ``<name>.json`` ou erro claro com o caminho procurado."""
    fixture_path = _fixture_path(directory, name)
    if not fixture_path.is_file():
        raise FixtureNotFoundError(f"fixture de resposta gravada não encontrada: {fixture_path}")
    try:
        return RecordedResponse.model_validate_json(fixture_path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        msg = f"fixture {fixture_path} não tem o formato de resposta gravada: {exc}"
        raise ValueError(msg) from exc


def _fixture_path(directory: Path | None, name: str) -> Path:
    return (directory or DEFAULT_FIXTURES_DIR) / f"{name}.json"
