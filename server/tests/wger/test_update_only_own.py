"""A sessão só mexe no que ela mesma criou; a rotina anterior nunca é editada.

Spec › «Como o personal se encaixa no wger»: uma rotina nova por mesociclo, a
anterior nunca é editada. A sessão só atualiza nome e datas de rotina criada
nela, e só pendura dia, slot, entrada e config em pais criados nela. Toda
recusa acontece antes da rede.
"""

from collections.abc import Callable
from datetime import date
from typing import Any

import httpx
import pytest
import respx
from pydantic import ValidationError

from coach.wger import (
    ConfigKind,
    DayCreate,
    IterationConfigCreate,
    RoutineCreate,
    RoutineUpdate,
    SlotCreate,
    SlotEntryCreate,
    WgerClient,
    WgerWriteRefused,
)

_NEW_ROUTINE = RoutineCreate(
    name="Mesociclo 2",
    start=date(2026, 11, 23),
    end=date(2026, 12, 20),
)


def _writes(router: respx.MockRouter) -> list[str]:
    return [
        f"{c.request.method} {c.request.url.path}"
        for c in router.calls
        if c.request.method != "GET" and c.request.url.path.startswith("/api/")
    ]


@pytest.fixture
def mocked_writes(wger: respx.MockRouter, fixture: Callable[[str], Any]) -> respx.MockRouter:
    wger.get("/api/v2/routine/7/structure/").mock(
        return_value=httpx.Response(200, json=fixture("routine-structure.json"))
    )
    wger.post("/api/v2/routine/").mock(
        return_value=httpx.Response(201, json=fixture("routine.json"))
    )
    wger.post("/api/v2/day/").mock(
        return_value=httpx.Response(201, json=fixture("day-treino.json"))
    )
    wger.post("/api/v2/slot/").mock(
        return_value=httpx.Response(201, json=fixture("slot-superset.json"))
    )
    wger.post("/api/v2/slot-entry/").mock(
        return_value=httpx.Response(201, json=fixture("slot-entry-agachamento.json"))
    )
    wger.post("/api/v2/sets-config/").mock(
        return_value=httpx.Response(201, json=fixture("sets-config.json"))
    )
    wger.patch("/api/v2/routine/7/").mock(
        return_value=httpx.Response(200, json={**fixture("routine.json"), "name": "Mesociclo 2b"})
    )
    return wger


def test_update_of_routine_not_created_in_the_session_is_refused_offline(
    client: WgerClient, mocked_writes: respx.MockRouter
) -> None:
    session = client.begin_write("ajuste", [7])

    with pytest.raises(WgerWriteRefused, match="7"):
        session.update_routine(7, RoutineUpdate(name="Renomeada"))

    assert _writes(mocked_writes) == []


def test_routine_created_in_another_session_is_not_editable(
    client: WgerClient, mocked_writes: respx.MockRouter
) -> None:
    first = client.begin_write("novo mesociclo", [])
    created = first.create_routine(_NEW_ROUTINE)
    first.close()
    second = client.begin_write("ajuste", [created.id])

    with pytest.raises(WgerWriteRefused):
        second.update_routine(created.id, RoutineUpdate(name="Renomeada"))

    assert _writes(mocked_writes) == ["POST /api/v2/routine/"]


def test_update_of_own_routine_patches_only_name_and_dates(
    client: WgerClient, mocked_writes: respx.MockRouter
) -> None:
    session = client.begin_write("novo mesociclo", [])
    created = session.create_routine(_NEW_ROUTINE)

    updated = session.update_routine(
        created.id, RoutineUpdate(name="Mesociclo 2b", end=date(2026, 12, 27))
    )

    assert updated.name == "Mesociclo 2b"
    patch = mocked_writes.calls.last.request
    assert patch.method == "PATCH"
    assert patch.url.path == "/api/v2/routine/7/"
    assert httpx.Response(200, content=patch.content).json() == {
        "name": "Mesociclo 2b",
        "end": "2026-12-27",
    }
    assert session.created_routines == frozenset({7})


def test_routine_update_accepts_only_name_and_dates() -> None:
    with pytest.raises(ValidationError):
        RoutineUpdate(description="outra")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        RoutineUpdate()


def test_day_in_a_foreign_routine_is_refused_offline(
    client: WgerClient, mocked_writes: respx.MockRouter
) -> None:
    session = client.begin_write("ajuste", [7])

    with pytest.raises(WgerWriteRefused):
        session.create_day(DayCreate(routine=7, order=4, name="Extra"))

    assert _writes(mocked_writes) == []


def test_slot_entry_and_config_in_foreign_parents_are_refused_offline(
    client: WgerClient, mocked_writes: respx.MockRouter
) -> None:
    session = client.begin_write("ajuste", [7])

    with pytest.raises(WgerWriteRefused):
        session.create_slot(SlotCreate(day=19, order=9))
    with pytest.raises(WgerWriteRefused):
        session.create_slot_entry(SlotEntryCreate(slot=19, exercise=615, order=3))
    with pytest.raises(WgerWriteRefused):
        session.create_config(
            ConfigKind.SETS, IterationConfigCreate(slot_entry=25, iteration=1, value=3)
        )

    assert _writes(mocked_writes) == []


def test_children_of_objects_created_in_the_session_are_accepted(
    client: WgerClient, mocked_writes: respx.MockRouter
) -> None:
    session = client.begin_write("novo mesociclo", [])
    routine = session.create_routine(_NEW_ROUTINE)
    day = session.create_day(DayCreate(routine=routine.id, order=1, name="Forca A"))
    slot = session.create_slot(SlotCreate(day=day.id, order=1))
    entry = session.create_slot_entry(SlotEntryCreate(slot=slot.id, exercise=615, order=1))
    session.create_config(
        ConfigKind.SETS, IterationConfigCreate(slot_entry=entry.id, iteration=1, value=4)
    )

    assert _writes(mocked_writes) == [
        "POST /api/v2/routine/",
        "POST /api/v2/day/",
        "POST /api/v2/slot/",
        "POST /api/v2/slot-entry/",
        "POST /api/v2/sets-config/",
    ]
