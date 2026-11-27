"""Alias do Claude no LlmClient: schema em ``output_config.format``, sem thinking desligado.

O oráculo é a documentação do provedor na versão do LiteLLM instalada
(1.108.3): a saída estruturada estrita da API da Anthropic viaja em
``output_config.format`` (``{"type": "json_schema", "schema": …}``,
``litellm/types/llms/anthropic.py``). O ``format`` só tem ``type`` e
``schema`` — ``strict`` é chave de definição de ferramenta e a API recusa com
``400 invalid_request_error`` (T-185). A saída estruturada do Claude também
não aceita restrição numérica, de tamanho de texto nem ``maxItems`` no
schema: o cliente tira essas chaves (numa cópia) e escreve cada uma na
``description`` do campo, como os SDKs oficiais fazem; quem valida a resposta
é o validador do Coach, que confere as restrições originais. O Opus 5.5 tem
raciocínio sempre ligado (recusa ``thinking: disabled`` com 400). O modo de
saída é declarado no YAML do alias (``structured_output: output_config``): o
pacote ``coach/`` continua sem nome nem prefixo de provedor
(``test_no_model_names.py``). Desde o T-188 o YAML de produção planeja no
Claude; o caminho da Z.ai do planejamento é a reserva dele
(``planner-fallback-glm54``), e os testes «zai» daqui apontam para ela.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from coach.domain.plan import MesocyclePlan
from coach.llm.client import LlmClient

_MENSAGENS = [{"role": "user", "content": "plano"}]
_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}}
_YAML_REAL = Path(__file__).resolve().parents[2] / "config" / "litellm.yaml"

#: Chaves que a saída estruturada da API da Anthropic recusa no schema
#: (documentação «Structured outputs», lida em 23/11/2026, T-185). A mensagem
#: real da API: «For 'integer' type, properties maximum, minimum are not
#: supported».
_PROIBIDAS = frozenset(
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

#: Schema escrito à mão com uma de cada chave recusada, em todos os níveis que
#: o schema real do plano usa (``properties``, ``items``, ``$defs``), e com as
#: chaves que ficam (``minItems`` 0/1, ``enum``, ``required``,
#: ``additionalProperties``). Vem de uma fábrica, nunca de um literal
#: compartilhado: a costura pode devolver o schema transformado no mesmo
#: objeto, e um literal vivo tornaria o teste da cópia cego à ordem de execução.
def _schema_com_restricoes() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "nota": {
                "type": "integer",
                "description": "Nota do dia",
                "minimum": 1,
                "maximum": 7,
            },
            "peso": {"type": "number", "exclusiveMinimum": 0, "multipleOf": 0.5},
            "limite": {"type": "number", "exclusiveMaximum": 10},
            "nome": {"type": "string", "minLength": 1, "maxLength": 80},
            "situacao": {"type": "string", "enum": ["ativo", "inativo"]},
            "opcional": {"type": "array", "maxItems": 15},
            "duplas": {"type": "array", "minItems": 2},
            "uma_ou_nenhuma": {"type": "array", "minItems": 1},
            "livres": {"type": "array", "minItems": 0},
            "itens": {
                "type": "array",
                "maxItems": 4,
                "items": {
                    "type": "object",
                    "properties": {"interno": {"type": "integer", "minimum": 3}},
                    "required": ["interno"],
                    "additionalProperties": False,
                },
            },
        },
        "$defs": {
            "Extra": {
                "type": "object",
                "properties": {"duracao": {"type": "integer", "minimum": 30}},
                "required": ["duracao"],
            }
        },
        "required": ["nota"],
        "additionalProperties": False,
    }


def _resposta_falsa() -> SimpleNamespace:
    """Resposta no formato OpenAI que o LiteLLM devolve."""
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
    )


def _yaml_claude(tmp_path: Path, *, thinking_disabled: bool = False) -> Path:
    """Um YAML de medida (T-136): planner no Opus 5.5, sem reserva, com preço real."""
    params = [
        "      model: anthropic/claude-opus-5-5",
        "      api_base: https://api.anthropic.com",
        "      api_key: os.environ/ANTHROPIC_API_KEY",
        "      input_cost_per_token: 0.000004",
        "      output_cost_per_token: 0.00002",
        "      max_tokens: 64000",
        "      timeout: 900",
    ]
    if thinking_disabled:
        params += ["      thinking:", "        type: disabled"]
    params.append("      structured_output: output_config")
    yaml_claude = tmp_path / "litellm-claude.yaml"
    yaml_claude.write_text(
        "model_list:\n"
        "  - model_name: planner\n"
        "    litellm_params:\n" + "\n".join(params) + "\n",
        encoding="utf-8",
    )
    return yaml_claude


def _chamadas(
    config_path: Path, *, alias: str = "planner", schema: dict[str, Any] = _SCHEMA
) -> list[dict[str, Any]]:
    """Roda uma chamada com transporte dublado e devolve os argumentos recebidos."""
    chamadas: list[dict[str, Any]] = []

    def transporte(**kwargs: Any) -> SimpleNamespace:
        chamadas.append(kwargs)
        return _resposta_falsa()

    client = LlmClient(config_path=config_path, transport=transporte)
    client.complete(alias, _MENSAGENS, schema=schema)
    return chamadas


def _proibidas(no: Any, caminho: str = "$") -> list[tuple[str, Any]]:
    """Recolhe as chaves que a API recusa, com o caminho, em todo o schema."""
    achados: list[tuple[str, Any]] = []
    if isinstance(no, dict):
        for chave, valor in no.items():
            if chave in _PROIBIDAS or (chave == "minItems" and valor > 1):
                achados.append((f"{caminho}.{chave}", valor))
            achados.extend(_proibidas(valor, f"{caminho}.{chave}"))
    elif isinstance(no, list):
        for indice, valor in enumerate(no):
            achados.extend(_proibidas(valor, f"{caminho}[{indice}]"))
    return achados


def _contar(no: Any, chave: str) -> int:
    """Conta quantas vezes a chave aparece em qualquer nível do schema."""
    total = 0
    if isinstance(no, dict):
        for k, v in no.items():
            total += 1 if k == chave else 0
            total += _contar(v, chave)
    elif isinstance(no, list):
        for v in no:
            total += _contar(v, chave)
    return total


def test_a_claude_alias_sends_only_type_and_schema_in_the_format(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-antropica")

    (chamada,) = _chamadas(_yaml_claude(tmp_path))

    # Escrito à mão a partir da documentação «Structured outputs» da Anthropic
    # (T-185): o format só tem type e schema — strict é de definição de
    # ferramenta e a API recusa com 400 («Extra inputs are not permitted»).
    assert chamada["output_config"] == {
        "format": {"type": "json_schema", "schema": _SCHEMA}
    }
    assert "extra_body" not in chamada
    assert chamada["model"] == "anthropic/claude-opus-5-5"
    assert chamada["api_base"] == "https://api.anthropic.com"
    assert chamada["api_key"] == "chave-antropica"


def test_a_claude_alias_strips_the_constraints_the_api_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-antropica")

    (chamada,) = _chamadas(_yaml_claude(tmp_path), schema=_schema_com_restricoes())
    enviado = chamada["output_config"]["format"]["schema"]

    assert _proibidas(enviado) == []
    # O que a API aceita fica: minItems 0 ou 1, enum, required e
    # additionalProperties, em todos os níveis.
    propriedades = enviado["properties"]
    assert propriedades["uma_ou_nenhuma"]["minItems"] == 1
    assert propriedades["livres"]["minItems"] == 0
    assert propriedades["situacao"]["enum"] == ["ativo", "inativo"]
    assert enviado["required"] == ["nota"]
    assert enviado["additionalProperties"] is False
    assert propriedades["itens"]["items"]["required"] == ["interno"]
    assert propriedades["itens"]["items"]["additionalProperties"] is False
    assert enviado["$defs"]["Extra"]["required"] == ["duracao"]


def test_a_stripped_constraint_goes_into_the_field_description(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-antropica")

    (chamada,) = _chamadas(_yaml_claude(tmp_path), schema=_schema_com_restricoes())
    propriedades = chamada["output_config"]["format"]["schema"]["properties"]

    # Cada restrição tirada vira texto na description do mesmo nó, depois do
    # texto que já estava lá (o formato dos SDKs oficiais do provedor).
    assert (
        propriedades["nota"]["description"]
        == 'Nota do dia {"minimum": 1, "maximum": 7}'
    )
    # Sem description antes, o texto das restrições é a description inteira.
    assert propriedades["opcional"]["description"] == '{"maxItems": 15}'
    assert propriedades["duplas"]["description"] == '{"minItems": 2}'
    assert propriedades["peso"]["description"] == '{"exclusiveMinimum": 0, "multipleOf": 0.5}'
    # Em qualquer nível: items e $defs também.
    interno = propriedades["itens"]["items"]["properties"]["interno"]
    assert interno["description"] == '{"minimum": 3}'
    duracao = chamada["output_config"]["format"]["schema"]["$defs"]["Extra"][
        "properties"
    ]["duracao"]
    assert duracao["description"] == '{"minimum": 30}'


def test_the_caller_schema_is_not_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-antropica")

    schema = _schema_com_restricoes()
    _chamadas(_yaml_claude(tmp_path), schema=schema)

    assert schema == _schema_com_restricoes()


def test_the_glm_5_4_reserve_still_sends_the_full_schema_with_strict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ZAI_API_KEY", "chave-zai")

    # Desde o T-188, o caminho da Z.ai do planejamento é a reserva do planner.
    (chamada,) = _chamadas(
        _YAML_REAL, alias="planner-fallback-glm54", schema=_schema_com_restricoes()
    )
    enviado = chamada["extra_body"]["response_format"]["json_schema"]

    # O caminho da Z.ai não muda com o T-188 (antes era o planner): schema
    # inteiro, com todas as restrições, e strict: True (spike T-010).
    assert enviado["schema"] == _schema_com_restricoes()
    assert enviado["strict"] is True
    assert "output_config" not in chamada


def test_the_real_plan_schema_comes_out_stripped_with_refs_and_enums_intact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-antropica")

    original = MesocyclePlan.model_json_schema()
    (chamada,) = _chamadas(_yaml_claude(tmp_path), schema=original)
    enviado = chamada["output_config"]["format"]["schema"]

    assert _proibidas(enviado) == []
    # Contagens conferidas à mão no schema gerado (T-185): a transformação não
    # pode derrubar $ref, enum, required nem additionalProperties.
    assert _contar(original, "$ref") == _contar(enviado, "$ref") == 9
    assert _contar(original, "enum") == _contar(enviado, "enum") == 8
    assert _contar(original, "required") == _contar(enviado, "required") == 3
    assert (
        _contar(original, "additionalProperties")
        == _contar(enviado, "additionalProperties")
        == 3
    )
    # Exemplos trabalhados à mão a partir do schema gerado pelo Pydantic.
    posicao = enviado["$defs"]["DayPlan"]["properties"]["position"]
    assert posicao["description"].endswith('{"maximum": 7, "minimum": 1}')
    justificativa = enviado["properties"]["rationale"]
    assert justificativa["description"].endswith('{"maxLength": 1500, "minLength": 1}')
    dias = enviado["properties"]["days"]
    assert dias["minItems"] == 1
    assert dias["description"].endswith('{"maxItems": 7}')


def test_a_claude_alias_never_sends_disabled_thinking(tmp_path: Path) -> None:
    # YAML com thinking: disabled (erro de configuração): o Opus 5.5 recusa o
    # parâmetro com 400, e o argumento não pode chegar ao transporte.
    (chamada,) = _chamadas(_yaml_claude(tmp_path, thinking_disabled=True))

    assert "thinking" not in chamada


def test_the_production_planner_sends_the_measure_claude_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-antropica")

    (chamada,) = _chamadas(_YAML_REAL)

    # T-188: o YAML de produção passa a mandar, no planner, exatamente o que o
    # ``config/litellm-claude.yaml`` mandava na medida (T-136) — argumentos
    # escritos à mão; só a reserva, que não vai ao transporte nesta chamada,
    # é nova.
    assert chamada == {
        "model": "anthropic/claude-opus-5-5",
        "messages": _MENSAGENS,
        "api_base": "https://api.anthropic.com",
        "api_key": "chave-antropica",
        "timeout": 900,
        "max_retries": 0,
        "max_tokens": 64000,
        "output_config": {
            "format": {"type": "json_schema", "schema": _SCHEMA}
        },
    }
