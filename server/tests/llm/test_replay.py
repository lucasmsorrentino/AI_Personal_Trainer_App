"""ReplayLlm devolve a resposta gravada; fixture ausente dá erro claro."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from coach.llm.client import LlmClient
from coach.llm.records import LlmResponse
from coach.llm.replay import ReplayLlm

_FIXTURES_DO_REPO = Path(__file__).resolve().parents[1] / "fixtures" / "llm"
_MENSAGENS = [{"role": "user", "content": "plano"}]


def gravar_fixture(diretorio: Path, nome: str, alias: str, texto: str = "resposta gravada") -> Path:
    """Escreve uma fixture no formato de ``tests/fixtures/llm``."""
    resposta = LlmResponse(
        text=texto,
        tokens_input=10,
        tokens_output=5,
        latency_s=1.5,
        cost_usd=None,
        model="modelo-do-registro",
    )
    caminho = diretorio / f"{nome}.json"
    caminho.write_text(
        json.dumps({"alias": alias, "response": resposta.model_dump()}, ensure_ascii=False),
        encoding="utf-8",
    )
    return caminho


def _transporte_com_resposta(texto: str) -> Any:
    """Transporte falso mínimo: devolve uma resposta com o texto dado."""

    def transporte(**kwargs: Any) -> Any:
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=texto))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        )

    return transporte


def test_devolve_a_resposta_gravada(tmp_path: Path) -> None:
    gravar_fixture(tmp_path, "planner", "planner")

    resposta = ReplayLlm(fixtures=tmp_path).complete("planner", _MENSAGENS)

    assert resposta.text == "resposta gravada"
    assert resposta.tokens_input == 10
    assert resposta.tokens_output == 5
    assert resposta.model == "modelo-do-registro"


def test_fixture_ausente_falha_com_caminho_procurado(tmp_path: Path) -> None:
    replay = ReplayLlm("nao-existe", fixtures=tmp_path)

    with pytest.raises(FileNotFoundError, match="nao-existe.json"):
        replay.complete("planner", _MENSAGENS)


def test_fixture_de_outro_alias_e_erro_claro(tmp_path: Path) -> None:
    gravar_fixture(tmp_path, "gravado-para-chat", "chat")

    with pytest.raises(ValueError, match="chat"):
        ReplayLlm("gravado-para-chat", fixtures=tmp_path).complete("planner", _MENSAGENS)


def test_nomes_em_ordem_para_lacos_de_nova_tentativa(tmp_path: Path) -> None:
    gravar_fixture(tmp_path, "planner-1", "planner", texto="primeira tentativa")
    gravar_fixture(tmp_path, "planner-2", "planner", texto="segunda tentativa")
    replay = ReplayLlm("planner-1", "planner-2", fixtures=tmp_path)

    assert replay.complete("planner", _MENSAGENS).text == "primeira tentativa"
    assert replay.complete("planner", _MENSAGENS).text == "segunda tentativa"

    with pytest.raises(RuntimeError, match="acabaram os nomes"):
        replay.complete("planner", _MENSAGENS)


def test_fixture_de_exemplo_do_repo_carrega() -> None:
    resposta = ReplayLlm(fixtures=_FIXTURES_DO_REPO).complete("planner", [])

    assert resposta.text  # a fixture de exemplo do repo carrega no formato certo


def test_modo_de_gravacao_salva_fixture_sem_segredo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COACH_LLM_GRAVAR", "1")
    transporte = _transporte_com_resposta("resposta real do modelo")
    client = LlmClient(transport=transporte, fixtures_dir=tmp_path)

    client.complete("chat", _MENSAGENS)

    caminho = tmp_path / "chat.json"
    assert caminho.is_file()
    conteudo = caminho.read_text(encoding="utf-8")
    assert "resposta real do modelo" in conteudo
    assert "ZAI_API_KEY" not in conteudo
    assert "api_key" not in conteudo
    assert "authorization" not in conteudo.lower()
    # ida e volta: o ReplayLlm lê de volta o que o modo de gravação salvou
    resposta = ReplayLlm(fixtures=tmp_path).complete("chat", _MENSAGENS)
    assert resposta.text == "resposta real do modelo"


def test_sem_modo_de_gravacao_nao_salva_nada(tmp_path: Path) -> None:
    transporte = _transporte_com_resposta("resposta real do modelo")
    client = LlmClient(transport=transporte, fixtures_dir=tmp_path)

    client.complete("chat", _MENSAGENS)

    assert list(tmp_path.iterdir()) == []
