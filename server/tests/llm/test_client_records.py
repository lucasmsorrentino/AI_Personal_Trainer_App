"""Cada chamada gera um LlmCallRecord: sucesso com tokens e custo, erro com ok=False."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent
from types import SimpleNamespace
from typing import Any

import pytest

from coach.llm.client import LlmClient
from coach.llm.records import LlmCallRecord

_MENSAGENS = [{"role": "user", "content": "plano"}]


def resposta_falsa(
    texto: str = "resposta do modelo", entrada: int = 10, saida: int = 5
) -> SimpleNamespace:
    """Resposta no formato OpenAI que o LiteLLM devolve."""
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=texto))],
        usage=SimpleNamespace(prompt_tokens=entrada, completion_tokens=saida),
    )


class TransporteFalso:
    """Transporte injetável: registra as chamadas e devolve/erra na ordem."""

    def __init__(self, *respostas: SimpleNamespace, erros: list[Exception] | None = None) -> None:
        self.chamadas: list[dict[str, Any]] = []
        self._respostas = list(respostas)
        self._erros = list(erros or [])

    def __call__(self, **kwargs: Any) -> SimpleNamespace:
        self.chamadas.append(kwargs)
        if self._erros:
            raise self._erros.pop(0)
        if self._respostas:
            return self._respostas.pop(0)
        raise AssertionError("transporte falso chamado mais vezes que o esperado")


class RecorderLista:
    """Recorder de teste: guarda cada LlmCallRecord recebido."""

    def __init__(self) -> None:
        self.registros: list[LlmCallRecord] = []

    def __call__(self, record: LlmCallRecord) -> None:
        self.registros.append(record)


def test_sucesso_do_planner_gera_registro_com_tokens_e_custo_do_opus() -> None:
    """T-188: o planner de produção é o Claude Opus, com preço no YAML.

    Com o preço de referência preenchido (US$ 4/M de entrada, US$ 20/M de
    saída, da medida do T-136), o custo de referência deixa de ser nulo — e
    passa a ser o custo real do crédito da Anthropic.
    """
    transporte = TransporteFalso(resposta_falsa())
    recorder = RecorderLista()
    client = LlmClient(recorder=recorder, transport=transporte)

    resposta = client.complete("planner", _MENSAGENS)

    assert resposta.text == "resposta do modelo"
    assert resposta.model == "anthropic/claude-opus-5-5"
    assert (resposta.tokens_input, resposta.tokens_output) == (10, 5)
    assert resposta.cost_usd == pytest.approx(10 * 0.000004 + 5 * 0.00002)
    assert resposta.latency_s >= 0
    [registro] = recorder.registros
    assert registro.ok is True
    assert registro.model == "anthropic/claude-opus-5-5"
    assert registro.tokens_input == 10
    assert registro.tokens_output == 5
    assert registro.text == "resposta do modelo"
    assert registro.error is None
    assert registro.finished_at.tzinfo is not None
    (chamada,) = transporte.chamadas
    assert chamada["model"] == "anthropic/claude-opus-5-5"
    assert chamada["api_base"] == "https://api.anthropic.com"


def test_sucesso_sem_preco_no_yaml_deixa_custo_de_referencia_nulo() -> None:
    """Guarda: alias sem preço no YAML (o chat) mantém o custo de referência nulo.

    Nasce verde e deve continuar verde. O caso sem preço vinha do planner, que
    ganhou preço no T-188; a premissa «sem preço ⇒ custo nulo» segue valendo
    para o chat.
    """
    transporte = TransporteFalso(resposta_falsa())
    client = LlmClient(transport=transporte)

    resposta = client.complete("chat", _MENSAGENS)

    assert resposta.cost_usd is None


def test_chave_vem_do_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    """T-188: a chave que o planner lê do ambiente agora é a da Anthropic."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-de-teste")
    transporte = TransporteFalso(resposta_falsa())
    client = LlmClient(transport=transporte)

    client.complete("planner", _MENSAGENS)

    (chamada,) = transporte.chamadas
    assert chamada["api_key"] == "chave-de-teste"


def test_sucesso_com_preco_no_yaml_calcula_custo_de_referencia(tmp_path: Path) -> None:
    yaml_com_preco = tmp_path / "litellm.yaml"
    yaml_com_preco.write_text(
        dedent(
            """\
            model_list:
              - model_name: planner
                litellm_params:
                  model: zai/glm-5.3
                  api_base: https://api.z.ai/api/coding/paas/v4
                  api_key: os.environ/ZAI_API_KEY
                  input_cost_per_token: 0.000001
                  output_cost_per_token: 0.000004
            """
        ),
        encoding="utf-8",
    )
    transporte = TransporteFalso(resposta_falsa(entrada=1000, saida=2000))
    client = LlmClient(config_path=yaml_com_preco, transport=transporte)

    resposta = client.complete("planner", _MENSAGENS)

    assert resposta.cost_usd == pytest.approx(1000 * 0.000001 + 2000 * 0.000004)


def test_timeout_gera_registro_com_erro_e_recorder_uma_vez() -> None:
    transporte = TransporteFalso(erros=[TimeoutError("demorou 300s")])
    recorder = RecorderLista()
    client = LlmClient(recorder=recorder, transport=transporte)

    with pytest.raises(TimeoutError):
        client.complete("chat", _MENSAGENS)  # alias sem fallback: o timeout é o fim

    [registro] = recorder.registros
    assert registro.ok is False
    assert "TimeoutError" in (registro.error or "")
    assert "demorou 300s" in (registro.error or "")
    assert registro.text is None
    assert registro.model == "zai/glm-5.3-flash"
    assert registro.tokens_input == 0
    assert registro.tokens_output == 0


def test_provider_error_falls_back_and_records_real_model() -> None:
    chamadas: list[dict[str, Any]] = []

    def transporte_encadeado(**kwargs: Any) -> SimpleNamespace:
        chamadas.append(kwargs)
        if len(chamadas) == 1:
            raise RuntimeError("provedor fora do ar")
        return resposta_falsa(texto="resposta do fallback", entrada=1, saida=2)

    recorder = RecorderLista()
    client = LlmClient(recorder=recorder, transport=transporte_encadeado)

    resposta = client.complete("planner", _MENSAGENS)

    assert resposta.model == "zai/glm-5.4"  # o Claude caiu; a reserva atendeu
    assert resposta.text == "resposta do fallback"
    [registro] = recorder.registros
    assert registro.ok is True
    assert registro.model == "zai/glm-5.4"
    assert len(chamadas) == 2  # alias e reserva


def test_todas_as_tentativas_falham_gera_um_registro_por_chamada() -> None:
    def transporte_sempre_erro(**kwargs: Any) -> SimpleNamespace:
        raise RuntimeError("provedor fora do ar")

    recorder = RecorderLista()
    client = LlmClient(recorder=recorder, transport=transporte_sempre_erro)

    with pytest.raises(RuntimeError, match="provedor fora do ar"):
        client.complete("planner", _MENSAGENS)

    [registro] = recorder.registros
    assert registro.ok is False
    assert "provedor fora do ar" in (registro.error or "")
    assert registro.model == "zai/glm-5.3-flash"  # última tentativa: o fallback


def test_recorder_chamado_uma_vez_por_chamada() -> None:
    transporte = TransporteFalso(resposta_falsa(), resposta_falsa())
    recorder = RecorderLista()
    client = LlmClient(recorder=recorder, transport=transporte)

    client.complete("chat", _MENSAGENS)
    client.complete("chat", _MENSAGENS)

    assert len(recorder.registros) == 2
    assert [r.alias for r in recorder.registros] == ["chat", "chat"]


def test_schema_viaja_como_response_format_estrito_no_extra_body() -> None:
    """T-188: o caminho da Z.ai — hoje a reserva do planner — segue com o JSON estrito."""
    transporte = TransporteFalso(resposta_falsa(texto='{"ok": true}'))
    client = LlmClient(transport=transporte)
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}}

    client.complete("planner-fallback-glm54", _MENSAGENS, schema=schema)

    (chamada,) = transporte.chamadas
    response_format = chamada["extra_body"]["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    assert response_format["json_schema"]["schema"] == schema
