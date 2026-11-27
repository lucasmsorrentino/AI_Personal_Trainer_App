"""The planner_v4 prompt (T-065): same unit for the alternative and the duration math.

O v4 nasce do v3 e acrescenta duas lições, as violações que dominaram a medida do
T-053: a alternativa tem no catálogo a **mesma unidade** do exercício principal
(RF-18; sem candidata com a mesma unidade, o exercício fica sem alternativa e um
principal de barra, polia, rack ou banco sem alternativa possível não se escolhe) e
a **conta da duração** do validador (RF-17; SPEC-002 R16), ensinada por inteiro,
com a conferência da versão completa nos minutos do perfil antes de responder.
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
        load("planner", "v4"),
        perfil=PROFILE_TEXT,
        catalogo=CATALOG_TEXT,
        plano_exemplo=example_plan_text(),
        erros_anteriores="",
    )


def test_v4_renders_with_the_same_four_placeholders() -> None:
    rendered = _render()
    for placeholder in PLACEHOLDERS:
        assert f"${placeholder}" not in rendered, placeholder
    assert PROFILE_TEXT in rendered
    assert CATALOG_TEXT in rendered
    assert example_plan_text() in rendered


def test_v4_teaches_the_alternative_shares_the_unit_of_the_main_exercise() -> None:
    template = load("planner", "v4")
    assert "mesma unidade" in template
    # a unidade é a do catálogo, nas duas formas que ela aparece
    assert "repeticoes" in template
    assert "segundos" in template


def test_v4_teaches_that_without_a_possible_alternative_the_exercise_has_none() -> None:
    template = load("planner", "v4")
    assert "fica sem alternativa" in template


def test_v4_teaches_not_to_pick_a_busy_equipment_main_without_alternative() -> None:
    template = load("planner", "v4")
    assert "barra, polia, rack ou banco" in template
    assert "não escolha" in template


def test_v4_output_format_demands_a_busy_equipment_alternative_without_exception() -> None:
    # R2 do revisor: no formato de saída, a obrigatoriedade dos quatro equipamentos
    # não pode vir com cláusula de dispensa — sem candidata, troca-se o principal.
    template = load("planner", "v4")
    output_format = " ".join(
        template.split("## Formato de saída", 1)[1].split("\n## ", 1)[0].split()
    )
    assert "barra, polia, rack ou banco" in output_format
    assert "ao menos 1" in output_format
    assert "houver alternativa possível" not in output_format
    # sem candidata no catálogo, a saída é trocar o principal, não abrir mão da
    # alternativa
    assert "escolha outro" in output_format


def test_v4_teaches_the_duration_math_of_the_validator() -> None:
    template = load("planner", "v4")
    assert "Como estimar a duração" in template
    assert "10 min fixos" in template  # preparo
    assert "4 s" in template  # segundos por repetição
    assert "60 s" in template  # transição por exercício
    assert "descanso" in template
    assert "dobra" in template  # unilateral: a faixa é por lado
    assert "Superset não desconta" in template


def test_v4_teaches_to_check_the_full_version_fits_before_answering() -> None:
    template = load("planner", "v4")
    assert "antes de responder" in template
    assert "minutos do perfil" in template


def test_v4_still_names_the_four_blocks_and_no_model() -> None:
    rendered = _render()
    for block in ("preparo", "forca", "unilateral_estabilidade", "prevencao"):
        assert block in rendered, block
    assert "glm-" not in rendered


def test_v1_v2_and_v3_do_not_gain_the_v4_rules() -> None:
    # Guarda: versão publicada não se edita (prompts/README.md). Este teste já nasce verde.
    for version in ("v1", "v2", "v3"):
        template = load("planner", version)
        for anchor in (
            "mesma unidade",
            "fica sem alternativa",
            "não escolha",
            "Como estimar a duração",
            "10 min fixos",
            "Superset não desconta",
            "antes de responder",
        ):
            assert anchor not in template, (version, anchor)
