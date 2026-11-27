"""Casos pontuais do mapeamento: nome da rotina, início fora da segunda, entradas inválidas e as
notas da versão 2 (SPEC-004): lado, exercício por lado, número da alternativa e o limite de 100."""

import itertools
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.plan import ExercisePrescription, MesocyclePlan
from coach.domain.vocab import Block, Implement, Laterality, Side, WorkoutVersion
from coach.mapping.draft import ENTRY_COMMENT_MAX_LENGTH, EntryDraft, RoutineDraft
from coach.mapping.mapper import DEFAULT_CATALOG_PATH, VERSION_LABELS, to_draft, validate_draft
from coach.mapping.notes import parse_entry_comment


def test_routine_name_is_mesocycle_number_and_start_date(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    assert to_draft(plan, exercise_ids, start, number=1).name == "Mesociclo 1 · 09/11/2026"
    assert to_draft(plan, exercise_ids, start, number=42).name == "Mesociclo 42 · 09/11/2026"


@pytest.mark.parametrize("number", [0, -1, 100])
def test_mesocycle_number_outside_the_name_limit_is_refused(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, number: int
) -> None:
    with pytest.raises(ValueError, match="número do mesociclo"):
        to_draft(plan, exercise_ids, start, number=number)


@pytest.mark.parametrize(
    ("progression_weeks", "turns"),
    [(4, 5), (5, 6), (6, 7)],
)
def test_the_routine_description_says_how_many_turns_the_mesocycle_has(
    plan: MesocyclePlan,
    exercise_ids: dict[UUID, int],
    start: date,
    progression_weeks: int,
    turns: int,
) -> None:
    changed = plan.model_copy(update={"progression_weeks": progression_weeks})

    draft = to_draft(changed, exercise_ids, start, number=1)

    # Voltas = progressão + 1 de recalibração (oráculo do plano de testes do T-181).
    assert draft.description.startswith(f"Voltas: {turns}\n")


def test_the_rest_of_the_description_is_kept(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    draft = to_draft(plan, exercise_ids, start, number=1)

    assert draft.description == (
        "Voltas: 6\n"
        "Mesociclo de 5 voltas de progressão + 1 de recalibração (volta 6, metade das séries), "
        "com 3 treinos em sequência: o próximo é o seguinte ao último feito. Gerado pelo Coach."
    )


def test_the_routine_has_only_training_days_in_order(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int]
) -> None:
    # começa numa quarta de propósito: a sequência não depende do dia da semana do início
    wednesday = date(2026, 11, 11)

    draft = to_draft(plan, exercise_ids, wednesday, number=2, workouts_per_week=5)

    assert [day.order for day in draft.days] == [1, 2, 3]
    assert [day.name for day in draft.days] == ["Treino A", "Treino B", "Treino C"]
    assert [day.payload(routine=1)["is_rest"] for day in draft.days] == [False, False, False]
    for day, day_plan in zip(draft.days, plan.days, strict=True):
        first_entry = day.slots[0].entries[0]
        assert first_entry.exercise == exercise_ids[day_plan.exercises[0].exercise_id]


@pytest.mark.parametrize(
    ("workouts_per_week", "end"),
    [
        # 6 voltas × 3 treinos = 18 treinos; a 4 por semana, 4,5 → 5 semanas; + 2 de folga = 7
        # semanas: de 11/11/2026 a 29/12/2026
        (4, date(2026, 12, 29)),
        # 18 treinos a 3 por semana = 6 semanas; + 2 de folga = 8 semanas: até 05/01/2027
        (3, date(2027, 1, 5)),
        # 18 treinos a 2 por semana = 9 semanas; + 2 de folga = 11 semanas: até 26/01/2027
        (2, date(2027, 1, 26)),
    ],
)
def test_the_routine_end_date_covers_the_turns_with_two_weeks_of_slack(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], workouts_per_week: int, end: date
) -> None:
    wednesday = date(2026, 11, 11)

    draft = to_draft(plan, exercise_ids, wednesday, number=2, workouts_per_week=workouts_per_week)

    assert draft.start == wednesday
    assert draft.end == end


def test_exercise_without_local_id_is_refused_with_its_uuid(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    missing = next(iter(exercise_ids))
    partial = {uuid: local for uuid, local in exercise_ids.items() if uuid != missing}

    with pytest.raises(ValueError, match=str(missing)):
        to_draft(plan, partial, start, number=1)


def test_start_must_be_a_calendar_date_not_a_datetime(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int]
) -> None:
    moment = datetime(2026, 11, 9, 8, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))

    with pytest.raises(TypeError, match="data"):
        to_draft(plan, exercise_ids, moment, number=1)


def test_long_notes_are_cut_to_the_wger_entry_comment_limit(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    long_notes = "Tronco alto e quadril alinhado; " * 6
    day = plan.days[0]
    exercises = (
        day.exercises[0].model_copy(
            update={"notes": long_notes[:200], "alternatives": (BALANCE_EYES_CLOSED,)}
        ),
    )
    changed = plan.model_copy(
        update={"days": (day.model_copy(update={"exercises": exercises}),) + plan.days[1:]}
    )

    entry = to_draft(changed, exercise_ids, start, number=1).days[0].slots[0].entries[0]

    prefix = (
        "Cada lado, esquerda antes · [curta] Alt.: Equilíbrio em um apoio com olhos fechados (108)"
        " · "
    )
    assert len(entry.comment) == ENTRY_COMMENT_MAX_LENGTH
    assert entry.comment.startswith(prefix)
    assert entry.comment.endswith("…")
    assert long_notes.startswith(entry.comment[len(prefix) : -1])


def test_entry_comment_starts_with_version_and_names_alternatives_in_pt_br(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    monday = to_draft(plan, exercise_ids, start, number=1).days[0]
    entries = [entry for slot in monday.slots for entry in slot.entries]

    # O preparo não tem alternativa: só a versão e a nota.
    assert entries[0].comment == (
        "Cada lado, esquerda antes · [curta] Apoio unipodal com olhos abertos."
    )
    assert entries[1].comment == "Cada lado, esquerda antes · [curta]"
    assert entries[2].comment == "[curta] Alt.: Agachamento taça com um halter (120)"
    assert entries[3].comment == (
        "[média] Alt.: Supino reto com barra (121) ou Supino no chão com dois halteres (122)"
    )
    # O exercício do terra unilateral vira as entradas 4 e 5: um por lado.
    assert entries[4].comment == (
        "Esquerda · [completa] Alt.: Terra romeno unilateral com peso corporal (123)"
    )


@pytest.mark.parametrize(
    ("version", "notes", "expected"),
    [
        (WorkoutVersion.SHORT, "", "Cada lado, esquerda antes · [curta]"),
        (WorkoutVersion.MEDIUM, "", "Cada lado, esquerda antes · [média]"),
        (WorkoutVersion.FULL, "", "Cada lado, esquerda antes · [completa]"),
        (
            WorkoutVersion.MEDIUM,
            "Controle na descida.",
            "Cada lado, esquerda antes · [média] Controle na descida.",
        ),
    ],
)
def test_exercise_without_alternatives_has_only_version_and_optional_note(
    plan: MesocyclePlan,
    exercise_ids: dict[UUID, int],
    start: date,
    version: WorkoutVersion,
    notes: str,
    expected: str,
) -> None:
    day = plan.days[0]
    exercise = day.exercises[0].model_copy(
        update={"version": version, "alternatives": (), "notes": notes}
    )
    changed = plan.model_copy(
        update={"days": (day.model_copy(update={"exercises": (exercise,)}),) + plan.days[1:]}
    )

    entry = to_draft(changed, exercise_ids, start, number=1).days[0].slots[0].entries[0]

    assert entry.comment == expected


def test_truncation_preserves_version_and_alternatives_when_no_room_for_note(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    day = plan.days[0]
    alt_1 = UUID("a2f5b6ef-b780-49c0-8d96-fdaff23e27ce")  # Agachamento livre com barra (27)
    alt_2 = UUID("d677de4c-5bd9-412a-91f1-857116a666a2")  # Agachamento frontal com barra (29)
    alt_41 = BALANCE_EYES_CLOSED  # Equilíbrio em um apoio ... (41), id 108
    alt_37 = plan.days[2].exercises[6].alternatives[0]  # Rotação externa deitado ... (37), id 134
    # Com os ids, 10 + 7 + (41 + 6) + 4 + (37 + 6) = 111 caracteres: os nomes encurtam para
    # 34 e 33 (67 de orçamento) e a nota sai.
    exercise_exact = day.exercises[2].model_copy(
        update={
            "version": WorkoutVersion.FULL,
            "alternatives": (alt_41, alt_37),
            "notes": "Nota da IA que não cabe mais.",
        }
    )
    exercise_with_room = day.exercises[2].model_copy(
        update={
            "version": WorkoutVersion.SHORT,
            "alternatives": (alt_1, alt_2),
            "notes": "Joelhos alinhados com a ponta dos pés durante toda a subida.",
        }
    )
    changed = plan.model_copy(
        update={
            "days": (day.model_copy(update={"exercises": (exercise_exact, exercise_with_room)}),)
            + plan.days[1:]
        }
    )

    ids = {**exercise_ids, alt_1: 901, alt_2: 902}
    slots = to_draft(changed, ids, start, number=1).days[0].slots
    comment_exact = slots[0].entries[0].comment
    comment_cut = slots[1].entries[0].comment

    assert comment_exact == (
        "[completa] Alt.: Equilíbrio em um apoio com olhos … (108) "
        "ou Rotação externa deitado com um h… (134)"
    )
    assert len(comment_exact) == ENTRY_COMMENT_MAX_LENGTH
    assert comment_cut.startswith(
        "[curta] Alt.: Agachamento livre com barra (901) ou Agachamento frontal com barra (902) · "
    )
    assert comment_cut.endswith("…")
    assert len(comment_cut) == ENTRY_COMMENT_MAX_LENGTH


def test_slots_keep_block_order_and_plan_priority_order(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    draft = to_draft(plan, exercise_ids, start, number=1)
    by_order = {day.order: day for day in draft.days}
    order = {"[curta]": 0, "[média]": 1, "[completa]": 2}

    for day_plan in plan.days:
        entries = [entry for slot in by_order[day_plan.position].slots for entry in slot.entries]
        # As duas entradas de um exercício feito por lado vêm seguidas: contam uma vez na ordem.
        assert [exercise for exercise, _ in itertools.groupby(e.exercise for e in entries)] == [
            exercise_ids[ex.exercise_id] for ex in day_plan.exercises
        ]
        versions = [VERSION_LABELS[parse_entry_comment(e.comment).version] for e in entries]
        assert all(v in order for v in versions)
        assert [order[v] for v in versions] == sorted(order[v] for v in versions)


# --- Notas da versão 2 (T-103) -------------------------------------------------------------------

OPEN_BOOK = UUID("164b83aa-195e-4eed-b820-b81df950d9bb")
"""«Rotação torácica (livro aberto) ajoelhado ao lado da parede»: 59 caracteres."""
BALANCE_EYES_CLOSED = UUID("f9880802-e5bd-4143-97f6-d0ee82ba9dd2")
"""«Equilíbrio em um apoio com olhos fechados», id 108: o exemplo não dá alternativa ao preparo
(prompts/planner_v9.md); os testes do comentário põem esta no equilíbrio do Treino A."""
BIRD_DOG = UUID("6349365e-e901-4280-a1b7-65734986f47d")
"""Alternado no catálogo (T-131): troca de lado a cada repetição."""
BIRD_DOG_ID = 900
WEEKS = 6
"""O exemplo tem 5 semanas de progressão e a de recalibração: 6 iterações."""
EVERY_WEEK = range(1, WEEKS + 1)


def _one_day(plan: MesocyclePlan, *exercises: ExercisePrescription) -> MesocyclePlan:
    """O plano com um treino só (o Treino A do exemplo), com estes exercícios."""
    day = plan.days[0]
    return plan.model_copy(update={"days": (day.model_copy(update={"exercises": exercises}),)})


def _monday(plan: MesocyclePlan, index: int, **update: object) -> ExercisePrescription:
    return plan.days[0].exercises[index].model_copy(update=update)


def _entries(draft: RoutineDraft) -> list[EntryDraft]:
    """As entradas do primeiro dia de treino, na ordem dos slots."""
    day = draft.days[0]
    return [entry for slot in day.slots for entry in slot.entries]


def _by_iteration(entry: EntryDraft, kind: str) -> dict[int, int | float]:
    return {c.iteration: c.value for c in entry.configs if str(c.kind) == kind}


def _unilateral(plan: MesocyclePlan, block: Block, side: Side) -> ExercisePrescription:
    """O terra unilateral do bloco de estabilidade do Treino A (id 105), sem alternativa e sem
    nota."""
    return _monday(
        plan, 4, block=block, starting_side=side, alternatives=(), notes="", superset_group=""
    )


def _calf_raise() -> UUID:
    """«Panturrilha sentada com dois halteres no banco…»: o nome mais longo do catálogo (66)."""
    catalog = load_catalog(DEFAULT_CATALOG_PATH)
    return next(
        e.uuid for e in catalog if e.name.startswith("Panturrilha sentada com dois halteres")
    )


@pytest.mark.parametrize("block", [Block.STRENGTH, Block.UNILATERAL_STABILITY])
def test_unilateral_in_the_strength_blocks_becomes_two_entries(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, block: Block
) -> None:
    left_first = _monday(plan, 4, block=block, starting_side=Side.LEFT)
    right_first = _monday(plan, 4, block=block, starting_side=Side.RIGHT)

    left = _entries(to_draft(_one_day(plan, left_first), exercise_ids, start, number=1))
    right = _entries(to_draft(_one_day(plan, right_first), exercise_ids, start, number=1))

    assert [(e.order, e.exercise, e.comment) for e in left] == [
        (1, 105, "Esquerda · [completa] Alt.: Terra romeno unilateral com peso corporal (123)"),
        (2, 105, "Direita · [completa] Alt.: Terra romeno unilateral com peso corporal (123)"),
    ]
    assert [(e.order, e.exercise, e.comment) for e in right] == [
        (1, 105, "Direita · [completa] Alt.: Terra romeno unilateral com peso corporal (123)"),
        (2, 105, "Esquerda · [completa] Alt.: Terra romeno unilateral com peso corporal (123)"),
    ]


def test_first_side_has_no_rest_and_second_has_the_plan_rest(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    exercise = _unilateral(plan, Block.UNILATERAL_STABILITY, Side.LEFT).model_copy(
        update={"rest_seconds": 75}
    )

    first, second = _entries(to_draft(_one_day(plan, exercise), exercise_ids, start, number=1))

    assert _by_iteration(first, "rest") == {1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0}
    assert _by_iteration(second, "rest") == {1: 75, 2: 75, 3: 75, 4: 75, 5: 75, 6: 75}


def test_both_sides_get_half_the_sets_in_the_recalibration_week(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    exercise = _unilateral(plan, Block.STRENGTH, Side.RIGHT).model_copy(
        update={"sets": 5, "range_min": 8, "range_max": 12, "target_rir": 2}
    )

    entries = _entries(to_draft(_one_day(plan, exercise), exercise_ids, start, number=1))

    assert len(entries) == 2
    for entry in entries:
        assert _by_iteration(entry, "sets") == {1: 5, 2: 5, 3: 5, 4: 5, 5: 5, 6: 3}
        assert _by_iteration(entry, "repetitions") == dict.fromkeys(EVERY_WEEK, 8)
        assert _by_iteration(entry, "max-repetitions") == dict.fromkeys(EVERY_WEEK, 12)
        assert _by_iteration(entry, "rir") == dict.fromkeys(EVERY_WEEK, 2)


def test_unilateral_in_prep_and_prevention_stays_one_entry_marked_each_side(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    prep = _monday(
        plan,
        0,
        starting_side=Side.LEFT,
        rest_seconds=20,
        notes="",
        alternatives=(BALANCE_EYES_CLOSED,),
    )
    # A rotação externa de ombro, unilateral de prevenção, é do Treino C (id 118).
    shoulder_rotation = plan.days[2].exercises[6]
    lying_rotation = shoulder_rotation.alternatives[0]
    prevention = shoulder_rotation.model_copy(
        update={"starting_side": Side.RIGHT, "alternatives": (lying_rotation,), "notes": ""}
    )

    prep_entries = _entries(to_draft(_one_day(plan, prep), exercise_ids, start, number=1))
    prevention_entries = _entries(
        to_draft(_one_day(plan, prevention), exercise_ids, start, number=1)
    )

    assert [e.comment for e in prep_entries] == [
        "Cada lado, esquerda antes · [curta] Alt.: Equilíbrio em um apoio com olhos fechados (108)"
    ]
    assert _by_iteration(prep_entries[0], "rest") == dict.fromkeys(EVERY_WEEK, 20)
    assert [e.comment for e in prevention_entries] == [
        "Cada lado, direita antes · [completa] "
        "Alt.: Rotação externa deitado com um halter (134)"
    ]
    assert _by_iteration(prevention_entries[0], "rest") == dict.fromkeys(EVERY_WEEK, 30)


@pytest.mark.parametrize("block", [Block.UNILATERAL_STABILITY, Block.PREP])
def test_alternating_exercise_stays_one_entry_in_any_block(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, block: Block
) -> None:
    bird_dog = _unilateral(plan, block, Side.LEFT).model_copy(
        update={"exercise_id": BIRD_DOG, "rest_seconds": 40}
    )
    ids = {**exercise_ids, BIRD_DOG: BIRD_DOG_ID}
    catalog = load_catalog(DEFAULT_CATALOG_PATH)

    entries = _entries(to_draft(_one_day(plan, bird_dog), ids, start, number=1, catalog=catalog))

    assert [(e.exercise, e.comment) for e in entries] == [
        (BIRD_DOG_ID, "Alternado, esquerda antes · [completa]")
    ]
    assert _by_iteration(entries[0], "rest") == dict.fromkeys(EVERY_WEEK, 40)


def test_alternating_exercise_starting_on_the_right_says_so(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    bird_dog = _unilateral(plan, Block.STRENGTH, Side.RIGHT).model_copy(
        update={"exercise_id": BIRD_DOG}
    )
    ids = {**exercise_ids, BIRD_DOG: BIRD_DOG_ID}
    catalog = load_catalog(DEFAULT_CATALOG_PATH)

    entries = _entries(to_draft(_one_day(plan, bird_dog), ids, start, number=1, catalog=catalog))

    assert [e.comment for e in entries] == ["Alternado, direita antes · [completa]"]


@pytest.mark.parametrize(
    "without_bird_dog", [False, True], ids=["sem-catalogo", "fora-do-catalogo"]
)
def test_without_catalog_no_exercise_is_alternating(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, without_bird_dog: bool
) -> None:
    catalog = (
        Catalog([e for e in load_catalog(DEFAULT_CATALOG_PATH) if e.uuid != BIRD_DOG])
        if without_bird_dog
        else None
    )
    ids = {**exercise_ids, BIRD_DOG: BIRD_DOG_ID}
    strength = _unilateral(plan, Block.UNILATERAL_STABILITY, Side.LEFT).model_copy(
        update={"exercise_id": BIRD_DOG}
    )
    prep = strength.model_copy(update={"block": Block.PREP})

    split = _entries(to_draft(_one_day(plan, strength), ids, start, number=1, catalog=catalog))
    single = _entries(to_draft(_one_day(plan, prep), ids, start, number=1, catalog=catalog))

    assert [e.comment for e in split] == ["Esquerda · [completa]", "Direita · [completa]"]
    assert [e.comment for e in single] == ["Cada lado, esquerda antes · [completa]"]


def test_bilateral_has_no_side_prefix(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    squat = _monday(plan, 2)
    assert (squat.laterality, squat.starting_side) == (Laterality.BILATERAL, Side.BOTH)

    entries = _entries(to_draft(_one_day(plan, squat), exercise_ids, start, number=1))

    assert [(e.exercise, e.comment) for e in entries] == [
        (103, "[curta] Alt.: Agachamento taça com um halter (120)")
    ]
    assert _by_iteration(entries[0], "rest") == dict.fromkeys(EVERY_WEEK, 150)


def test_alternatives_carry_the_wger_id(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    bench = _monday(plan, 3)
    first, second = bench.alternatives
    ids = {**exercise_ids, first: 7, second: 43210}

    entries = _entries(to_draft(_one_day(plan, bench), ids, start, number=1))

    assert [e.comment for e in entries] == [
        "[média] Alt.: Supino reto com barra (7) ou Supino no chão com dois halteres (43210)"
    ]


def test_alternative_without_id_is_an_error(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    bench = _monday(plan, 3)
    missing = bench.alternatives[1]
    partial = {uuid: local for uuid, local in exercise_ids.items() if uuid != missing}

    with pytest.raises(ValueError, match=str(missing)):
        to_draft(_one_day(plan, bench), partial, start, number=1)


def test_split_entries_stay_together_inside_a_superset(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    bilateral = _monday(
        plan, 2, block=Block.UNILATERAL_STABILITY, superset_group="A", alternatives=()
    )
    right_first = _monday(
        plan, 4, starting_side=Side.RIGHT, alternatives=(), notes="", superset_group="A"
    )
    left_first = _monday(
        plan, 5, starting_side=Side.LEFT, alternatives=(), notes="", superset_group="A"
    )

    draft = to_draft(
        _one_day(plan, bilateral, right_first, left_first), exercise_ids, start, number=1
    )
    (slot,) = draft.days[0].slots

    assert slot.comment == "Unilateral e estabilidade · superset A"
    assert [(e.order, e.exercise, e.comment) for e in slot.entries] == [
        (1, 103, "[curta]"),
        (2, 105, "Direita · [completa]"),
        (3, 105, "Esquerda · [completa]"),
        (4, 106, "Esquerda · [completa]"),
        (5, 106, "Direita · [completa]"),
    ]


def test_comment_never_passes_100_and_keeps_side_version_and_ids(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    calf = _calf_raise()
    thoracic = OPEN_BOOK  # 59 caracteres
    worst = _monday(
        plan,
        0,
        version=WorkoutVersion.FULL,
        alternatives=(calf, thoracic),
        notes="Joelho da frente alinhado com o pé; " * 5,
    )
    ids = {**exercise_ids, calf: 98765, thoracic: 43210}

    (entry,) = _entries(to_draft(_one_day(plan, worst), ids, start, number=1))

    # 28 + 10 + 7 = 45 fixos; os dois ids e o « ou » somam 20; sobram 35 para os nomes (61 e 59):
    # 18 e 17, contando o «…». A nota é a primeira a sair.
    assert entry.comment == (
        "Cada lado, esquerda antes · [completa] Alt.: Panturrilha senta… (98765) "
        "ou Rotação torácica… (43210)"
    )
    assert len(entry.comment) == ENTRY_COMMENT_MAX_LENGTH


WORST_NOTES = "Joelho da frente alinhado com o pé; " * 5


@pytest.mark.parametrize(
    ("exercise_of", "prefixes"),
    [
        pytest.param(lambda plan: _monday(plan, 2), [""], id="bilateral"),
        pytest.param(
            lambda plan: _unilateral(plan, Block.PREP, Side.LEFT),
            ["Cada lado, esquerda antes · "],
            id="cada-lado",
        ),
        pytest.param(
            lambda plan: _unilateral(plan, Block.UNILATERAL_STABILITY, Side.LEFT).model_copy(
                update={"exercise_id": BIRD_DOG}
            ),
            ["Alternado, esquerda antes · "],
            id="alternado",
        ),
        pytest.param(
            lambda plan: _unilateral(plan, Block.STRENGTH, Side.LEFT),
            ["Esquerda · ", "Direita · "],
            id="por-lado",
        ),
    ],
)
def test_comment_never_passes_100_whatever_the_side_kind(
    plan: MesocyclePlan,
    exercise_ids: dict[UUID, int],
    start: date,
    exercise_of: Callable[[MesocyclePlan], ExercisePrescription],
    prefixes: list[str],
) -> None:
    calf = _calf_raise()
    thoracic = OPEN_BOOK
    exercise = exercise_of(plan).model_copy(
        update={
            "version": WorkoutVersion.FULL,
            "alternatives": (calf, thoracic),
            "notes": WORST_NOTES,
        }
    )
    ids = {**exercise_ids, BIRD_DOG: BIRD_DOG_ID, calf: 98765, thoracic: 43210}
    catalog = load_catalog(DEFAULT_CATALOG_PATH)

    entries = _entries(to_draft(_one_day(plan, exercise), ids, start, number=1, catalog=catalog))

    assert len(entries) == len(prefixes)
    for entry, prefix in zip(entries, prefixes, strict=True):
        assert len(entry.comment) <= ENTRY_COMMENT_MAX_LENGTH
        assert entry.comment.startswith(f"{prefix}[completa] Alt.: Panturrilha")
        assert "(98765) ou " in entry.comment
        assert entry.comment.endswith("(43210)")
    # O corte usa o espaço do prefixo mais longo: o comentário de quem tem o prefixo mais longo
    # chega a 100; o outro lado, com prefixo mais curto, tem o mesmo corpo e sobra um caractere.
    assert max(len(entry.comment) for entry in entries) == ENTRY_COMMENT_MAX_LENGTH


def test_validator_refuses_entry_comment_one_character_over_the_limit(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    draft = to_draft(plan, exercise_ids, start, number=1)
    monday = draft.days[0]
    slot = monday.slots[0]
    too_long = replace(slot.entries[0], comment="A" * (ENTRY_COMMENT_MAX_LENGTH + 1))
    broken_slot = replace(slot, entries=(too_long, *slot.entries[1:]))
    broken_day = replace(monday, slots=(broken_slot, *monday.slots[1:]))
    broken = replace(draft, days=(broken_day, *draft.days[1:]))

    with pytest.raises(ValueError, match=f"{ENTRY_COMMENT_MAX_LENGTH + 1} caracteres"):
        validate_draft(broken)


def test_last_alternative_leaves_when_even_short_names_do_not_fit(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    calf = _calf_raise()
    thoracic = OPEN_BOOK
    worst = _monday(plan, 0, version=WorkoutVersion.FULL, alternatives=(calf, thoracic))
    huge = 10**19
    ids = {**exercise_ids, calf: huge, thoracic: huge + 1}

    (entry,) = _entries(to_draft(_one_day(plan, worst), ids, start, number=1))

    # Os dois nomes no mínimo de 12, com ids de 20 dígitos, dariam 45 + 24 + 4 + 24 + 24 = 121.
    assert entry.comment == (
        "Cada lado, esquerda antes · [completa] Alt.: "
        "Panturrilha sentada com dois ha… (10000000000000000000)"
    )
    assert len(entry.comment) == ENTRY_COMMENT_MAX_LENGTH


@pytest.mark.parametrize(
    "name",
    ["Remada na polia ou no cabo", "Remada · polia baixa", "Remada na polia (12)"],
)
def test_catalog_name_that_breaks_the_format_is_refused(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, name: str
) -> None:
    bench = _monday(plan, 3)
    broken = bench.alternatives[0]
    catalog = Catalog(
        [
            e.model_copy(update={"name": name}) if e.uuid == broken else e
            for e in load_catalog(DEFAULT_CATALOG_PATH)
        ]
    )

    with pytest.raises(ValueError, match=re.escape(name)):
        to_draft(_one_day(plan, bench), exercise_ids, start, number=1, catalog=catalog)


def test_note_starting_with_alt_gets_the_obs_prefix(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    note = "Alt.: se o rack estiver ocupado, taça."
    alone = _monday(plan, 2, alternatives=(), notes=note)
    beside = _monday(plan, 2, notes=note)

    alone_entries = _entries(to_draft(_one_day(plan, alone), exercise_ids, start, number=1))
    beside_entries = _entries(to_draft(_one_day(plan, beside), exercise_ids, start, number=1))

    assert [e.comment for e in alone_entries] == [f"[curta] Obs.: {note}"]
    assert [e.comment for e in beside_entries] == [
        f"[curta] Alt.: Agachamento taça com um halter (120) · Obs.: {note}"
    ]


# --- T-178: o implemento nas notas do plano (SPEC-004, versão 3) --------------------------------

BARBELL_SQUAT = "Agachamento livre com barra"
ONE_DUMBBELL_ROW = "Remada unilateral com um halter"
TWO_DUMBBELLS_PRESS = "Desenvolvimento sentado com dois halteres"
KETTLEBELL_PLANK = "Prancha com remada de kettlebell (um braço)"
ONE_DUMBBELL_DEADLIFT = "Terra unilateral com um halter e apoio no banco"
CABLE_ROW = "Remada sentada na polia"


def _uuid_of(name: str) -> UUID:
    return next(e.uuid for e in load_catalog(DEFAULT_CATALOG_PATH) if e.name == name)


def _bilateral(plan: MesocyclePlan, name: str, **update: object) -> ExercisePrescription:
    """O exercício do catálogo com este nome, bilateral, completo, sem alternativa nem nota."""
    return _monday(
        plan,
        2,
        **{
            "exercise_id": _uuid_of(name),
            "alternatives": (),
            "notes": "",
            "version": WorkoutVersion.FULL,
            "superset_group": "",
            **update,
        },
    )


@pytest.mark.parametrize(
    ("name", "comment"),
    [
        (BARBELL_SQUAT, "[completa] · barra"),
        (ONE_DUMBBELL_ROW, "[completa] · 1 halter"),
        (TWO_DUMBBELLS_PRESS, "[completa] · 2 halteres"),
        (KETTLEBELL_PLANK, "[completa] · kettlebell"),
        (CABLE_ROW, "[completa]"),
    ],
    ids=["barra", "1-halter", "2-halteres", "kettlebell", "sem-implemento"],
)
def test_the_entry_comment_says_the_implement_right_after_the_version(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, name: str, comment: str
) -> None:
    exercise = _bilateral(plan, name)
    ids = {**exercise_ids, exercise.exercise_id: 900}

    entries = _entries(to_draft(_one_day(plan, exercise), ids, start, number=1))

    assert [e.comment for e in entries] == [comment]


def test_the_note_comes_after_the_implement_with_a_middle_dot(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    exercise = _bilateral(
        plan,
        BARBELL_SQUAT,
        version=WorkoutVersion.MEDIUM,
        notes="Ombro com cuidado: amplitude confortável.",
    )
    ids = {**exercise_ids, exercise.exercise_id: 900}

    entries = _entries(to_draft(_one_day(plan, exercise), ids, start, number=1))

    assert [e.comment for e in entries] == [
        "[média] · barra · Ombro com cuidado: amplitude confortável."
    ]


def test_the_alternatives_follow_the_implement_after_a_single_space(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    # Exemplo 17 da tabela da SPEC-004: « Alt.: » depois do implemento, sem ponto médio.
    row = _uuid_of(ONE_DUMBBELL_ROW)
    deadlift = _unilateral(plan, Block.STRENGTH, Side.LEFT).model_copy(
        update={"exercise_id": _uuid_of(ONE_DUMBBELL_DEADLIFT), "alternatives": (row,)}
    )
    ids = {**exercise_ids, deadlift.exercise_id: 900, row: 305}

    entries = _entries(to_draft(_one_day(plan, deadlift), ids, start, number=1))

    assert [e.comment for e in entries] == [
        "Esquerda · [completa] · 1 halter Alt.: Remada unilateral com um halter (305)",
        "Direita · [completa] · 1 halter Alt.: Remada unilateral com um halter (305)",
    ]
    assert parse_entry_comment(entries[0].comment).implement == Implement.ONE_DUMBBELL


def test_the_implement_comes_from_the_catalog_given_to_the_mapper(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    exercise = _bilateral(plan, BARBELL_SQUAT)
    ids = {**exercise_ids, exercise.exercise_id: 900}
    entry = load_catalog(DEFAULT_CATALOG_PATH).get(exercise.exercise_id)
    as_kettlebell = Catalog([entry.model_copy(update={"implement": Implement.KETTLEBELL})])
    without_it = Catalog([e for e in load_catalog(DEFAULT_CATALOG_PATH) if e.uuid != entry.uuid])

    with_kettlebell = _entries(
        to_draft(_one_day(plan, exercise), ids, start, number=1, catalog=as_kettlebell)
    )
    outside = _entries(to_draft(_one_day(plan, exercise), ids, start, number=1, catalog=without_it))

    assert [e.comment for e in with_kettlebell] == ["[completa] · kettlebell"]
    assert [e.comment for e in outside] == ["[completa]"]


@pytest.mark.parametrize(
    ("name", "kind", "prefixes", "implement", "kept"),
    [
        pytest.param(
            TWO_DUMBBELLS_PRESS, "bilateral", [""], Implement.TWO_DUMBBELLS, 2, id="bilateral"
        ),
        pytest.param(
            ONE_DUMBBELL_ROW,
            "cada-lado",
            ["Cada lado, esquerda antes · "],
            Implement.ONE_DUMBBELL,
            2,
            id="cada-lado",
        ),
        pytest.param(
            "Remada gorila alternada com dois halteres",
            "alternado",
            ["Alternado, esquerda antes · "],
            Implement.TWO_DUMBBELLS,
            1,
            id="alternado",
        ),
        pytest.param(
            ONE_DUMBBELL_ROW,
            "por-lado",
            ["Esquerda · ", "Direita · "],
            Implement.ONE_DUMBBELL,
            2,
            id="por-lado",
        ),
    ],
)
def test_the_plan_notes_carry_the_implement_within_one_hundred_characters(
    plan: MesocyclePlan,
    exercise_ids: dict[UUID, int],
    start: date,
    name: str,
    kind: str,
    prefixes: list[str],
    implement: Implement,
    kept: int,
) -> None:
    # No alternado, o prefixo de 28 + «[completa] · 2 halteres» (23) + « Alt.: » (7) deixam 42:
    # dois nomes no mínimo de 12, com « (98765)», « (43210)» e « ou », pedem 44 e não cabem, e a
    # última sai (SPEC-004, garantia 3). O implemento e o id da que fica nunca são cortados.
    blocks = {
        "bilateral": Block.STRENGTH,
        "cada-lado": Block.PREP,
        "alternado": Block.UNILATERAL_STABILITY,
        "por-lado": Block.STRENGTH,
    }
    calf = _calf_raise()
    thoracic = OPEN_BOOK
    base = (
        _bilateral(plan, name)
        if kind == "bilateral"
        else _unilateral(plan, blocks[kind], Side.LEFT)
    )
    exercise = base.model_copy(
        update={
            "exercise_id": _uuid_of(name),
            "version": WorkoutVersion.FULL,
            "alternatives": (calf, thoracic),
            "notes": WORST_NOTES,
        }
    )
    ids = {**exercise_ids, exercise.exercise_id: 900, calf: 98765, thoracic: 43210}
    catalog = load_catalog(DEFAULT_CATALOG_PATH)

    entries = _entries(to_draft(_one_day(plan, exercise), ids, start, number=1, catalog=catalog))

    assert len(entries) == len(prefixes)
    for entry, prefix in zip(entries, prefixes, strict=True):
        assert len(entry.comment) <= ENTRY_COMMENT_MAX_LENGTH
        assert entry.comment.startswith(f"{prefix}[completa] · {implement.value} Alt.: Panturrilha")
        read = parse_entry_comment(entry.comment)
        assert read.implement == implement
        assert [a.exercise for a in read.alternatives] == [98765, 43210][:kept]
    assert max(len(entry.comment) for entry in entries) == ENTRY_COMMENT_MAX_LENGTH
