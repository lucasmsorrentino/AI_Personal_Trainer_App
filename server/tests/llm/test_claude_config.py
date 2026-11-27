"""O YAML da medida (T-136): planner no Claude Opus 5.5, sem reserva e com preço real.

``config/litellm-claude.yaml`` é o arquivo da rodada principal do experimento.
Sem fallback: na medida, falha do provedor conta como falha, não como resposta
de outro modelo. O preço preenchido faz o custo de referência ser o custo real
do crédito gasto. Desde o T-188 o YAML de produção também planeja no Claude —
mas com reserva (o GLM-5.4 e depois o Flash da Z.ai); este arquivo segue sem
reserva, para rodadas de medida.
"""

from __future__ import annotations

from pathlib import Path

from coach.llm.aliases import attempt_chain, load_aliases, resolve

YAML_CLAUDE = Path(__file__).resolve().parents[2] / "config" / "litellm-claude.yaml"


def test_planner_resolves_to_claude_opus_with_anthropic_key() -> None:
    aliases = load_aliases(YAML_CLAUDE)

    config = resolve(aliases, "planner")

    assert config.model == "anthropic/claude-opus-5-5"
    assert config.api_key_env == "ANTHROPIC_API_KEY"
    assert config.structured_output == "output_config"


def test_planner_has_no_fallback_in_the_measure() -> None:
    aliases = load_aliases(YAML_CLAUDE)

    config = resolve(aliases, "planner")

    assert config.fallbacks == []
    assert [c.model for c in attempt_chain(aliases, "planner")] == ["anthropic/claude-opus-5-5"]


def test_planner_has_real_reference_prices() -> None:
    aliases = load_aliases(YAML_CLAUDE)

    config = resolve(aliases, "planner")

    # Opus 5.5 em 03/11/2026 (lista de modelos do arquiteto): US$ 4 por milhão
    # de tokens de entrada e US$ 20 por milhão de saída — o raciocínio conta
    # como saída.
    assert config.input_cost_per_token == 0.000004
    assert config.output_cost_per_token == 0.00002
    custo = config.reference_cost(65_000, 25_000)
    assert custo is not None
    assert round(custo, 2) == 0.76  # um planejamento típico da medida de 13/11


def test_planner_has_room_for_reasoning_and_a_five_day_plan() -> None:
    aliases = load_aliases(YAML_CLAUDE)

    config = resolve(aliases, "planner")

    # O plano real passou de 16 mil tokens de resposta (T-069) e o raciocínio
    # do Opus conta como saída: o dobro da folga do GLM.
    assert config.extra_params.get("max_tokens", 0) >= 64000
    assert config.extra_params.get("timeout", 0) >= 600


def test_thinking_is_not_disabled_in_the_measure() -> None:
    aliases = load_aliases(YAML_CLAUDE)

    config = resolve(aliases, "planner")

    assert config.extra_params.get("thinking") is None
