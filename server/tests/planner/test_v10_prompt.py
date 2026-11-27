"""O ``planner_v10`` (T-189): a ênfase do corpo do perfil e o padrão do planejador.

O ``v10`` parte do ``v9`` com um parágrafo sobre a ênfase (``enfase`` do perfil:
``pernas``, ``equilibrado`` ou ``tronco``). Com ``pernas``, o volume a mais vai no
bloco unilateral e de estabilidade, porque perna pesada no bloco de força não pode
cair em treinos seguidos; o treino sem perna no bloco de força pode ter um básico de
tronco só; e o mesmo básico de tronco não se repete em dois treinos da volta. Com
``tronco``, o espelho. A regra ``regra.enfase`` do validador é a rede de segurança.
"""

from collections.abc import Callable
from string import Template
from typing import Any

from coach import prompts
from coach.catalog import Catalog
from coach.planner.planner import PROMPT_VERSION, plan
from coach.profile.model import AthleteProfile


def _v10() -> str:
    return prompts.load("planner", "v10")


def _emphasis_section() -> str:
    """A seção «Ênfase do corpo» do ``v10``, sozinha e com o espaço normalizado."""
    text = _v10()
    start = text.index("### Ênfase do corpo")
    section = text[start : text.index("\n### ", start)]
    return " ".join(section.split())


def test_v10_keeps_every_placeholder_of_v9() -> None:
    v9 = set(Template(prompts.load("planner", "v9")).get_identifiers())
    v10 = set(Template(_v10()).get_identifiers())
    assert v10 == v9


def test_v10_explains_the_leg_emphasis() -> None:
    section = _emphasis_section()
    # o mínimo do validador, com a conta na mão
    assert "pelo menos 1,2 × as séries de tronco" in section
    # o volume a mais vai no bloco unilateral e de estabilidade, nunca em mais
    # perna pesada no bloco de força: perna pesada não cai em treinos seguidos
    assert "unilateral_estabilidade" in section
    assert "treinos seguidos" in section
    # o treino sem perna no bloco de força pode ter um básico de tronco só, e o
    # mesmo básico de tronco não se repete em dois treinos da volta
    # a frase inteira do parágrafo de pernas: «dois básicos» ou outro treino derrubam o teste,
    # e o «um básico de tronco só» do espelho de tronco não a substitui
    assert (
        "O treino sem perna no bloco `forca` pode ter um básico de tronco só, e o mesmo "
        "básico de tronco não se repete em dois treinos da volta."
    ) in section


def test_v10_explains_the_trunk_emphasis_as_the_mirror() -> None:
    section = _emphasis_section()
    assert "Com `tronco`, o espelho" in section
    assert "pelo menos 1,2 × as de pernas" in section


def test_v10_trunk_emphasis_details_each_instruction() -> None:
    section = _emphasis_section()
    # o volume a mais de tronco vai no bloco de força dos treinos sem perna
    # pesada e no bloco unilateral e de estabilidade
    assert "vai no bloco `forca` dos treinos sem perna pesada" in section
    assert "remadas, desenvolvimentos e afins" in section
    # porque o mesmo padrão pesado não pode cair em treinos seguidos
    assert "o mesmo padrão pesado não pode cair em treinos seguidos" in section
    # o treino com perna pesada no bloco de força pode ter um básico de tronco só
    assert (
        "o treino com perna pesada no bloco `forca` pode ter um básico de tronco só"
        in section
    )
    # e o mesmo básico de perna não se repete em dois treinos da volta
    assert "o mesmo básico de perna não se repete em dois treinos da volta" in section


def test_v10_is_the_default_prompt_version() -> None:
    assert PROMPT_VERSION == "v10"


def test_v10_sends_the_knowledge_v3(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    result = plan(perfil, catalogo, llm=spy, prompt_version="v10")
    assert result.prompt_version == "v10"
    assert result.ok is True
    system = spy.calls[0]["messages"][0]["content"]
    assert "Planejador de mesociclo · v10" in system
    assert prompts.load("conhecimento_treino", "v3") in system
    assert "Base de conhecimento de treino · v2" not in system


def test_the_default_generation_sends_v10_with_the_emphasis(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy)
    system = spy.calls[0]["messages"][0]["content"]
    assert "Planejador de mesociclo · v10" in system
    assert "Ênfase do corpo" in system
    # o $perfil leva a ênfase do corpo ao planejador (T-189)
    assert '"enfase"' in system


# O texto inteiro da seção, revisado pelo arquiteto em 25/11/2026. O v10 é imutável
# (mudar o conteúdo pede um prompt novo, prompts/README.md): qualquer palavra trocada
# em qualquer instrução, de pernas ou de tronco, derruba este teste.
_SECAO_REVISADA = (
    "### Ênfase do corpo: pernas, equilibrado ou tronco O perfil traz `enfase`: a parte "
    "do corpo que ganha mais volume na volta — `pernas`, `tronco` ou `equilibrado` (o "
    "padrão, que vale também sem o campo). Com `equilibrado`, não há regra de ênfase: "
    "planeje pelo equilíbrio de sempre. Com `pernas`, o validador confere "
    "(`regra.enfase`): as séries de pernas da volta (dominante de joelho + dominante de "
    "quadril) ficam em pelo menos 1,2 × as séries de tronco (empurrar + puxar, horizontal"
    " e vertical); a mensagem dele traz a conta e as séries por treino. E o volume a mais"
    " de pernas vai no bloco `unilateral_estabilidade` (búlgaro, afundo, terra "
    "unilateral): perna pesada no bloco `forca` não pode cair em treinos seguidos, então "
    "ela já ocupa os treinos alternados que existem — não ponha perna pesada em mais "
    "treinos. O treino sem perna no bloco `forca` pode ter um básico de tronco só, e o "
    "mesmo básico de tronco não se repete em dois treinos da volta. Com `tronco`, o "
    "espelho: as séries de tronco ficam em pelo menos 1,2 × as de pernas; o volume a mais"
    " de tronco vai no bloco `forca` dos treinos sem perna pesada e no bloco "
    "`unilateral_estabilidade` (remadas, desenvolvimentos e afins), porque o mesmo padrão"
    " pesado não pode cair em treinos seguidos; o treino com perna pesada no bloco "
    "`forca` pode ter um básico de tronco só; e o mesmo básico de perna não se repete em "
    "dois treinos da volta — varie o padrão (joelho num treino, quadril no outro)."
)


def test_v10_emphasis_section_is_exactly_the_reviewed_text() -> None:
    assert _emphasis_section() == _SECAO_REVISADA
