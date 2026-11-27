"""BalanceThresholds e PlanLimits: padrões da spec e sobrescrita do perfil (SPEC-001 § Regras)."""

import pytest
from pydantic import ValidationError

from coach.domain.rules import BalanceThresholds, PlanLimits


def test_balance_defaults_match_the_spec() -> None:
    t = BalanceThresholds()
    assert t.min_pull_to_push_ratio == 1.0  # puxar ≥ empurrar
    assert t.max_knee_hip_imbalance == pytest.approx(0.20)  # (maior − menor) ÷ maior ≤ 0,20
    assert t.min_unilateral_leg_share == pytest.approx(1 / 3)  # unilateral ≥ 1/3 das pernas
    assert t.carry_or_anti_rotation_every_session is True
    assert t.balance_and_mobility_in_prep is True
    assert t.forbid_same_strength_pattern_on_consecutive_days is True
    assert t.legs_count_as_one_strength_pattern is True


def test_plan_limits_defaults_match_the_spec() -> None:
    limits = PlanLimits()
    assert (limits.progression_weeks_min, limits.progression_weeks_max) == (4, 6)
    assert (limits.strength_main_lifts_min, limits.strength_main_lifts_max) == (1, 2)
    assert (limits.strength_sets_min, limits.strength_sets_max) == (3, 5)
    assert (limits.strength_reps_min, limits.strength_reps_max) == (3, 6)
    assert (limits.strength_rir_min, limits.strength_rir_max) == (2, 3)
    assert (limits.unilateral_reps_min, limits.unilateral_reps_max) == (6, 12)


def test_session_duration_estimate_defaults_match_the_spec() -> None:
    # T-173: constantes medidas em 24/11/2026 com o `coach duracao medir` (spec, revisões 47
    # e 48): 280 s por exercício de preparo (23,25 min ÷ 5) e 60 s por série fora dele
    limits = PlanLimits()
    assert limits.prep_seconds_per_exercise == 280
    assert limits.seconds_per_rep == 4
    assert limits.transition_seconds == 60
    assert limits.set_overhead_seconds == 60


def test_partial_balance_override_keeps_the_rest() -> None:
    base = BalanceThresholds()
    changed = base.overridden({"max_knee_hip_imbalance": 0.10})
    assert changed.max_knee_hip_imbalance == pytest.approx(0.10)
    assert changed.model_dump(exclude={"max_knee_hip_imbalance"}) == base.model_dump(
        exclude={"max_knee_hip_imbalance"}
    )
    assert base.max_knee_hip_imbalance == pytest.approx(0.20)


def test_partial_limits_override_keeps_the_rest() -> None:
    base = PlanLimits()
    changed = base.overridden({"strength_sets_max": 4, "progression_weeks_max": 5})
    assert (changed.strength_sets_min, changed.strength_sets_max) == (3, 4)
    assert (changed.progression_weeks_min, changed.progression_weeks_max) == (4, 5)
    assert changed.model_dump(
        exclude={"strength_sets_max", "progression_weeks_max"}
    ) == base.model_dump(exclude={"strength_sets_max", "progression_weeks_max"})


def test_empty_override_returns_equal_values() -> None:
    assert PlanLimits().overridden({}) == PlanLimits()
    assert BalanceThresholds().overridden(None) == BalanceThresholds()


def test_unknown_override_field_is_refused() -> None:
    with pytest.raises(ValidationError):
        PlanLimits().overridden({"strength_reps_maximo": 8})


def test_override_with_min_above_max_is_refused() -> None:
    with pytest.raises(ValidationError):
        PlanLimits().overridden({"unilateral_reps_min": 14})


@pytest.mark.parametrize("weeks", [{"progression_weeks_min": 3}, {"progression_weeks_max": 7}])
def test_progression_weeks_cannot_leave_the_plan_schema_bounds(weeks: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        PlanLimits().overridden(weeks)


@pytest.mark.parametrize(
    "change",
    [
        {"max_knee_hip_imbalance": 1.5},
        {"min_unilateral_leg_share": -0.1},
        {"min_pull_to_push_ratio": 0},
    ],
)
def test_balance_ratios_out_of_range_are_refused(change: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        BalanceThresholds().overridden(change)


def test_rules_are_immutable() -> None:
    with pytest.raises(ValidationError):
        PlanLimits().strength_sets_max = 8  # type: ignore[misc]
