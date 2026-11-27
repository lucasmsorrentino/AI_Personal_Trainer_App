"""O plano de exemplo do T-014 gera exatamente o rascunho gravado em ``golden_3x.json``."""

import json
from datetime import date
from pathlib import Path
from uuid import UUID

from coach.domain.plan import MesocyclePlan
from coach.mapping.mapper import to_draft

GOLDEN = Path(__file__).with_name("golden_3x.json")


def test_example_plan_maps_exactly_to_the_golden_routine(
    plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date
) -> None:
    draft = to_draft(plan, exercise_ids, start, number=1)

    assert draft.to_dict() == json.loads(GOLDEN.read_text(encoding="utf-8"))
