"""Leitura dos comentários do slot e da entrada (SPEC-004): a tabela do aceite do T-103.

A tabela é a mesma do repositório do app; cada linha vira um caso, com os campos escritos à mão.
"""

import pytest

from coach.domain.vocab import Block, Implement, WorkoutVersion
from coach.mapping.notes import (
    AlternativeNote,
    EntryNote,
    EntrySide,
    FirstSide,
    parse_entry_comment,
    parse_slot_comment,
)

SHORT = WorkoutVersion.SHORT
MEDIUM = WorkoutVersion.MEDIUM
FULL = WorkoutVersion.FULL


def _alt(name: str, exercise: int | None = None) -> AlternativeNote:
    return AlternativeNote(name=name, exercise=exercise)


TABLE: list[tuple[str, EntryNote]] = [
    # 1
    ("[curta]", EntryNote(version=SHORT)),
    # 2
    (
        "[curta] Ativação de glúteo, sem carga.",
        EntryNote(version=SHORT, note="Ativação de glúteo, sem carga."),
    ),
    # 3
    (
        "[curta] Alt.: Agachamento taça com halter",
        EntryNote(version=SHORT, alternatives=(_alt("Agachamento taça com halter"),)),
    ),
    # 4
    (
        "[média] Alt.: Remada sentada na polia ou Remada unilateral com halteres",
        EntryNote(
            version=MEDIUM,
            alternatives=(
                _alt("Remada sentada na polia"),
                _alt("Remada unilateral com halteres"),
            ),
        ),
    ),
    # 5
    (
        "[completa] Alt.: Rotação externa deitado · "
        "Carga leve; também serve de ativação de escápulas.",
        EntryNote(
            version=FULL,
            alternatives=(_alt("Rotação externa deitado"),),
            note="Carga leve; também serve de ativação de escápulas.",
        ),
    ),
    # 6
    (
        "[curta] Alt.: Agachamento taça com halter (412)",
        EntryNote(version=SHORT, alternatives=(_alt("Agachamento taça com halter", 412),)),
    ),
    # 7
    (
        "Esquerda · [completa] Alt.: Agachamento em passada com halteres (305)",
        EntryNote(
            side=EntrySide.LEFT,
            version=FULL,
            alternatives=(_alt("Agachamento em passada com halteres", 305),),
        ),
    ),
    # 8
    (
        "Cada lado · [curta] Ativação de glúteo, sem carga.",
        EntryNote(side=EntrySide.EACH_SIDE, version=SHORT, note="Ativação de glúteo, sem carga."),
    ),
    # 9
    (
        "Direita · [completa] Alt.: Agachamento búlgaro com ap… (988) "
        "ou Agachamento em passada com ha… (305)",
        EntryNote(
            side=EntrySide.RIGHT,
            version=FULL,
            alternatives=(
                _alt("Agachamento búlgaro com ap…", 988),
                _alt("Agachamento em passada com ha…", 305),
            ),
        ),
    ),
    # 10
    (
        "[média] Alt.: Desenvolvimento em pé com barra (77) · "
        "Ombro com cuidado: amplitude confortável, carg…",
        EntryNote(
            version=MEDIUM,
            alternatives=(_alt("Desenvolvimento em pé com barra", 77),),
            note="Ombro com cuidado: amplitude confortável, carg…",
        ),
    ),
    # 11
    ("Minha anotação qualquer", EntryNote(note="Minha anotação qualquer")),
    # 12
    ("", EntryNote()),
    # 13
    (
        "Cada lado, esquerda antes · [curta] Ativação de glúteo, sem carga.",
        EntryNote(
            side=EntrySide.EACH_SIDE,
            first_side=FirstSide.LEFT,
            version=SHORT,
            note="Ativação de glúteo, sem carga.",
        ),
    ),
    # 14
    (
        "Alternado, direita antes · [completa] Alt.: Agachamento búlgaro com apoio no banco (988)",
        EntryNote(
            side=EntrySide.ALTERNATING,
            first_side=FirstSide.RIGHT,
            version=FULL,
            alternatives=(_alt("Agachamento búlgaro com apoio no banco", 988),),
        ),
    ),
    # 15
    ("Alternado · [completa]", EntryNote(side=EntrySide.ALTERNATING, version=FULL)),
    # 16
    ("[completa] · 2 halteres", EntryNote(version=FULL, implement=Implement.TWO_DUMBBELLS)),
    # 17
    (
        "Esquerda · [completa] · 1 halter Alt.: Remada unilateral com um halter (305)",
        EntryNote(
            side=EntrySide.LEFT,
            version=FULL,
            implement=Implement.ONE_DUMBBELL,
            alternatives=(_alt("Remada unilateral com um halter", 305),),
        ),
    ),
    # 18
    (
        "[média] · barra · Ombro com cuidado: amplitude confortável.",
        EntryNote(
            version=MEDIUM,
            implement=Implement.BARBELL,
            note="Ombro com cuidado: amplitude confortável.",
        ),
    ),
    # 19
    (
        "[completa] Rotação externa devagar, sem carga.",
        EntryNote(version=FULL, note="Rotação externa devagar, sem carga."),
    ),
]


@pytest.mark.parametrize(
    ("text", "expected"), TABLE, ids=[f"linha-{n:02d}" for n in range(1, len(TABLE) + 1)]
)
def test_entry_comment_reads_the_acceptance_table_row(text: str, expected: EntryNote) -> None:
    assert parse_entry_comment(text) == expected


VERSION_TWO_ROWS = [*TABLE[:15], TABLE[18]]
"""As linhas 1 a 15 e a 19 são notas da versão 1 ou 2: não têm implemento."""


@pytest.mark.parametrize(
    ("text", "expected"),
    VERSION_TWO_ROWS,
    ids=[f"linha-{n:02d}" for n in [*range(1, 16), 19]],
)
def test_the_reader_still_reads_version_two_notes(text: str, expected: EntryNote) -> None:
    note = parse_entry_comment(text)

    assert note == expected
    assert note.implement is None


@pytest.mark.parametrize("implement", list(Implement))
def test_the_reader_reads_each_implement_after_the_version(implement: Implement) -> None:
    assert parse_entry_comment(f"[curta] · {implement.value}") == EntryNote(
        version=SHORT, implement=implement
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Nota da versão 2 que começa com o nome de um implemento: é nota, não implemento.
        ("[curta] barra baixa no ombro", EntryNote(version=SHORT, note="barra baixa no ombro")),
        # Depois das alternativas, « · barra » e vizinhos são nota (SPEC-004 § O formato).
        (
            "[curta] Alt.: Remada sentada na polia (12) · barra no rack",
            EntryNote(
                version=SHORT,
                alternatives=(_alt("Remada sentada na polia", 12),),
                note="barra no rack",
            ),
        ),
        # O implemento é uma palavra inteira: «barras» não é «barra».
        ("[curta] · barras no rack", EntryNote(version=SHORT, note="· barras no rack")),
        # Implemento que não está no vocabulário não é lido.
        ("[curta] · 3 halteres", EntryNote(version=SHORT, note="· 3 halteres")),
    ],
)
def test_the_implement_is_only_read_in_its_place_in_the_grammar(
    text: str, expected: EntryNote
) -> None:
    assert parse_entry_comment(text) == expected


def test_after_the_implement_the_alternatives_come_after_a_single_space_not_a_dot() -> None:
    # Decisão do arquiteto (carona da revisão do T-177): « Alt.: » com espaço simples depois do
    # implemento (exemplo 17), nunca « · Alt.: »: com o ponto médio, «Alt.:» já é a nota.
    note = parse_entry_comment("[completa] · 2 halteres · Alt.: Remada sentada na polia (12)")

    assert note == EntryNote(
        version=FULL,
        implement=Implement.TWO_DUMBBELLS,
        note="Alt.: Remada sentada na polia (12)",
    )


@pytest.mark.parametrize(
    "text",
    [
        "Cada lado, · [curta]",
        "Esquerda, esquerda antes · [curta]",
        "Ambos · [média] Alt.: Remada sentada na polia (12)",
        "Esquerda · sem versão nenhuma",
    ],
)
def test_unknown_side_prefix_becomes_the_note(text: str) -> None:
    assert parse_entry_comment(text) == EntryNote(note=text)


@pytest.mark.parametrize(
    ("text", "block", "letter"),
    [
        ("Preparo", Block.PREP, None),
        ("Força", Block.STRENGTH, None),
        ("Unilateral e estabilidade · superset A", Block.UNILATERAL_STABILITY, "A"),
        ("Prevenção · superset D", Block.PREVENTION, "D"),
        ("Força · superset E", None, None),
        ("Aquecimento", None, None),
        ("", None, None),
    ],
)
def test_slot_comment_block_and_superset(
    text: str, block: Block | None, letter: str | None
) -> None:
    slot = parse_slot_comment(text)

    assert (slot.block, slot.superset_group) == (block, letter)
