"""The planner_v2 prompt (T-050): same placeholders, new rule for warn-only restrictions."""

from coach.prompts import example_plan_text, load, render

PROFILE_TEXT = (
    "Treinando há 2 anos, faixa de 30 a 39 anos, 3 sessões por semana.\n"
    "Objetivo: força geral e equilíbrio. Sem condição de saúde relatada.\n"
    "Lado mais fraco: esquerdo. Equipamento disponível: barra, anilhas, halteres, rack."
)

CATALOG_TEXT = "…uma linha JSON por exercício do catálogo…"

PLACEHOLDERS = ("perfil", "catalogo", "plano_exemplo", "erros_anteriores")


def _render() -> str:
    return render(
        load("planner", "v2"),
        perfil=PROFILE_TEXT,
        catalogo=CATALOG_TEXT,
        plano_exemplo=example_plan_text(),
        erros_anteriores="",
    )


def test_v2_renders_with_the_same_four_placeholders() -> None:
    rendered = _render()
    for placeholder in PLACEHOLDERS:
        assert f"${placeholder}" not in rendered, placeholder
    assert PROFILE_TEXT in rendered
    assert CATALOG_TEXT in rendered
    assert example_plan_text() in rendered


def test_v2_teaches_the_rule_of_the_restrictions_that_only_warn() -> None:
    template = load("planner", "v2")
    # a restrição que só avisa não proíbe exercício: execução cuidadosa…
    assert "só avisa" in template
    assert "amplitude confortável" in template
    assert "carga moderada" in template
    assert "parar se doer" in template
    # …toda semana tem prevenção para a região…
    assert "prevenção para a região" in template
    # …e a justificativa explica, em linguagem simples, o que foi feito pela região.
    assert "rationale" in template
    assert "linguagem simples" in template


def test_v2_still_names_the_four_blocks_and_no_model() -> None:
    rendered = _render()
    for block in ("preparo", "forca", "unilateral_estabilidade", "prevencao"):
        assert block in rendered, block
    assert "glm-" not in rendered


def test_v1_does_not_gain_the_new_rule() -> None:
    # Guarda: versão publicada não se edita (prompts/README.md). Este teste já nasce verde.
    v1 = load("planner", "v1")
    assert "só avisa" not in v1
    assert "bloqueia" not in v1
