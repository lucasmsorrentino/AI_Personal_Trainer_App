"""O prompt do planejador renderiza com perfil e catálogo, sem citar modelo."""

from pathlib import Path

import pytest

from coach.domain.plan import MesocyclePlan
from coach.prompts import example_plan_text, load, render

REPO_ROOT = Path(__file__).resolve().parents[2]
CATALOG_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "catalog_mini.yaml"
EXAMPLE_PATH = REPO_ROOT / "coach" / "domain" / "examples" / "valid_3x_full_body.json"

# Perfil fictício, no formato que o chamador (T-023) monta: agregados, sem dado pessoal.
PROFILE_TEXT = (
    "Treinando há 2 anos, faixa de 30 a 39 anos, 3 sessões por semana.\n"
    "Objetivo: força geral e equilíbrio. Sem condição de saúde relatada.\n"
    "Lado mais fraco: esquerdo. Equipamento disponível: barra, anilhas, halteres, rack."
)

PLACEHOLDERS = ("perfil", "catalogo", "plano_exemplo", "erros_anteriores")


def _catalog_text() -> str:
    return CATALOG_FIXTURE.read_text(encoding="utf-8")


def _render(**overrides: str) -> str:
    values = {
        "perfil": PROFILE_TEXT,
        "catalogo": _catalog_text(),
        "plano_exemplo": example_plan_text(),
        "erros_anteriores": "",
    }
    values.update(overrides)
    return render(load("planner", "v1"), **values)


def test_render_fills_every_placeholder_with_profile_and_catalog() -> None:
    rendered = _render()
    for placeholder in PLACEHOLDERS:
        assert f"${placeholder}" not in rendered, placeholder
    assert PROFILE_TEXT in rendered
    assert _catalog_text() in rendered


def test_missing_value_for_a_placeholder_is_an_error() -> None:
    template = load("planner", "v1")
    values = {
        "perfil": PROFILE_TEXT,
        "plano_exemplo": example_plan_text(),
        "erros_anteriores": "",
    }
    with pytest.raises(KeyError):
        render(template, **values)  # sem catalogo


def test_extra_value_is_an_error_too() -> None:
    with pytest.raises(ValueError):
        _render(sobrando="qualquer coisa")


def test_rendered_prompt_carries_the_whole_example_plan() -> None:
    rendered = _render()
    assert example_plan_text() and example_plan_text() in rendered


def test_rendered_prompt_names_the_four_blocks() -> None:
    rendered = _render()
    for block in ("preparo", "forca", "unilateral_estabilidade", "prevencao"):
        assert block in rendered, block


def test_prompt_never_names_a_model() -> None:
    assert "glm-" not in _render()


def test_example_plan_lives_in_one_place_only() -> None:
    text = example_plan_text()
    assert text
    assert text == EXAMPLE_PATH.read_text(encoding="utf-8")
    assert MesocyclePlan.model_validate_json(text)


def test_example_rationale_points_to_the_weaker_side_of_the_profile() -> None:
    text = example_plan_text()
    assert text
    rationale = MesocyclePlan.model_validate_json(text).rationale
    assert "lado esquerdo" not in rationale
    assert "lado mais fraco" in rationale
