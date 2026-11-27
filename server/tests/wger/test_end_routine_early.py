"""A sessão só antecipa o fim de uma rotina do snapshot dela (T-190).

Spec › «Modelo de dados» (rev. 50): da rotina anterior, só a data de fim pode ser
antecipada, quando o mesociclo novo começa antes dela, com snapshot antes; nada é
apagado. A ``WriteSession`` muda só o ``end`` de uma rotina que está no snapshot da
sessão, só para uma data anterior ao fim atual e não anterior ao início dela. Toda
outra tentativa é recusada antes da rede.

Oráculo: a rotina 7 gravada pelo T-008 (``routine-structure.json``) vai de 26/10/2026
a 22/11/2026; os corpos do PATCH são escritos à mão.
"""

from collections.abc import Callable
from datetime import date
from typing import Any

import httpx
import pytest
import respx

from coach.wger import (
    RoutineCreate,
    RoutineUpdate,
    WgerClient,
    WgerUnavailable,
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


def _requests(router: respx.MockRouter) -> list[str]:
    """Todas as requisições do transporte, leituras incluídas, na ordem."""
    return [f"{c.request.method} {c.request.url.path}" for c in router.calls]


def _patch_bodies(router: respx.MockRouter) -> list[Any]:
    return [
        httpx.Response(200, content=c.request.content).json()
        for c in router.calls
        if c.request.method == "PATCH"
    ]


@pytest.fixture
def mocked(wger: respx.MockRouter, fixture: Callable[[str], Any]) -> respx.MockRouter:
    wger.get("/api/v2/routine/7/structure/").mock(
        return_value=httpx.Response(200, json=fixture("routine-structure.json"))
    )
    wger.post("/api/v2/routine/").mock(
        return_value=httpx.Response(201, json={**fixture("routine.json"), "id": 8})
    )

    def patched(request: httpx.Request) -> httpx.Response:
        body = httpx.Response(200, content=request.content).json()
        return httpx.Response(200, json={**fixture("routine.json"), **body})

    wger.patch("/api/v2/routine/7/").mock(side_effect=patched)
    return wger


def test_the_write_session_only_moves_the_end_of_a_snapshotted_routine_earlier(
    client: WgerClient, mocked: respx.MockRouter
) -> None:
    session = client.begin_write("mesociclo novo começa antes", [7])

    updated = session.end_routine_early(7, date(2026, 11, 15))

    assert updated.end == date(2026, 11, 15)
    assert _writes(mocked) == ["PATCH /api/v2/routine/7/"]
    assert _patch_bodies(mocked) == [{"end": "2026-11-15"}]


def test_the_end_can_move_to_the_start_day_of_the_routine(
    client: WgerClient, mocked: respx.MockRouter
) -> None:
    session = client.begin_write("mesociclo novo começa antes", [7])

    session.end_routine_early(7, date(2026, 10, 26))

    assert _patch_bodies(mocked) == [{"end": "2026-10-26"}]


def test_moving_the_end_of_a_routine_outside_the_snapshot_is_refused_offline(
    client: WgerClient, mocked: respx.MockRouter
) -> None:
    session = client.begin_write("mesociclo novo começa antes", [7])
    before = _requests(mocked)

    with pytest.raises(WgerWriteRefused, match="snapshot"):
        session.end_routine_early(9, date(2026, 11, 15))

    assert _requests(mocked) == before
    assert _writes(mocked) == []


def test_moving_the_end_of_a_routine_created_in_the_session_is_refused_offline(
    client: WgerClient, mocked: respx.MockRouter
) -> None:
    session = client.begin_write("mesociclo novo", [])
    created = session.create_routine(_NEW_ROUTINE)
    before = _requests(mocked)

    with pytest.raises(WgerWriteRefused, match="snapshot"):
        session.end_routine_early(created.id, date(2026, 12, 1))

    assert _requests(mocked) == before
    assert _writes(mocked) == ["POST /api/v2/routine/"]


@pytest.mark.parametrize(
    "new_end",
    [date(2026, 11, 22), date(2026, 11, 23), date(2026, 12, 27)],
    ids=["same-end", "day-after-end", "far-after-end"],
)
def test_an_end_that_is_not_earlier_than_the_current_end_is_refused_offline(
    client: WgerClient, mocked: respx.MockRouter, new_end: date
) -> None:
    session = client.begin_write("mesociclo novo começa antes", [7])
    before = _requests(mocked)

    with pytest.raises(WgerWriteRefused, match="22/11/2026"):
        session.end_routine_early(7, new_end)

    assert _requests(mocked) == before
    assert _writes(mocked) == []


def test_an_end_before_the_routine_start_is_refused_offline(
    client: WgerClient, mocked: respx.MockRouter
) -> None:
    session = client.begin_write("mesociclo novo começa antes", [7])
    before = _requests(mocked)

    with pytest.raises(WgerWriteRefused, match="26/10/2026"):
        session.end_routine_early(7, date(2026, 10, 25))

    assert _requests(mocked) == before
    assert _writes(mocked) == []


def test_other_fields_of_the_snapshotted_routine_stay_refused_offline(
    client: WgerClient, mocked: respx.MockRouter
) -> None:
    session = client.begin_write("mesociclo novo começa antes", [7])
    before = _requests(mocked)

    for change in (
        RoutineUpdate(name="Renomeada"),
        RoutineUpdate(start=date(2026, 10, 27)),
        RoutineUpdate(end=date(2026, 11, 15)),
    ):
        with pytest.raises(WgerWriteRefused):
            session.update_routine(7, change)
        assert _requests(mocked) == before

    assert _writes(mocked) == []


def test_a_second_move_compares_with_the_end_already_moved(
    client: WgerClient, mocked: respx.MockRouter
) -> None:
    session = client.begin_write("mesociclo novo começa antes", [7])
    session.end_routine_early(7, date(2026, 11, 15))
    before = _requests(mocked)

    with pytest.raises(WgerWriteRefused, match="15/11/2026"):
        session.end_routine_early(7, date(2026, 11, 20))

    assert _requests(mocked) == before
    assert _patch_bodies(mocked) == [{"end": "2026-11-15"}]


def test_a_session_opened_before_another_moved_the_end_cannot_extend_it(
    client: WgerClient, mocked: respx.MockRouter
) -> None:
    first = client.begin_write("mesociclo novo começa antes", [7])
    stale = client.begin_write("outra aprovação aberta ao mesmo tempo", [7])
    moved = first.end_routine_early(7, date(2026, 11, 15))
    assert moved.end == date(2026, 11, 15)
    before = _requests(mocked)

    with pytest.raises(WgerWriteRefused, match="outra escrita"):
        stale.end_routine_early(7, date(2026, 11, 20))

    assert _requests(mocked) == before
    assert _patch_bodies(mocked) == [{"end": "2026-11-15"}]


def test_a_session_whose_move_got_no_answer_does_not_move_the_end_again(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    wger.get("/api/v2/routine/7/structure/").mock(
        return_value=httpx.Response(200, json=fixture("routine-structure.json"))
    )
    wger.patch("/api/v2/routine/7/").mock(side_effect=httpx.ReadTimeout("resposta perdida"))
    session = client.begin_write("mesociclo novo começa antes", [7])
    with pytest.raises(WgerUnavailable):
        session.end_routine_early(7, date(2026, 11, 15))
    before = _requests(wger)

    with pytest.raises(WgerWriteRefused, match="outra escrita"):
        session.end_routine_early(7, date(2026, 11, 20))

    assert _requests(wger) == before
    assert _patch_bodies(wger) == [{"end": "2026-11-15"}]


def test_a_session_opened_after_the_move_starts_from_the_new_end(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    structure = fixture("routine-structure.json")
    wger.get("/api/v2/routine/7/structure/").mock(
        side_effect=lambda request: httpx.Response(200, json=structure)
    )

    def patched(request: httpx.Request) -> httpx.Response:
        structure.update(httpx.Response(200, content=request.content).json())
        return httpx.Response(200, json={**fixture("routine.json"), **structure})

    wger.patch("/api/v2/routine/7/").mock(side_effect=patched)
    client.begin_write("mesociclo novo começa antes", [7]).end_routine_early(7, date(2026, 11, 15))
    later = client.begin_write("mesociclo seguinte", [7])
    before = _requests(wger)

    with pytest.raises(WgerWriteRefused, match="15/11/2026"):
        later.end_routine_early(7, date(2026, 11, 20))
    assert _requests(wger) == before
    later.end_routine_early(7, date(2026, 11, 10))

    assert _patch_bodies(wger) == [{"end": "2026-11-15"}, {"end": "2026-11-10"}]


def test_moving_the_end_after_the_session_closes_is_refused_offline(
    client: WgerClient, mocked: respx.MockRouter
) -> None:
    session = client.begin_write("mesociclo novo começa antes", [7])
    session.close()
    before = _requests(mocked)

    with pytest.raises(WgerWriteRefused, match="fechada"):
        session.end_routine_early(7, date(2026, 11, 15))

    assert _requests(mocked) == before
    assert _writes(mocked) == []
