"""The planner_v3 prompt (T-053): workout versions, alternatives and the free-text profile.

O v3 nasce do v2 e acrescenta: as três versões de cada treino (RF-17), as
alternativas para máquina ocupada (RF-18), as correções que a medida do T-027
apontou (padrão do catálogo, dominante que falta, força em repetições) e o uso da
`filosofia` e da `prioridade_atual` do perfil (RF-19).
"""

from coach.prompts import example_plan_text, load, render

PROFILE_TEXT = (
    "Faixa de 35 a 44 anos, experiência intermediária, 3 sessões por semana.\n"
    "Objetivos com peso: força geral 5, equilíbrio 4, saúde e longevidade 3.\n"
    "Filosofia: força, mobilidade e equilíbrio para a vida toda.\n"
    "Prioridade da fase: voltar à rotina depois de uma pausa.\n"
    "Equipamento disponível: barra, anilhas, rack, banco, halteres, elástico."
)

CATALOG_TEXT = "…uma linha JSON por exercício do catálogo…"

PLACEHOLDERS = ("perfil", "catalogo", "plano_exemplo", "erros_anteriores")


def _render() -> str:
    return render(
        load("planner", "v3"),
        perfil=PROFILE_TEXT,
        catalogo=CATALOG_TEXT,
        plano_exemplo=example_plan_text(),
        erros_anteriores="",
    )


def test_v3_renders_with_the_same_four_placeholders() -> None:
    rendered = _render()
    for placeholder in PLACEHOLDERS:
        assert f"${placeholder}" not in rendered, placeholder
    assert PROFILE_TEXT in rendered
    assert CATALOG_TEXT in rendered
    assert example_plan_text() in rendered


def test_v3_teaches_the_three_workout_versions_with_their_ceilings() -> None:
    template = load("planner", "v3")
    for version in ("curta", "media", "completa"):
        assert version in template, version
    assert "25 min" in template  # teto da curta
    assert "40 min" in template  # teto da média
    assert "minutos do perfil" in template  # teto da completa


def test_v3_teaches_priority_order_so_the_short_version_starts_the_full_one() -> None:
    template = load("planner", "v3")
    assert "Ordem de prioridade" in template
    assert "começo da completa" in template
    # a curta não é outro treino: traz o preparo e o essencial de força
    assert "essencial de força" in template


def test_v3_teaches_alternatives_for_busy_machines() -> None:
    template = load("planner", "v3")
    assert "alternatives" in template
    assert "Mesmo padrão de movimento, outro equipamento" in template
    # obrigatória para o equipamento disputado; opcional para os demais
    assert "barra, polia, rack ou banco" in template
    assert "ao menos 1 alternativa" in template
    assert "até 2" in template


def test_v3_keeps_the_pattern_of_the_catalog_as_it_is() -> None:
    template = load("planner", "v3")
    assert "nunca rotule" in template
    assert "dominante de joelho" in template
    assert "dominante de quadril" in template
    assert "padrão que existe" in template


def test_v3_teaches_strength_in_repetitions_never_seconds() -> None:
    template = load("planner", "v3")
    assert "sempre em repetições" in template
    assert "nunca em segundos" in template


def test_v3_teaches_how_to_use_filosofia_and_prioridade_atual() -> None:
    template = load("planner", "v3")
    assert "filosofia" in template
    assert "prioridade_atual" in template
    assert "vale sempre" in template
    assert "dentro das regras" in template
    assert "continua planejável" in template


def test_v3_still_names_the_four_blocks_and_no_model() -> None:
    rendered = _render()
    for block in ("preparo", "forca", "unilateral_estabilidade", "prevencao"):
        assert block in rendered, block
    assert "glm-" not in rendered


def test_v1_and_v2_do_not_gain_the_v3_rules() -> None:
    # Guarda: versão publicada não se edita (prompts/README.md). Este teste já nasce verde.
    for version in ("v1", "v2"):
        template = load("planner", version)
        for anchor in (
            "media",
            "completa",
            "alternatives",
            "filosofia",
            "prioridade_atual",
            "ordem de prioridade",
        ):
            assert anchor not in template, (version, anchor)
