"""O plano de exemplo cumpre toda regra da spec com o catálogo mini.

Guarda do exemplo do prompt: confere à mão, com os padrões de ``BalanceThresholds`` e
``PlanLimits``, as regras de «Motor de treinamento» da spec. Não substitui o validador
(T-018, T-019); se ele divergir desta leitura, quem manda é a SPEC-002.

Desde a volta 2 do T-173, o exemplo cabe no teto do Lucas (60 min, não os 70 do perfil de
teste): preparo de 2 exercícios por treino, força em 3 séries, no máximo 5 exercícios fora
do preparo e o par de antagonistas em superset do Treino C.
"""

from collections import Counter
from typing import Any

import pytest

from coach.domain import vocab
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import ExercisePrescription, MesocyclePlan, example_plan
from coach.domain.rules import BalanceThresholds, PlanLimits
from coach.domain.vocab import WorkoutVersion
from coach.validation import duration

B = vocab.Block
SESSION_MINUTES_MAX = 60  # o teto do Lucas (T-173), não os 70 do perfil de teste
VERSION_MINUTES_MAX = {"curta": 25, "media": 40}


@pytest.fixture
def plan() -> MesocyclePlan:
    return example_plan()


@pytest.fixture
def catalog(catalog_data: list[dict[str, Any]]) -> dict[str, CatalogEntry]:
    entries = (CatalogEntry.model_validate(raw) for raw in catalog_data)
    return {str(entry.uuid): entry for entry in entries}


def _all(plan: MesocyclePlan) -> list[ExercisePrescription]:
    return [ex for day in plan.days for ex in day.exercises]


def _weekly_sets(plan: MesocyclePlan, patterns: frozenset[vocab.MovementPattern]) -> int:
    return sum(ex.sets for ex in _all(plan) if ex.block != B.PREP and ex.pattern in patterns)


def test_example_is_three_full_body_days_over_five_weeks(plan: MesocyclePlan) -> None:
    assert plan.progression_weeks == 5
    assert [day.position for day in plan.days] == [1, 2, 3]
    assert all(day.weekday is None for day in plan.days)


def test_every_exercise_matches_the_catalog(
    plan: MesocyclePlan, catalog: dict[str, CatalogEntry]
) -> None:
    for ex in _all(plan):
        entry = catalog[str(ex.exercise_id)]
        assert (ex.pattern, ex.laterality, ex.unit) == (entry.pattern, entry.laterality, entry.unit)
        assert ex.method in entry.allowed_methods, entry.name
        if ex.block == B.STRENGTH:
            assert entry.can_be_main_lift, entry.name


def test_blocks_follow_the_model_session_order(plan: MesocyclePlan) -> None:
    for day in plan.days:
        orders = [ex.block.order for ex in day.exercises]
        assert orders == sorted(orders)
        assert {ex.block for ex in day.exercises} == set(vocab.BLOCK_ORDER)


def test_strength_block_respects_plan_limits(plan: MesocyclePlan) -> None:
    lim = PlanLimits()
    for day in plan.days:
        strength = [ex for ex in day.exercises if ex.block == B.STRENGTH]
        assert lim.strength_main_lifts_min <= len(strength) <= lim.strength_main_lifts_max
        for ex in strength:
            assert lim.strength_sets_min <= ex.sets <= lim.strength_sets_max
            assert lim.strength_reps_min <= ex.range_min <= ex.range_max <= lim.strength_reps_max
            assert lim.strength_rir_min <= ex.target_rir <= lim.strength_rir_max


def test_strength_comes_in_three_sets(plan: MesocyclePlan) -> None:
    # T-173, volta 2: força em 3 séries, os mesmos exercícios, para a completa caber em 60 min
    for ex in _all(plan):
        if ex.block == B.STRENGTH:
            assert ex.sets == 3


def test_prep_has_the_balance_drill_and_one_mobility_of_the_day(plan: MesocyclePlan) -> None:
    # T-173, volta 2: preparo de 2 exercícios por treino — o de equilíbrio e um de mobilidade
    # da região que a força do dia carrega; a ativação de quadril e a segunda mobilidade saíram
    p = vocab.MovementPattern
    for day in plan.days:
        prep = [ex for ex in day.exercises if ex.block == B.PREP]
        assert len(prep) == 2, day.label
        assert {ex.pattern for ex in prep} == {p.BALANCE, p.MOBILITY}, day.label


def test_at_most_five_exercises_outside_prep(plan: MesocyclePlan) -> None:
    # T-173, volta 2: no máximo 5 exercícios fora do preparo por treino
    for day in plan.days:
        outside = [ex for ex in day.exercises if ex.block != B.PREP]
        assert len(outside) <= 5, day.label


def test_unilateral_block_respects_plan_limits(plan: MesocyclePlan) -> None:
    lim = PlanLimits()
    for ex in _all(plan):
        if ex.block == B.UNILATERAL_STABILITY and ex.unit == vocab.Unit.REPETITIONS:
            assert (
                lim.unilateral_reps_min <= ex.range_min <= ex.range_max <= lim.unilateral_reps_max
            )


def test_weekly_balance_rules_hold(plan: MesocyclePlan) -> None:
    t = BalanceThresholds()
    pull = _weekly_sets(plan, vocab.PULL_PATTERNS)
    push = _weekly_sets(plan, vocab.PUSH_PATTERNS)
    assert pull >= t.min_pull_to_push_ratio * push

    knee = _weekly_sets(plan, frozenset({vocab.MovementPattern.KNEE_DOMINANT}))
    hip = _weekly_sets(plan, frozenset({vocab.MovementPattern.HIP_DOMINANT}))
    assert (max(knee, hip) - min(knee, hip)) / max(knee, hip) <= t.max_knee_hip_imbalance

    legs = [ex for ex in _all(plan) if ex.block != B.PREP and ex.pattern in vocab.LEG_PATTERNS]
    unilateral = sum(ex.sets for ex in legs if ex.laterality == vocab.Laterality.UNILATERAL)
    assert unilateral >= t.min_unilateral_leg_share * sum(ex.sets for ex in legs)


def test_every_session_has_carry_or_anti_rotation_and_balance_mobility_in_prep(
    plan: MesocyclePlan,
) -> None:
    p = vocab.MovementPattern
    for day in plan.days:
        patterns = {ex.pattern for ex in day.exercises}
        prep = {ex.pattern for ex in day.exercises if ex.block == B.PREP}
        assert patterns & {p.CARRY, p.ANTI_ROTATION}, day.label
        assert {p.BALANCE, p.MOBILITY} <= prep, day.label


def test_no_strength_pattern_repeats_on_consecutive_workouts(plan: MesocyclePlan) -> None:
    # T-171: treinos seguidos na sequência, e o último com o primeiro; pernas contam juntas
    heavy = [
        {ex.pattern for ex in day.exercises if ex.block == B.STRENGTH} for day in plan.days
    ]
    legs = {vocab.MovementPattern.KNEE_DOMINANT, vocab.MovementPattern.HIP_DOMINANT}
    for index, patterns in enumerate(heavy):
        following = heavy[(index + 1) % len(heavy)]
        assert not patterns & following
        assert not (patterns & legs and following & legs)


def test_each_version_fits_its_ceiling_and_the_full_one_fits_the_lucas_hour(
    plan: MesocyclePlan,
) -> None:
    # T-173: cada versão no teto dela (curta 25, média 40) e a completa nos 60 min do Lucas,
    # pela leitura da spec — 280 s por exercício de preparo, 60 s por série fora do preparo e
    # um descanso por rodada de superset (os literais por dia e versão estão no
    # tests/validation/test_duration.py)
    for day in plan.days:
        for version, ceiling in VERSION_MINUTES_MAX.items():
            minutes = duration.estimate(day, version=WorkoutVersion(version))
            assert minutes <= ceiling, (day.label, version, minutes)
        assert duration.estimate(day) <= SESSION_MINUTES_MAX, day.label


def test_unilateral_exercises_start_on_one_side(plan: MesocyclePlan) -> None:
    for ex in _all(plan):
        if ex.laterality == vocab.Laterality.UNILATERAL:
            assert ex.starting_side in {vocab.Side.LEFT, vocab.Side.RIGHT}
        else:
            assert ex.starting_side == vocab.Side.BOTH


def test_example_shows_a_superset(plan: MesocyclePlan) -> None:
    groups = Counter(ex.superset_group for ex in _all(plan) if ex.superset_group)
    assert groups and all(count >= 2 for count in groups.values())


def test_the_third_workout_pairs_antagonists_in_a_superset(plan: MesocyclePlan) -> None:
    # T-173: puxar horizontal com empurrar vertical, lado a lado no bloco de força do Treino C,
    # na mesma versão — o par de antagonistas que o v9 ensina como forma preferida de caber
    # no teto
    day = plan.days[2]
    pair = [ex for ex in day.exercises if ex.block == B.STRENGTH]
    assert {ex.pattern for ex in pair} == {
        vocab.MovementPattern.HORIZONTAL_PULL,
        vocab.MovementPattern.VERTICAL_PUSH,
    }
    assert all(ex.superset_group for ex in pair)
    assert len({ex.superset_group for ex in pair}) == 1
    assert len({ex.version for ex in pair}) == 1
