"""O ``planner_v5`` (T-073): lê a base de conhecimento e o progresso do plano em vigor.

O v5 nasce do v4 e ganha duas seções, com os placeholders ``$conhecimento`` e
``$progresso``, mais as três correções do plano real de 11/11/2026 (perna pesada,
exercício limitado pela pegada, exercício só com o peso do corpo) e o limite da
``rationale``. Tudo sem rede: o prompt é renderizado com o mesmo ``coach.prompts``
que o planejador usa.
"""

import re
from collections.abc import Callable
from typing import Any

from coach import prompts
from coach.catalog import Catalog
from coach.domain.plan import RATIONALE_MAX_LENGTH
from coach.planner.planner import plan
from coach.profile.model import AthleteProfile
from coach.progress import NO_HISTORY_TEXT

PROGRESS_TEXT = (
    "Progresso no plano iniciado em 26/10/2026: hoje é 16/11/2026, semana 3 decorrida.\n"
    "Balanço por exercício:\n"
    "- Agachamento livre com barra: 6 treinos, 18/18 séries, estagnado"
)


def _system_of(spy: Any) -> str:
    return str(spy.calls[0]["messages"][0]["content"])


def _section(text: str, title: str) -> str:
    """O texto da seção ``## título`` até a próxima seção de mesmo nível."""
    after = text.split(f"## {title}", 1)[1]
    return " ".join(after.split("\n## ", 1)[0].split())


def test_v5_has_the_two_new_placeholders_beside_the_four_of_v4() -> None:
    template = prompts.load("planner", "v5")
    for placeholder in ("perfil", "catalogo", "plano_exemplo", "erros_anteriores"):
        assert f"${placeholder}" in template, placeholder
    assert "$conhecimento" in template
    assert "$progresso" in template


def test_the_rendered_system_prompt_carries_the_whole_knowledge_base(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v5")
    knowledge = prompts.load("conhecimento_treino", "v1")
    assert knowledge in _system_of(spy)


def test_the_rendered_system_prompt_carries_the_progress_text(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v5", progress=PROGRESS_TEXT)
    assert PROGRESS_TEXT in _system_of(spy)


def test_without_progress_the_prompt_says_there_is_no_training_history(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v5")
    assert "Sem histórico de treino neste plano." in _system_of(spy)
    assert NO_HISTORY_TEXT in _system_of(spy)


def test_no_placeholder_is_left_in_the_rendered_v5(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v5", progress=PROGRESS_TEXT)
    assert re.search(r"\$[a-z_]+", _system_of(spy)) is None


def test_the_retry_prompt_keeps_knowledge_and_progress(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("lixo", "valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v5", progress=PROGRESS_TEXT)
    retry = "\n".join(message["content"] for message in spy.calls[1]["messages"])
    assert prompts.load("conhecimento_treino", "v1") in retry
    assert PROGRESS_TEXT in retry


def test_the_v5_progress_section_says_what_to_do_with_the_progress() -> None:
    section = _section(prompts.load("planner", "v5"), "Seu progresso no plano em vigor")
    assert "estagnado" in section
    assert "mesmo padrão" in section  # troca de variação, não de padrão
    assert "versão curta" in section
    assert "rationale" in section
    assert "nunca passa por cima" in section
    assert "segurança" in section


def test_the_v5_knowledge_section_comes_from_the_placeholder() -> None:
    section = _section(prompts.load("planner", "v5"), "Base de conhecimento")
    assert "$conhecimento" in section


def test_the_rendered_v5_cites_the_rationale_limit_from_the_constant(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v5")
    system = _system_of(spy)
    assert f"{RATIONALE_MAX_LENGTH} caracteres" in system
    assert "frase completa" in system


def test_the_v5_file_does_not_hardcode_the_rationale_limit() -> None:
    """O número vem da constante do domínio, nunca escrito à mão no arquivo do prompt."""
    assert str(RATIONALE_MAX_LENGTH) not in prompts.load("planner", "v5")


def test_the_v5_describes_the_heavy_leg_rule_among_the_balance_rules() -> None:
    section = _section(prompts.load("planner", "v5"), "Regras do mesociclo")
    assert "perna pesada" in section
    assert "joelho e quadril" in section
    assert "dias seguidos" in section
    assert "4 ou mais dias" in section
    assert "força de tronco" in section


def test_the_v5_keeps_grip_limited_exercises_out_of_the_3_to_6_strength_range() -> None:
    template = " ".join(prompts.load("planner", "v5").split())
    assert "pegada" in template
    assert "agachamento taça" in template
    assert "3–6 repetições" in template
    assert "8–12 repetições" in template
    assert "bloco unilateral" in template


def test_the_v5_asks_for_load_in_bodyweight_only_unilateral_exercises() -> None:
    template = " ".join(prompts.load("planner", "v5").split())
    assert "só com o peso do corpo" in template
    assert "terra romeno unilateral" in template
    assert "halter ou kettlebell" in template
    assert "trabalho de equilíbrio" in template


def test_v4_stays_untouched_and_still_renders_without_the_new_placeholders() -> None:
    template = prompts.load("planner", "v4")
    assert "$conhecimento" not in template
    assert "$progresso" not in template


def test_the_v5_keeps_support_work_out_of_the_strength_block() -> None:
    """Na sessão-modelo, o item `forca` diz quais padrões entram nele e o que vai noutro bloco."""
    template = prompts.load("planner", "v5")
    after_forca = template.split("2. **`forca`**", 1)[1]
    item = " ".join(after_forca.split("3. **`unilateral_estabilidade`**", 1)[0].split())
    assert "só de dominante de joelho, dominante de quadril, empurrar e puxar" in item
    for excluded in (
        "panturrilha e tibial",
        "core",
        "glúteo médio",
        "manguito",
        "equilíbrio",
        "mobilidade",
    ):
        assert excluded in item, excluded
    assert "nunca entram no bloco de força" in item
    assert "`prevencao`" in item
    assert "`preparo`" in item
