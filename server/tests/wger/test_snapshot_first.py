"""Só se escreve no wger depois de gravar o snapshot das rotinas afetadas.

``begin_write`` lê a estrutura completa de cada rotina afetada, grava os
snapshots e só então devolve a ``WriteSession``. Se o snapshot falha, nenhuma
escrita sai.
"""

from collections.abc import Callable
from datetime import date
from typing import Any
from uuid import uuid4

import httpx
import pytest
import respx

from coach.wger import (
    RoutineCreate,
    WgerClient,
    WgerCredentials,
    WgerNotFound,
    WgerWriteRefused,
    WriteSession,
)

_NEW_ROUTINE = RoutineCreate(
    name="Mesociclo 2",
    description="Hipertrofia",
    start=date(2026, 11, 23),
    end=date(2026, 12, 20),
    fit_in_week=True,
)


def _record(events: list[str], label: str, response: httpx.Response) -> Any:
    def side_effect(request: httpx.Request) -> httpx.Response:
        events.append(label)
        return response

    return side_effect


def test_begin_write_saves_full_structure_of_each_affected_routine(
    client: WgerClient,
    wger: respx.MockRouter,
    snapshots: Any,
    fixture: Callable[[str], Any],
) -> None:
    structure = fixture("routine-structure.json")
    other = {**structure, "id": 8, "name": "Outra"}
    wger.get("/api/v2/routine/7/structure/").mock(return_value=httpx.Response(200, json=structure))
    wger.get("/api/v2/routine/8/structure/").mock(return_value=httpx.Response(200, json=other))
    plan_version = uuid4()

    session = client.begin_write("novo mesociclo", [7, 8], plan_version_id=plan_version)

    assert [(r.wger_routine_id, r.content) for r in snapshots.records] == [
        (7, structure),
        (8, other),
    ]
    assert {r.reason for r in snapshots.records} == {"novo mesociclo"}
    assert {r.plan_version_id for r in snapshots.records} == {plan_version}
    assert len(session.snapshot_ids) == 2
    assert session.reason == "novo mesociclo"


def test_begin_write_without_affected_routines_saves_empty_record_with_reason(
    client: WgerClient, snapshots: Any
) -> None:
    client.begin_write("primeira rotina do atleta", [])

    assert len(snapshots.records) == 1
    record = snapshots.records[0]
    assert record.wger_routine_id is None
    assert record.content == {}
    assert record.reason == "primeira rotina do atleta"


def test_snapshot_is_saved_before_the_first_write(
    client: WgerClient,
    wger: respx.MockRouter,
    events: list[str],
    fixture: Callable[[str], Any],
) -> None:
    wger.get("/api/v2/routine/7/structure/").mock(
        side_effect=_record(
            events, "GET structure", httpx.Response(200, json=fixture("routine-structure.json"))
        )
    )
    wger.post("/api/v2/routine/").mock(
        side_effect=_record(
            events, "POST routine", httpx.Response(201, json=fixture("routine.json"))
        )
    )

    session = client.begin_write("novo mesociclo", [7])
    session.create_routine(_NEW_ROUTINE)

    assert events == ["GET structure", "snapshot", "POST routine"]


def test_snapshot_failure_means_no_session_and_no_write(
    client: WgerClient,
    wger: respx.MockRouter,
    snapshots: Any,
    fixture: Callable[[str], Any],
) -> None:
    wger.get("/api/v2/routine/7/structure/").mock(
        return_value=httpx.Response(200, json=fixture("routine-structure.json"))
    )
    post = wger.post(path__regex=r".*").mock(return_value=httpx.Response(201, json={}))
    snapshots.fail = True

    with pytest.raises(RuntimeError, match="fora do ar"):
        client.begin_write("novo mesociclo", [7])

    assert snapshots.records == []
    writes = [c for c in wger.calls if c.request.method in {"POST", "PATCH", "PUT", "DELETE"}]
    assert [c.request.url.path for c in writes] == ["/allauth/app/v1/auth/login"]
    assert all(c.request.url.path != "/api/v2/routine/" for c in post.calls)


def test_unreadable_affected_routine_blocks_the_snapshot_and_the_session(
    client: WgerClient, wger: respx.MockRouter, snapshots: Any
) -> None:
    wger.get("/api/v2/routine/99/structure/").mock(
        return_value=httpx.Response(404, json={"detail": "No Routine matches the given query."})
    )

    with pytest.raises(WgerNotFound):
        client.begin_write("novo mesociclo", [99])

    assert snapshots.records == []


def test_write_session_cannot_be_built_without_begin_write(client: WgerClient) -> None:
    with pytest.raises(WgerWriteRefused):
        WriteSession(client, reason="atalho", snapshot_ids=[uuid4()])


def test_begin_write_requires_a_reason(client: WgerClient, snapshots: Any) -> None:
    with pytest.raises(ValueError, match="motivo"):
        client.begin_write("   ", [])
    assert snapshots.records == []


def test_client_without_snapshot_repository_cannot_write(
    wger: respx.MockRouter, credentials: WgerCredentials
) -> None:
    with WgerClient("http://wger.test", credentials) as reader, pytest.raises(WgerWriteRefused):
        reader.begin_write("novo mesociclo", [])
    assert wger.calls.call_count == 0


def test_closed_session_refuses_writes_without_network(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    post = wger.post("/api/v2/routine/").mock(return_value=httpx.Response(201, json={}))

    with client.begin_write("novo mesociclo", []) as session:
        pass

    assert session.closed
    with pytest.raises(WgerWriteRefused):
        session.create_routine(_NEW_ROUTINE)
    assert post.call_count == 0
