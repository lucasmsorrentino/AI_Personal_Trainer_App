"""Propriedades do mapeamento para planos válidos variados (Hypothesis).

O plano é uma sequência de treinos (spec rev. 45): o treino da posição k vira o dia de ``order`` k
da rotina, sem dia de descanso, e o fim da rotina cobre as voltas no ritmo dos treinos por semana,
com 2 semanas de folga.
"""

import itertools
import math
import re
from collections.abc import Iterator
from datetime import date
from functools import cache
from typing import Any
from uuid import UUID

from hypothesis import given, settings
from hypothesis import strategies as st

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import (
    NOTES_MAX_LENGTH,
    PROGRESSION_WEEKS_MAX,
    PROGRESSION_WEEKS_MIN,
    REPETITIONS_MAX,
    REST_SECONDS_MAX,
    RIR_MAX,
    SECONDS_MAX,
    SETS_MAX,
    WORKOUTS_MAX,
    DayPlan,
    ExercisePrescription,
    MesocyclePlan,
)
from coach.domain.vocab import (
    BLOCK_ORDER,
    Block,
    Laterality,
    MovementPattern,
    ProgressionMethod,
    Side,
    Unit,
)
from coach.mapping.draft import (
    ENTRY_COMMENT_MAX_LENGTH,
    ROUTINE_MAX_DAYS,
    ConfigKind,
    RoutineDraft,
)
from coach.mapping.mapper import DEFAULT_CATALOG_PATH, to_draft
from coach.mapping.notes import EntrySide, FirstSide, parse_entry_comment

ALL_KINDS = {"sets", "repetitions", "max-repetitions", "rir", "rest"}
SUPERSET_LETTERS = ("A", "B", "C", "D")
STRENGTH_BLOCKS = (Block.STRENGTH, Block.UNILATERAL_STABILITY)


@st.composite
def prescriptions(draw: st.DrawFn, ids: Iterator[int], group: str = "") -> ExercisePrescription:
    """Uma prescrição válida; a UUID vem de ``ids``, para nunca repetir dentro do plano."""
    laterality = draw(st.sampled_from(Laterality))
    side = (
        Side.BOTH
        if laterality == Laterality.BILATERAL
        else draw(st.sampled_from([Side.LEFT, Side.RIGHT]))
    )
    unit = draw(st.sampled_from(Unit))
    ceiling = REPETITIONS_MAX if unit == Unit.REPETITIONS else SECONDS_MAX
    range_min = draw(st.integers(1, ceiling))
    return ExercisePrescription(
        exercise_id=UUID(int=next(ids)),
        block=draw(st.sampled_from(Block)),
        pattern=draw(st.sampled_from(MovementPattern)),
        laterality=laterality,
        starting_side=side,
        method=draw(st.sampled_from(ProgressionMethod)),
        unit=unit,
        sets=draw(st.integers(1, SETS_MAX)),
        range_min=range_min,
        range_max=draw(st.integers(range_min, ceiling)),
        target_rir=draw(st.integers(0, RIR_MAX)),
        rest_seconds=draw(st.integers(0, REST_SECONDS_MAX)),
        superset_group=group,  # type: ignore[arg-type]
        notes=draw(st.text(max_size=NOTES_MAX_LENGTH)),
    )


@st.composite
def day_plans(draw: st.DrawFn, position: int, ids: Iterator[int]) -> DayPlan:
    """Um treino com 1–5 grupos; cada grupo é um exercício solto ou um superset de 2–3."""
    letters = iter(SUPERSET_LETTERS)
    exercises: list[ExercisePrescription] = []
    for _ in range(draw(st.integers(1, 5))):
        letter = next(letters, None) if draw(st.booleans()) else None
        if letter is None:
            exercises.append(draw(prescriptions(ids)))
        else:
            size = draw(st.integers(2, 3))
            exercises.extend(draw(prescriptions(ids, group=letter)) for _ in range(size))
    return DayPlan(position=position, exercises=tuple(exercises))


@st.composite
def plans(draw: st.DrawFn) -> MesocyclePlan:
    workouts = draw(st.integers(1, WORKOUTS_MAX))
    ids = itertools.count(1)
    return MesocyclePlan(
        progression_weeks=draw(st.integers(PROGRESSION_WEEKS_MIN, PROGRESSION_WEEKS_MAX)),
        days=tuple(draw(day_plans(position, ids)) for position in range(1, workouts + 1)),
        rationale="Plano gerado para teste de propriedade.",
    )


@st.composite
def paced_cases(
    draw: st.DrawFn,
) -> tuple[MesocyclePlan, dict[UUID, int], date, RoutineDraft, int]:
    """Um plano, o mapa de ids, o início, o rascunho e os treinos por semana usados nele."""
    plan = draw(plans())
    uuids = {e.exercise_id for d in plan.days for e in d.exercises}
    exercise_ids = {uuid: 1000 + index for index, uuid in enumerate(sorted(uuids))}
    start = draw(st.dates(min_value=date(2026, 1, 1), max_value=date(2035, 12, 31)))
    number = draw(st.integers(1, 99))
    per_week = draw(st.integers(1, 7))
    draft = to_draft(plan, exercise_ids, start, number=number, workouts_per_week=per_week)
    return plan, exercise_ids, start, draft, per_week


@st.composite
def cases(draw: st.DrawFn) -> tuple[MesocyclePlan, dict[UUID, int], date, RoutineDraft]:
    plan, exercise_ids, start, draft, _ = draw(paced_cases())
    return plan, exercise_ids, start, draft


def _entries_for(prescription: ExercisePrescription, *, alternating: bool = False) -> int:
    """Entradas da prescrição (SPEC-004): duas para o unilateral feito um lado de cada vez nos
    blocos de força e de unilateral e estabilidade; uma para o resto."""
    by_side = (
        prescription.laterality == Laterality.UNILATERAL
        and not alternating
        and prescription.block in STRENGTH_BLOCKS
    )
    return 2 if by_side else 1


def _training_days(draft: RoutineDraft) -> dict[int, Any]:
    """Os dias da rotina pela ordem: o treino da posição k é o dia de ``order`` k."""
    return {day.order: day for day in draft.days}


@settings(max_examples=150, deadline=None)
@given(paced_cases())
def test_iterations_are_progression_weeks_plus_recalibration_and_dates_match(
    case: tuple[MesocyclePlan, dict[UUID, int], date, RoutineDraft, int],
) -> None:
    plan, _, start, draft, per_week = case
    weeks = plan.progression_weeks + 1
    workouts = weeks * len(plan.days)
    length = (draft.end - draft.start).days + 1

    assert draft.start == start
    # o fim cobre as voltas no ritmo do perfil com 2 semanas de folga, em semanas inteiras e
    # sem semana sobrando; só o limite de 120 dias do wger corta antes
    assert length <= ROUTINE_MAX_DAYS
    if length < ROUTINE_MAX_DAYS:
        assert length % 7 == 0
        assert (length // 7 - 2) * per_week >= workouts
        assert (length // 7 - 3) * per_week < workouts
    for day in draft.days:
        for slot in day.slots:
            for entry in slot.entries:
                assert {c.iteration for c in entry.configs} == set(range(1, weeks + 1))


@settings(max_examples=150, deadline=None)
@given(cases())
def test_every_entry_has_each_config_once_in_every_iteration(
    case: tuple[MesocyclePlan, dict[UUID, int], date, RoutineDraft],
) -> None:
    plan, _, _, draft = case
    weeks = plan.progression_weeks + 1
    entries = [e for day in draft.days for slot in day.slots for e in slot.entries]

    assert len(entries) == sum(_entries_for(e) for day in plan.days for e in day.exercises)
    for day in draft.days:
        for slot in day.slots:
            for entry in slot.entries:
                pairs = [(str(c.kind), c.iteration) for c in entry.configs]
                assert sorted(pairs) == sorted(
                    (kind, it) for kind in ALL_KINDS for it in range(1, weeks + 1)
                )


@settings(max_examples=150, deadline=None)
@given(cases())
def test_recalibration_halves_sets_rounding_up_and_keeps_everything_else(
    case: tuple[MesocyclePlan, dict[UUID, int], date, RoutineDraft],
) -> None:
    plan, exercise_ids, _, draft = case
    last = plan.progression_weeks + 1
    by_day = _training_days(draft)

    for day_plan in plan.days:
        entries = [e for slot in by_day[day_plan.position].slots for e in slot.entries]
        assert len(entries) == sum(_entries_for(p) for p in day_plan.exercises)
        for prescription in day_plan.exercises:
            mine = [e for e in entries if e.exercise == exercise_ids[prescription.exercise_id]]
            assert len(mine) == _entries_for(prescription)
            for position, entry in enumerate(mine):
                values = {(str(c.kind), c.iteration): c.value for c in entry.configs}
                # Feito por lado: entre o primeiro lado e o segundo não há descanso (SPEC-004).
                first_of_two = len(mine) == 2 and position == 0
                expected = {
                    "sets": prescription.sets,
                    "repetitions": prescription.range_min,
                    "max-repetitions": prescription.range_max,
                    "rir": prescription.target_rir,
                    "rest": 0 if first_of_two else prescription.rest_seconds,
                }
                for week in range(1, last):
                    assert {k: values[(k, week)] for k in ALL_KINDS} == expected
                recalibration = dict(expected, sets=max(1, math.ceil(prescription.sets / 2)))
                assert {k: values[(k, last)] for k in ALL_KINDS} == recalibration
                assert values[("sets", last)] >= 1


@settings(max_examples=150, deadline=None)
@given(cases())
def test_each_workout_becomes_the_day_of_its_position_without_rest_days(
    case: tuple[MesocyclePlan, dict[UUID, int], date, RoutineDraft],
) -> None:
    plan, exercise_ids, _, draft = case

    assert [day.order for day in draft.days] == list(range(1, len(plan.days) + 1))
    planned = {
        day.position: [
            exercise_ids[e.exercise_id] for e in day.exercises for _ in range(_entries_for(e))
        ]
        for day in plan.days
    }
    for day in draft.days:
        assert day.payload(routine=1)["is_rest"] is False
        assert day.name == f"Treino {'ABCDEFG'[day.order - 1]}"
        mapped = [e.exercise for s in day.slots for e in s.entries]
        assert sorted(mapped) == sorted(planned[day.order])


@settings(max_examples=150, deadline=None)
@given(cases())
def test_slots_follow_block_order_and_supersets_share_one_slot(
    case: tuple[MesocyclePlan, dict[UUID, int], date, RoutineDraft],
) -> None:
    plan, exercise_ids, _, draft = case
    by_day = _training_days(draft)

    for day_plan in plan.days:
        slots = by_day[day_plan.position].slots
        assert [slot.order for slot in slots] == list(range(1, len(slots) + 1))

        groups: list[list[ExercisePrescription]] = []
        for prescription in day_plan.exercises:
            group = prescription.superset_group
            if group and groups and groups[-1][0].superset_group == group:
                groups[-1].append(prescription)
            else:
                groups.append([prescription])
        expected = sorted(groups, key=lambda g: BLOCK_ORDER.index(g[0].block))

        assert [[e.exercise for e in slot.entries] for slot in slots] == [
            [exercise_ids[p.exercise_id] for p in group for _ in range(_entries_for(p))]
            for group in expected
        ]
        for slot in slots:
            assert [e.order for e in slot.entries] == list(range(1, len(slot.entries) + 1))


@settings(max_examples=150, deadline=None)
@given(cases())
def test_no_weight_config_and_isometry_counts_in_seconds(
    case: tuple[MesocyclePlan, dict[UUID, int], date, RoutineDraft],
) -> None:
    plan, exercise_ids, _, draft = case
    units = {exercise_ids[e.exercise_id]: e.unit for d in plan.days for e in d.exercises}

    assert not any("weight" in kind for kind in ConfigKind)
    assert len(draft.days) == len(plan.days)
    for day in draft.days:
        for slot in day.slots:
            for entry in slot.entries:
                assert all("weight" not in str(c.kind) for c in entry.configs)
                assert all("weight" not in key for c in entry.configs for key in c.payload(1))
                if units[entry.exercise] == Unit.SECONDS:
                    assert (entry.type, entry.repetition_unit) == ("iso", 3)
                else:
                    assert (entry.type, entry.repetition_unit) == ("normal", 1)


# --- Ida e volta das notas (T-103, SPEC-004) -----------------------------------------------------

ALTERNATIVE_POOL = tuple(UUID(int=1_000_000 + n) for n in range(5))
NAME_ALPHABET = "abcdefghijklmnopqrstuvwxyzáçãéíóú ABCDEFGHIJKLMNOPRSTUVWXYZ()-,.0123456789"


def _name_fits_the_format(name: str) -> bool:
    """O nome que o leitor sabe separar: sem « ou », sem « · », sem « (dígitos)» no fim."""
    padded = f" {name} "
    return (
        " ou " not in padded and " · " not in padded and re.search(r" \([0-9]+\)\Z", name) is None
    )


@cache
def _template() -> CatalogEntry:
    catalog = load_catalog(DEFAULT_CATALOG_PATH)
    return next(e for e in catalog if e.laterality == Laterality.UNILATERAL)


@st.composite
def cases_with_alternatives(
    draw: st.DrawFn,
) -> tuple[MesocyclePlan, dict[UUID, int], Catalog, RoutineDraft]:
    """Um plano válido com alternativas de nomes variados e alguns exercícios alternados."""
    base = draw(plans())
    days = tuple(
        day.model_copy(
            update={
                "exercises": tuple(
                    e.model_copy(
                        update={
                            "alternatives": tuple(
                                draw(
                                    st.lists(
                                        st.sampled_from(ALTERNATIVE_POOL), max_size=2, unique=True
                                    )
                                )
                            )
                        }
                    )
                    for e in day.exercises
                )
            }
        )
        for day in base.days
    )
    plan = base.model_copy(update={"days": days})
    mains = sorted({e.exercise_id for d in plan.days for e in d.exercises})
    names = st.text(NAME_ALPHABET, min_size=1, max_size=80).filter(_name_fits_the_format)
    template = _template()
    entries = [
        template.model_copy(
            update={"uuid": uuid, "name": "Principal", "alternating": draw(st.booleans())}
        )
        for uuid in mains
    ] + [
        template.model_copy(update={"uuid": uuid, "name": draw(names)}) for uuid in ALTERNATIVE_POOL
    ]
    catalog = Catalog(entries)
    alternative_ids = draw(
        st.lists(
            st.integers(1, 10**6),
            min_size=len(ALTERNATIVE_POOL),
            max_size=len(ALTERNATIVE_POOL),
            unique=True,
        )
    )
    exercise_ids = {uuid: 1000 + index for index, uuid in enumerate(mains)} | dict(
        zip(ALTERNATIVE_POOL, alternative_ids, strict=True)
    )
    start = draw(st.dates(min_value=date(2026, 1, 1), max_value=date(2035, 12, 31)))
    draft = to_draft(plan, exercise_ids, start, number=1, catalog=catalog)
    return plan, exercise_ids, catalog, draft


ENTRY_SIDES = {Side.LEFT: EntrySide.LEFT, Side.RIGHT: EntrySide.RIGHT}
FIRST_SIDES = {Side.LEFT: FirstSide.LEFT, Side.RIGHT: FirstSide.RIGHT}
OTHER_SIDE = {Side.LEFT: EntrySide.RIGHT, Side.RIGHT: EntrySide.LEFT}


def _expected_sides(
    prescription: ExercisePrescription, alternating: bool
) -> list[tuple[EntrySide | None, FirstSide | None]]:
    """O lado de cada entrada da prescrição, pela regra do aceite do T-103."""
    side = prescription.starting_side
    if prescription.laterality == Laterality.BILATERAL:
        return [(None, None)]
    if alternating:
        return [(EntrySide.ALTERNATING, FIRST_SIDES[side])]
    if prescription.block in STRENGTH_BLOCKS:
        return [(ENTRY_SIDES[side], None), (OTHER_SIDE[side], None)]
    return [(EntrySide.EACH_SIDE, FIRST_SIDES[side])]


@settings(max_examples=150, deadline=None)
@given(cases_with_alternatives())
def test_entry_comment_round_trips_side_version_and_alternative_ids(
    case: tuple[MesocyclePlan, dict[UUID, int], Catalog, RoutineDraft],
) -> None:
    plan, exercise_ids, catalog, draft = case
    by_day = _training_days(draft)
    pool_by_id = {exercise_ids[uuid]: uuid for uuid in ALTERNATIVE_POOL}

    for day_plan in plan.days:
        groups: list[list[ExercisePrescription]] = []
        for prescription in day_plan.exercises:
            group = prescription.superset_group
            if group and groups and groups[-1][0].superset_group == group:
                groups[-1].append(prescription)
            else:
                groups.append([prescription])
        ordered = [
            p for g in sorted(groups, key=lambda g: BLOCK_ORDER.index(g[0].block)) for p in g
        ]
        expected = [
            (
                exercise_ids[p.exercise_id],
                side,
                first,
                p.version,
                [exercise_ids[a] for a in p.alternatives],
            )
            for p in ordered
            for side, first in _expected_sides(p, catalog.get(p.exercise_id).alternating)
        ]
        read = []
        names = []
        for slot in by_day[day_plan.position].slots:
            for entry in slot.entries:
                assert len(entry.comment) <= ENTRY_COMMENT_MAX_LENGTH
                note = parse_entry_comment(entry.comment)
                read.append(
                    (
                        entry.exercise,
                        note.side,
                        note.first_side,
                        note.version,
                        [a.exercise for a in note.alternatives],
                    )
                )
                names += [(a.name, a.exercise) for a in note.alternatives]
        assert read == expected
        for name, local_id in names:
            full = catalog.get(pool_by_id[local_id]).name
            shortened = name.endswith("…") and len(name) >= 12
            assert name == full or (shortened and full.startswith(name[:-1]))
