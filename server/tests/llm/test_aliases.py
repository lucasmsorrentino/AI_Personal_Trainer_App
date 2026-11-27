"""Alias de tarefa resolve para o modelo do YAML; desconhecido dá erro claro.

O plano real (5 dias × 3 versões) corta em 16 mil tokens de resposta: o YAML
tem que dar folga ao planner (e ao fallback dele) e o ``timeout`` do YAML tem
que chegar ao transporte, vencendo o padrão de 300 s do cliente.
"""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent
from types import SimpleNamespace
from typing import Any

import pytest

from coach.llm.aliases import AliasNotFoundError, attempt_chain, load_aliases, resolve
from coach.llm.client import LlmClient

_YAML_REAL = Path(__file__).resolve().parents[2] / "config" / "litellm.yaml"
_ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"

_MENSAGENS = [{"role": "user", "content": "plano"}]
_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}}


def test_the_production_planner_is_claude_opus_with_the_output_config_mode() -> None:
    """T-188: o planner de produção é o Claude Opus 5.5, como na medida do T-136.

    Valores escritos à mão a partir do aceite do T-188 e do
    ``config/litellm-claude.yaml``, o YAML que a medida usou: modo de saída,
    folga de tokens e preço de referência vêm de lá.
    """
    aliases = load_aliases(_YAML_REAL)

    config = resolve(aliases, "planner")

    assert config.model == "anthropic/claude-opus-5-5"
    assert config.api_base == "https://api.anthropic.com"
    assert config.api_key_env == "ANTHROPIC_API_KEY"
    assert config.structured_output == "output_config"
    assert config.extra_params["max_tokens"] == 64000
    assert config.extra_params["timeout"] == 900
    assert config.input_cost_per_token == 0.000004
    assert config.output_cost_per_token == 0.00002


def test_the_production_planner_does_not_disable_thinking() -> None:
    """O Opus 5.5 recusa ``thinking: disabled`` com 400 (medido no T-136).

    O parâmetro não pode aparecer na entrada do planner de produção. Quem
    precisa do raciocínio desligado é o caminho da Z.ai — a reserva.
    """
    aliases = load_aliases(_YAML_REAL)

    config = resolve(aliases, "planner")

    assert config.extra_params.get("thinking") is None


def test_chat_and_report_stay_on_the_zai_models() -> None:
    """Guarda do T-188: chat e report não mudam com o planner no Claude.

    Nasce verde e deve continuar verde: o ticket muda só o planejamento.
    """
    aliases = load_aliases(_YAML_REAL)

    chat = resolve(aliases, "chat")
    report = resolve(aliases, "report")

    assert chat.model == "zai/glm-5.3-flash"
    assert report.model == "zai/glm-5.3"
    for config in (chat, report):
        assert config.api_base == "https://api.z.ai/api/coding/paas/v4"
        assert config.api_key_env == "ZAI_API_KEY"


def test_unknown_alias_raises_clear_error_with_known_ones() -> None:
    aliases = load_aliases(_YAML_REAL)

    with pytest.raises(AliasNotFoundError) as excinfo:
        resolve(aliases, "mesociclo")

    message = str(excinfo.value)
    assert "mesociclo" in message
    for known_alias in ("chat", "planner", "planner-fallback", "report"):
        assert known_alias in message


def test_the_planner_reserve_is_glm_5_4_and_then_the_flash() -> None:
    """T-188: a reserva do planner é o GLM-5.4 da Z.ai; o Flash vem depois, como hoje."""
    aliases = load_aliases(_YAML_REAL)

    config = resolve(aliases, "planner")

    assert config.fallbacks == ["planner-fallback-glm54", "planner-fallback"]
    assert resolve(aliases, "planner-fallback-glm54").model == "zai/glm-5.4"
    assert resolve(aliases, "planner-fallback").model == "zai/glm-5.3-flash"
    chain = [c.model for c in attempt_chain(aliases, "planner")]
    assert chain == ["anthropic/claude-opus-5-5", "zai/glm-5.4", "zai/glm-5.3-flash"]


def test_when_claude_fails_the_planner_falls_back_to_glm_5_4_with_the_strict_response_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T-188: falha do Claude (timeout, erro, limite, crédito) cai no GLM-5.4.

    O cliente troca o modo de saída a cada elo (T-136/T-185): o Claude sai em
    ``output_config``; a reserva da Z.ai segue exigindo o ``response_format``
    estrito, com o thinking desligado e a folga de tokens do GLM de hoje.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-antropica")
    monkeypatch.setenv("ZAI_API_KEY", "chave-zai")
    chamadas: list[dict[str, Any]] = []

    def transporte(**kwargs: Any) -> SimpleNamespace:
        chamadas.append(kwargs)
        if kwargs["model"] == "anthropic/claude-opus-5-5":
            raise RuntimeError("crédito do Claude acabou")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        )

    client = LlmClient(config_path=_YAML_REAL, transport=transporte)

    resposta = client.complete("planner", _MENSAGENS, schema=_SCHEMA)

    assert [chamada["model"] for chamada in chamadas] == [
        "anthropic/claude-opus-5-5",
        "zai/glm-5.4",
    ]
    primeira, segunda = chamadas
    assert "output_config" in primeira  # o elo do Claude saiu no modo dele
    assert segunda["api_base"] == "https://api.z.ai/api/coding/paas/v4"
    assert segunda["api_key"] == "chave-zai"
    assert segunda["thinking"] == {"type": "disabled"}
    assert segunda["max_tokens"] == 32000
    assert segunda["timeout"] == 600
    assert "output_config" not in segunda
    json_schema = segunda["extra_body"]["response_format"]["json_schema"]
    assert json_schema["strict"] is True
    assert json_schema["schema"] == _SCHEMA
    assert resposta.model == "zai/glm-5.4"


def test_planner_has_room_for_a_five_day_plan() -> None:
    aliases = load_aliases(_YAML_REAL)

    config = resolve(aliases, "planner")

    assert config.extra_params.get("max_tokens", 0) >= 32000
    assert config.extra_params.get("timeout", 0) >= 600


def test_planner_fallback_has_room_for_a_five_day_plan() -> None:
    aliases = load_aliases(_YAML_REAL)

    config = resolve(aliases, "planner-fallback")

    assert config.extra_params.get("max_tokens", 0) >= 32000
    assert config.extra_params.get("timeout", 0) >= 600


def test_yaml_timeout_reaches_transport(tmp_path: Path) -> None:
    yaml_with_timeout = tmp_path / "litellm.yaml"
    yaml_with_timeout.write_text(
        dedent(
            """\
            model_list:
              - model_name: planner
                litellm_params:
                  model: zai/glm-5.3
                  api_base: https://api.z.ai/api/coding/paas/v4
                  api_key: os.environ/ZAI_API_KEY
                  timeout: 600
                  max_tokens: 32000
            """
        ),
        encoding="utf-8",
    )
    calls: list[dict[str, Any]] = []

    def recording_transport(**kwargs: Any) -> SimpleNamespace:
        calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))],
            usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1),
        )

    client = LlmClient(config_path=yaml_with_timeout, transport=recording_transport)

    client.complete("planner", [{"role": "user", "content": "plano"}])

    (call,) = calls
    assert call["timeout"] == 600  # o do YAML vence o padrão de 300 s do cliente


def test_literal_api_key_in_yaml_is_rejected(tmp_path: Path) -> None:
    bad_yaml = tmp_path / "litellm.yaml"
    bad_yaml.write_text(
        dedent(
            """\
            model_list:
              - model_name: planner
                litellm_params:
                  model: zai/glm-5.3
                  api_base: https://api.z.ai/api/coding/paas/v4
                  api_key: chave-escrita-no-arquivo
            """
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="os.environ"):
        load_aliases(bad_yaml)


def test_a_wrong_structured_output_value_is_refused(tmp_path: Path) -> None:
    """T-184: ``structured_output`` fora dos dois modos conhecidos é recusado.

    O valor «output-config» (com hífen, o erro de digitação do ticket) tem que
    dar ``ValueError`` com o arquivo, o alias e os dois valores aceitos na
    mensagem — sem a recusa, o schema sairia pelo caminho errado em silêncio.
    """
    bad_yaml = tmp_path / "litellm.yaml"
    bad_yaml.write_text(
        dedent(
            """\
            model_list:
              - model_name: planner
                litellm_params:
                  model: zai/glm-5.3
                  api_base: https://api.z.ai/api/coding/paas/v4
                  api_key: os.environ/ZAI_API_KEY
                  structured_output: output-config
            """
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError) as excinfo:
        load_aliases(bad_yaml)

    message = str(excinfo.value)
    assert "output-config" in message, "o valor errado que veio do YAML"
    assert "planner" in message, "o alias com o valor errado"
    assert "litellm.yaml" in message, "o arquivo onde o valor está"
    assert "response_format" in message, "os dois valores aceitos"
    assert "output_config" in message, "os dois valores aceitos"


def test_fallback_outside_model_list_is_rejected(tmp_path: Path) -> None:
    bad_yaml = tmp_path / "litellm.yaml"
    bad_yaml.write_text(
        dedent(
            """\
            model_list:
              - model_name: planner
                litellm_params:
                  model: zai/glm-5.3
                  api_base: https://api.z.ai/api/coding/paas/v4
                  api_key: os.environ/ZAI_API_KEY
                fallbacks:
                  - alias-que-nao-existe
            """
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="alias-que-nao-existe"):
        load_aliases(bad_yaml)


def _variaveis_ativas(texto: str) -> dict[str, str]:
    """Mapeia ``NOME`` -> ``VALOR`` das linhas de atribuição ativas do exemplo.

    Linha comentada (``# ANTHROPIC_API_KEY=``) não é atribuição, e linha sem
    ``=`` não declara variável: só a linha ativa conta.
    """
    ativas: dict[str, str] = {}
    for linha in texto.splitlines():
        limpa = linha.strip()
        if not limpa or limpa.startswith("#") or "=" not in limpa:
            continue
        nome, _, valor = limpa.partition("=")
        ativas[nome.strip()] = valor.strip()
    return ativas


def test_env_example_names_every_yaml_key_active_and_empty() -> None:
    """Guarda: cada chave do YAML de produção vem ativa no .env.example, sem valor.

    Nasce verde e deve continuar verde. A conferência não pode aceitar o
    nome em comentário (``# ANTHROPIC_API_KEY=``) nem valor preenchido
    (``ANTHROPIC_API_KEY=valor``): o exemplo é template de segredo e traz só
    o nome — o aceite do T-188 manda a ``ANTHROPIC_API_KEY`` (planner no
    Claude) vazia, e a regra vale para toda chave que o YAML referencia.
    """
    aliases = load_aliases(_YAML_REAL)
    ativas = _variaveis_ativas(_ENV_EXAMPLE.read_text(encoding="utf-8"))

    for config in aliases.values():
        chave = config.api_key_env
        assert chave in ativas, (
            f"{chave} precisa de linha ativa (não comentada) no .env.example"
        )
        assert ativas[chave] == "", (
            f"{chave} é segredo: não pode trazer valor no .env.example "
            f"(encontrado: {ativas[chave]!r})"
        )
