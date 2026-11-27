"""Guardas de limite do wger no mapeamento (T-040).

Confere que to_draft recusa qualquer texto ou contagem que ultrapasse as constantes de draft.py
com ValueError indicando o campo e o tamanho.
"""

from dataclasses import replace
from datetime import date, timedelta
from uuid import UUID

import pytest

from coach.domain.plan import DayPlan, MesocyclePlan
from coach.domain.vocab import Block
from coach.mapping.draft import (
    DAY_NAME_MAX_LENGTH,
    ROUTINE_DESCRIPTION_MAX_LENGTH,
    ROUTINE_MAX_DAYS,
    ROUTINE_NAME_MAX_LENGTH,
    SLOT_COMMENT_MAX_LENGTH,
)
from coach.mapping.mapper import (
    BLOCK_LABELS,
    to_draft,
    validate_draft,
)


def test_to_draft_refuses_routine_name_with_one_character_over_limit(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, monkeypatch: pytest.MonkeyPatch
) -> None:
    too_long = "A" * (ROUTINE_NAME_MAX_LENGTH + 1)
    monkeypatch.setattr("coach.mapping.mapper.routine_name", lambda *_: too_long)

    with pytest.raises(ValueError) as exc_info:
        to_draft(plan, exercise_ids, start, number=1)

    message = str(exc_info.value).lower()
    assert "nome" in message
    assert str(ROUTINE_NAME_MAX_LENGTH + 1) in message
    assert str(ROUTINE_NAME_MAX_LENGTH) in message


def test_to_draft_refuses_day_name_with_one_character_over_limit(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, monkeypatch: pytest.MonkeyPatch
) -> None:
    too_long = "A" * (DAY_NAME_MAX_LENGTH + 1)
    monkeypatch.setattr(DayPlan, "label", property(lambda _: too_long))

    with pytest.raises(ValueError) as exc_info:
        to_draft(plan, exercise_ids, start, number=1)

    message = str(exc_info.value).lower()
    assert "dia" in message
    assert str(DAY_NAME_MAX_LENGTH + 1) in message
    assert str(DAY_NAME_MAX_LENGTH) in message


def test_to_draft_refuses_routine_description_with_one_character_over_limit(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, monkeypatch: pytest.MonkeyPatch
) -> None:
    too_long = "A" * (ROUTINE_DESCRIPTION_MAX_LENGTH + 1)
    monkeypatch.setattr(
        "coach.mapping.mapper._routine_description",
        lambda *_: too_long,
        raising=False,
    )

    with pytest.raises(ValueError) as exc_info:
        to_draft(plan, exercise_ids, start, number=1)

    message = str(exc_info.value).lower()
    assert "descrição" in message
    assert str(ROUTINE_DESCRIPTION_MAX_LENGTH + 1) in message
    assert str(ROUTINE_DESCRIPTION_MAX_LENGTH) in message


def test_to_draft_refuses_slot_comment_with_one_character_over_limit(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, monkeypatch: pytest.MonkeyPatch
) -> None:
    too_long = "A" * (SLOT_COMMENT_MAX_LENGTH + 1)
    monkeypatch.setitem(BLOCK_LABELS, Block.PREP, too_long)

    with pytest.raises(ValueError) as exc_info:
        to_draft(plan, exercise_ids, start, number=1)

    message = str(exc_info.value).lower()
    assert "slot" in message
    assert str(SLOT_COMMENT_MAX_LENGTH + 1) in message
    assert str(SLOT_COMMENT_MAX_LENGTH) in message


def test_routine_whose_turns_pass_the_wger_limit_ends_on_the_limit(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    # 6 voltas × 3 treinos a 1 por semana: 18 semanas + 2 de folga = 140 dias, acima dos 120
    draft = to_draft(plan, exercise_ids, start, number=1, workouts_per_week=1)

    assert (draft.end - draft.start).days + 1 == ROUTINE_MAX_DAYS


def test_to_draft_refuses_cycle_with_duration_one_day_over_limit(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "coach.mapping.mapper._routine_end",
        lambda start_d, _: start_d + timedelta(days=ROUTINE_MAX_DAYS),
        raising=False,
    )

    with pytest.raises(ValueError) as exc_info:
        to_draft(plan, exercise_ids, start, number=1)

    message = str(exc_info.value).lower()
    assert ("dias" in message or "duração" in message)
    assert str(ROUTINE_MAX_DAYS + 1) in message
    assert str(ROUTINE_MAX_DAYS) in message


def test_validate_draft_refuses_routine_with_more_than_max_days(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    draft = to_draft(plan, exercise_ids, start, number=1)
    too_many_days = replace(draft, days=draft.days[:1] * (ROUTINE_MAX_DAYS + 1))

    with pytest.raises(ValueError) as exc_info:
        validate_draft(too_many_days)

    message = str(exc_info.value).lower()
    assert "contagem de dias" in message
    assert str(ROUTINE_MAX_DAYS + 1) in message
    assert str(ROUTINE_MAX_DAYS) in message
