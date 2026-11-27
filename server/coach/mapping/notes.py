"""O formato das notas do plano no wger (SPEC-004, versão 3; o leitor lê também as versões 1 e 2).

O wger não modela bloco, superset, lado, versão do treino nem alternativas; o mapeador escreve tudo
isso no comentário do slot e no comentário da entrada. Este módulo guarda os rótulos e separadores
do formato, as peças que o mapeador usa para escrever e o leitor desses textos.
"""

import re
from collections.abc import Iterable
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from coach.domain.vocab import Block, Implement, WorkoutVersion


class EntrySide(StrEnum):
    """O lado da entrada: um lado só, os dois na mesma série, ou trocando a cada repetição."""

    LEFT = "esquerda"
    RIGHT = "direita"
    EACH_SIDE = "cada_lado"
    ALTERNATING = "alternado"


class FirstSide(StrEnum):
    """O lado que começa, nos exercícios de «cada lado» e nos alternados."""

    LEFT = "esquerda"
    RIGHT = "direita"


class AlternativeNote(BaseModel):
    """Uma alternativa lida do comentário: o nome (talvez encurtado) e o id local no wger."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="Nome em PT-BR, como gravado; pode terminar em «…».")
    exercise: int | None = Field(
        default=None, description="Id local do exercício no wger; a versão 1 não o grava."
    )


class EntryNote(BaseModel):
    """O comentário da entrada, lido."""

    model_config = ConfigDict(frozen=True)

    side: EntrySide | None = Field(default=None, description="O lado; nenhum na versão 1.")
    first_side: FirstSide | None = Field(
        default=None, description="O lado que começa; só com «cada lado» e «alternado»."
    )
    version: WorkoutVersion | None = Field(
        default=None, description="A versão do treino; nenhuma quando o texto está fora do formato."
    )
    implement: Implement | None = Field(
        default=None, description="O implemento; nenhum nas notas da versão 2 e no que não é livre."
    )
    alternatives: tuple[AlternativeNote, ...] = Field(default=(), description="Na ordem gravada.")
    note: str = Field(default="", description="A nota da IA, ou o texto inteiro fora do formato.")


class SlotNote(BaseModel):
    """O comentário do slot, lido: o bloco e a letra do superset."""

    model_config = ConfigDict(frozen=True)

    block: Block | None = Field(default=None, description="Nenhum quando o texto não é um bloco.")
    superset_group: str | None = Field(default=None, description="A letra do superset, se há.")


BLOCK_LABELS: dict[Block, str] = {
    Block.PREP: "Preparo",
    Block.STRENGTH: "Força",
    Block.UNILATERAL_STABILITY: "Unilateral e estabilidade",
    Block.PREVENTION: "Prevenção",
}

VERSION_LABELS: dict[WorkoutVersion, str] = {
    WorkoutVersion.SHORT: "[curta]",
    WorkoutVersion.MEDIUM: "[média]",
    WorkoutVersion.FULL: "[completa]",
}

SIDE_LABELS: dict[EntrySide, str] = {
    EntrySide.LEFT: "Esquerda",
    EntrySide.RIGHT: "Direita",
    EntrySide.EACH_SIDE: "Cada lado",
    EntrySide.ALTERNATING: "Alternado",
}

FIELD_SEPARATOR = " · "
"""Espaço, ponto médio (U+00B7), espaço: separa o lado da versão e o bloco do superset."""
SUPERSET_LABEL = f"{FIELD_SEPARATOR}superset "
IMPLEMENT_SEPARATOR = FIELD_SEPARATOR
"""Separa a versão do implemento: ``[completa] · 2 halteres``."""
ALTERNATIVES_LABEL = " Alt.: "
ALTERNATIVES_JOINER = " ou "
NOTE_SEPARATOR = FIELD_SEPARATOR
"""Separa a nota das alternativas; sem alternativas, a nota vem depois de um espaço só."""
SUPERSET_LETTERS = ("A", "B", "C", "D")

_BLOCKS_BY_LABEL = {label: block for block, label in BLOCK_LABELS.items()}
_VERSIONS_BY_LABEL = {label: version for version, label in VERSION_LABELS.items()}
_SIDES_BY_LABEL = {label: side for side, label in SIDE_LABELS.items()}
_SIDES_WITH_FIRST = (EntrySide.EACH_SIDE, EntrySide.ALTERNATING)


def _choice(labels: Iterable[str]) -> str:
    return "|".join(re.escape(label) for label in labels)


_SLOT = re.compile(
    rf"(?P<block>{_choice(BLOCK_LABELS.values())})"
    rf"(?:{re.escape(SUPERSET_LABEL)}(?P<letter>{_choice(SUPERSET_LETTERS)}))?"
)
_ENTRY_HEAD = re.compile(
    rf"(?:(?P<side>{_choice(SIDE_LABELS.values())})"
    rf"(?:, (?P<first>{_choice(FirstSide)}) antes)?{re.escape(FIELD_SEPARATOR)})?"
    rf"(?P<version>{_choice(VERSION_LABELS.values())})(?= |\Z)"
    rf"(?:{re.escape(IMPLEMENT_SEPARATOR)}(?P<implement>{_choice(Implement)})"
    rf"(?={re.escape(ALTERNATIVES_LABEL)}|{re.escape(NOTE_SEPARATOR)}|\Z))?"
)
_ALTERNATIVE_ID = re.compile(r" \((?P<id>[0-9]+)\)\Z")


def side_prefix(side: EntrySide, first_side: FirstSide | None = None) -> str:
    """O prefixo de lado do comentário da entrada, com o separador.

    ``Esquerda · ``, ``Cada lado, direita antes · ``, ``Alternado, esquerda antes · ``.
    """
    if first_side is not None and side not in _SIDES_WITH_FIRST:
        raise ValueError(f"o lado «{side}» não tem lado que começa")
    start = f", {first_side} antes" if first_side is not None else ""
    return f"{SIDE_LABELS[side]}{start}{FIELD_SEPARATOR}"


def implement_suffix(implement: Implement | None) -> str:
    """O implemento no comentário da entrada, com o separador: `` · 2 halteres``; nada sem ele."""
    return f"{IMPLEMENT_SEPARATOR}{implement}" if implement is not None else ""


def name_breaks_the_format(name: str) -> bool:
    """Se o nome de uma alternativa impede o leitor de separar as alternativas e a nota.

    Recusa « ou » e « · » em qualquer ponto, inclusive colados no começo ou no fim do nome (onde
    encostam no « ou » vizinho ou no « (id)»), e « (dígitos)» no fim.
    """
    padded = f" {name} "
    return (
        ALTERNATIVES_JOINER in padded
        or FIELD_SEPARATOR in padded
        or _ALTERNATIVE_ID.search(name) is not None
    )


def parse_slot_comment(text: str) -> SlotNote:
    """Lê o comentário do slot: ``bloco [ " · superset " letra ]``."""
    match = _SLOT.fullmatch(text)
    if match is None:
        return SlotNote()
    return SlotNote(block=_BLOCKS_BY_LABEL[match["block"]], superset_group=match["letter"])


def parse_entry_comment(text: str) -> EntryNote:
    """Lê o comentário da entrada; texto fora do formato vira a nota inteira, sem erro.

    ``[ lado " · " ] versão [ " · " implemento ] [ " Alt.: " alt [ " ou " alt ] ] [ sep nota ]``:
    o lado só vale com a versão logo depois; sem versão reconhecida, nada é lido além da nota. O
    implemento só é lido logo depois da versão; nas versões 1 e 2 ele não existe.
    """
    match = _ENTRY_HEAD.match(text)
    if match is None:
        return EntryNote(note=text)
    side = _SIDES_BY_LABEL[match["side"]] if match["side"] else None
    first_side = FirstSide(match["first"]) if match["first"] else None
    if first_side is not None and side not in _SIDES_WITH_FIRST:
        return EntryNote(note=text)
    version = _VERSIONS_BY_LABEL[match["version"]]
    implement = Implement(match["implement"]) if match["implement"] else None
    rest = text[match.end() :]
    if not rest.startswith(ALTERNATIVES_LABEL):
        # Com implemento, a nota vem depois de « · »; sem ele (versões 1 e 2), depois de um espaço.
        skip = len(NOTE_SEPARATOR) if implement is not None else 1
        return EntryNote(
            side=side, first_side=first_side, version=version, implement=implement, note=rest[skip:]
        )
    listed, _, note = rest[len(ALTERNATIVES_LABEL) :].partition(NOTE_SEPARATOR)
    return EntryNote(
        side=side,
        first_side=first_side,
        version=version,
        implement=implement,
        alternatives=tuple(_alternative(item) for item in listed.split(ALTERNATIVES_JOINER)),
        note=note,
    )


def _alternative(text: str) -> AlternativeNote:
    match = _ALTERNATIVE_ID.search(text)
    if match is None:
        return AlternativeNote(name=text)
    return AlternativeNote(name=text[: match.start()], exercise=int(match["id"]))
