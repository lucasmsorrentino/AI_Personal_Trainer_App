"""Cada nó do rascunho, convertido em payload, tem os campos e os tipos das respostas reais do
wger 2.7 gravadas pelo spike T-008 em ``tests/fixtures/wger/``.

Do lado da resposta, saem só o ``id`` (e o ``created`` da rotina), que o servidor gera. Os limites
de tamanho são os dos modelos do wger 2.7 (``wger/manager/models``): nome da rotina 25, descrição
da rotina 1000, nome do dia 20, comentário do slot 200, comentário da entrada 100, rotina de no
máximo 120 dias.
"""

import json
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from coach.domain.plan import MesocyclePlan
from coach.mapping.draft import (
    DAY_NAME_MAX_LENGTH,
    ENTRY_COMMENT_MAX_LENGTH,
    ROUTINE_DESCRIPTION_MAX_LENGTH,
    ROUTINE_MAX_DAYS,
    ROUTINE_NAME_MAX_LENGTH,
    SLOT_COMMENT_MAX_LENGTH,
    ConfigDraft,
    EntryDraft,
    RoutineDraft,
    SlotDraft,
)
from coach.mapping.mapper import to_draft

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "wger"
SERVER_GENERATED = {"id", "created"}

PARENT_ID = 7


def _response(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


def _shape(data: dict[str, Any]) -> dict[str, type]:
    return {key: type(value) for key, value in data.items() if key not in SERVER_GENERATED}


@pytest.fixture
def draft(plan: MesocyclePlan, exercise_ids: dict[UUID, int], start: date) -> RoutineDraft:
    return to_draft(plan, exercise_ids, start, number=1)


def _slots(draft: RoutineDraft) -> list[SlotDraft]:
    return [slot for day in draft.days for slot in day.slots]


def _entries(draft: RoutineDraft) -> list[EntryDraft]:
    return [entry for slot in _slots(draft) for entry in slot.entries]


def _configs(draft: RoutineDraft, kind: str) -> list[ConfigDraft]:
    return [c for entry in _entries(draft) for c in entry.configs if c.kind == kind]


def test_routine_payload_has_the_fields_and_types_of_the_routine_response(
    draft: RoutineDraft,
) -> None:
    payload = draft.payload()

    assert _shape(payload) == _shape(_response("routine.json"))
    assert payload["start"] == draft.start.isoformat()
    assert payload["end"] == draft.end.isoformat()
    assert payload["is_template"] is False
    assert payload["is_public"] is False


def test_day_payload_has_the_fields_and_types_of_the_day_response(draft: RoutineDraft) -> None:
    # T-171: a rotina só tem dias de treino; o dia de descanso do wger não sai mais do mapeador
    response = _response("day-treino.json")

    for day in draft.days:
        payload = day.payload(routine=PARENT_ID)

        assert _shape(payload) == _shape(response)
        assert payload["routine"] == PARENT_ID
        assert payload["is_rest"] is False
        assert payload["need_logs_to_advance"] is False
        assert payload["type"] == "custom"


@pytest.mark.parametrize("fixture", ["slot-superset.json", "slot-unico.json"])
def test_slot_payload_has_the_fields_and_types_of_the_slot_response(
    draft: RoutineDraft, fixture: str
) -> None:
    superset = fixture == "slot-superset.json"
    slot = next(s for s in _slots(draft) if (len(s.entries) > 1) is superset)

    payload = slot.payload(day=PARENT_ID)

    assert _shape(payload) == _shape(_response(fixture))
    assert payload["day"] == PARENT_ID


@pytest.mark.parametrize(
    ("fixture", "entry_type", "unit"),
    [
        ("slot-entry-agachamento.json", "normal", 1),
        ("slot-entry-terra.json", "normal", 1),
        ("slot-entry-prancha.json", "iso", 3),
    ],
)
def test_entry_payload_has_the_fields_and_types_of_the_entry_response(
    draft: RoutineDraft, fixture: str, entry_type: str, unit: int
) -> None:
    response = _response(fixture)
    entry = next(e for e in _entries(draft) if e.repetition_unit == unit)

    payload = entry.payload(slot=PARENT_ID)

    assert _shape(payload) == _shape(response)
    assert payload["slot"] == PARENT_ID
    assert (
        (payload["type"], payload["repetition_unit"])
        == (
            response["type"],
            response["repetition_unit"],
        )
        == (entry_type, unit)
    )
    assert payload["weight_unit"] == response["weight_unit"]


@pytest.mark.parametrize(
    ("fixture", "kind"),
    [
        ("sets-config.json", "sets"),
        ("repetitions-config.json", "repetitions"),
        ("max-repetitions-config.json", "max-repetitions"),
        ("rir-config.json", "rir"),
        ("rest-config.json", "rest"),
    ],
)
def test_config_payload_has_the_fields_and_types_of_the_config_response(
    draft: RoutineDraft, fixture: str, kind: str
) -> None:
    response = _response(fixture)
    configs = _configs(draft, kind)

    assert configs
    for config in configs:
        payload = config.payload(slot_entry=PARENT_ID)
        assert _shape(payload) == _shape(response)
        assert payload["slot_entry"] == PARENT_ID
        assert payload["iteration"] == config.iteration
        assert (payload["operation"], payload["step"], payload["requirements"]) == ("r", "na", None)


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        ("sets", 3, 3),
        ("rest", 120, 120),
        ("repetitions", 8, "8.00"),
        ("max-repetitions", 12, "12.00"),
        ("rir", 2, "2.0"),
    ],
)
def test_config_value_is_written_as_the_wger_serializes_it(
    draft: RoutineDraft, kind: str, value: int, expected: object
) -> None:
    config = next(c for c in _configs(draft, kind) if c.value == value)

    assert config.payload(slot_entry=PARENT_ID)["value"] == expected


def test_every_text_fits_the_wger_field_limits(draft: RoutineDraft) -> None:
    assert draft.name and _slots(draft) and _entries(draft)
    assert len(draft.name) <= ROUTINE_NAME_MAX_LENGTH
    assert len(draft.description) <= ROUTINE_DESCRIPTION_MAX_LENGTH
    assert (draft.end - draft.start).days + 1 <= ROUTINE_MAX_DAYS
    assert all(len(day.name) <= DAY_NAME_MAX_LENGTH for day in draft.days)
    assert all(len(slot.comment) <= SLOT_COMMENT_MAX_LENGTH for slot in _slots(draft))
    assert all(len(entry.comment) <= ENTRY_COMMENT_MAX_LENGTH for entry in _entries(draft))


def test_config_kinds_map_to_the_wger_config_endpoints(draft: RoutineDraft) -> None:
    endpoints = {c.kind.endpoint for e in _entries(draft) for c in e.configs}

    assert endpoints == {
        "sets-config",
        "repetitions-config",
        "max-repetitions-config",
        "rir-config",
        "rest-config",
    }


def test_no_payload_carries_an_id_so_the_draft_only_creates(draft: RoutineDraft) -> None:
    payloads = [draft.payload()]
    payloads += [day.payload(routine=PARENT_ID) for day in draft.days]
    payloads += [slot.payload(day=PARENT_ID) for slot in _slots(draft)]
    payloads += [entry.payload(slot=PARENT_ID) for entry in _entries(draft)]
    payloads += [c.payload(slot_entry=PARENT_ID) for e in _entries(draft) for c in e.configs]

    assert len(payloads) > len(draft.days) > 0
    assert all(payload for payload in payloads)
    assert all("id" not in payload for payload in payloads)
