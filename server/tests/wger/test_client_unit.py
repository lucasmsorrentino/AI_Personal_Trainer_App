"""Cliente do wger contra respostas gravadas: autenticação, leitura, criação e erros.

Login e refresh seguem o allauth headless do wger 2.7 (spike T-008): o login
devolve os tokens em ``meta``; o refresh devolve um par novo em ``data`` e
invalida o anterior (rotação obrigatória).
"""

import json
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx
import pytest
import respx
from pydantic import ValidationError

from coach.wger import (
    ConfigKind,
    DayCreate,
    IterationConfigCreate,
    Routine,
    RoutineCreate,
    SlotCreate,
    SlotEntryCreate,
    WgerAuthError,
    WgerClient,
    WgerCredentials,
    WgerError,
    WgerNotFound,
    WgerUnavailable,
    WgerValidationError,
)

LOGIN = "/allauth/app/v1/auth/login"
REFRESH = "/allauth/app/v1/tokens/refresh"
SQUAT_UUID = UUID("a2f5b6ef-b780-49c0-8d96-fdaff23e27ce")


def _json(request: httpx.Request) -> Any:
    return json.loads(request.content)


def _login_body(access: str, refresh: str) -> dict[str, Any]:
    return {"status": 200, "meta": {"access_token": access, "refresh_token": refresh}}


def _refresh_body(access: str, refresh: str) -> dict[str, Any]:
    return {"status": 200, "data": {"access_token": access, "refresh_token": refresh}}


def _page(results: list[dict[str, Any]], count: int) -> dict[str, Any]:
    return {"count": count, "next": None, "previous": None, "results": results}


# --- autenticação -----------------------------------------------------------


def test_first_request_logs_in_and_sends_bearer_access(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    route = wger.get("/api/v2/routine/7/").mock(
        return_value=httpx.Response(200, json=fixture("routine.json"))
    )

    client.get_routine(7)

    login = wger.routes["login"].calls.last.request
    assert _json(login) == {"username": "atleta", "password": "senha-de-teste-nao-vaza"}
    assert route.calls.last.request.headers["Authorization"] == "Bearer access-1"


def test_login_happens_once_for_many_requests(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    wger.get("/api/v2/routine/7/").mock(
        return_value=httpx.Response(200, json=fixture("routine.json"))
    )

    client.get_routine(7)
    client.get_routine(7)

    assert wger.routes["login"].call_count == 1


def test_expired_access_is_refreshed_with_rotation_and_request_retried(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    expired = httpx.Response(401, json={"detail": "Token expirado"})
    ok = httpx.Response(200, json=fixture("routine.json"))
    route = wger.get("/api/v2/routine/7/").mock(side_effect=[expired, ok, expired, ok])
    refresh = wger.post(REFRESH).mock(
        side_effect=[
            httpx.Response(200, json=_refresh_body("access-2", "refresh-2")),
            httpx.Response(200, json=_refresh_body("access-3", "refresh-3")),
        ]
    )

    client.get_routine(7)
    client.get_routine(7)

    assert [c.request.headers["Authorization"] for c in route.calls] == [
        "Bearer access-1",
        "Bearer access-2",
        "Bearer access-2",
        "Bearer access-3",
    ]
    assert [_json(c.request) for c in refresh.calls] == [
        {"refresh_token": "refresh-1"},
        {"refresh_token": "refresh-2"},
    ]
    assert wger.routes["login"].call_count == 1


def test_rejected_refresh_falls_back_to_a_single_new_login(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    wger.routes["login"].mock(
        side_effect=[
            httpx.Response(200, json=_login_body("access-1", "refresh-1")),
            httpx.Response(200, json=_login_body("access-9", "refresh-9")),
        ]
    )
    wger.get("/api/v2/routine/7/").mock(
        side_effect=[
            httpx.Response(401, json={"detail": "expirado"}),
            httpx.Response(200, json=fixture("routine.json")),
        ]
    )
    wger.post(REFRESH).mock(return_value=httpx.Response(400, json={"status": 400}))

    client.get_routine(7)

    assert wger.routes["login"].call_count == 2


def test_persistent_401_raises_auth_error_without_hammering_login(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    wger.get("/api/v2/routine/7/").mock(return_value=httpx.Response(401, json={"detail": "nao"}))
    wger.post(REFRESH).mock(return_value=httpx.Response(400, json={"status": 400}))

    with pytest.raises(WgerAuthError):
        client.get_routine(7)

    assert wger.routes["login"].call_count <= 2


def test_failed_login_raises_auth_error_without_leaking_the_password(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    wger.routes["login"].mock(
        return_value=httpx.Response(
            400, json={"status": 400, "errors": [{"code": "invalid_credentials"}]}
        )
    )

    with pytest.raises(WgerAuthError) as caught:
        client.get_routine(7)

    assert caught.value.status_code == 400
    assert "senha-de-teste-nao-vaza" not in str(caught.value)
    assert "senha-de-teste-nao-vaza" not in repr(caught.value)
    assert wger.routes["login"].call_count == 1


def test_forbidden_raises_auth_error(client: WgerClient, wger: respx.MockRouter) -> None:
    wger.get("/api/v2/routine/7/").mock(return_value=httpx.Response(403, json={"detail": "nao"}))

    with pytest.raises(WgerAuthError):
        client.get_routine(7)


def test_credentials_never_show_the_password() -> None:
    credentials = WgerCredentials(username="atleta", password="segredo-xyz")
    assert "segredo-xyz" not in repr(credentials)
    assert "segredo-xyz" not in str(credentials)


# --- leitura ----------------------------------------------------------------


def test_get_routine_parses_dates(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    wger.get("/api/v2/routine/7/").mock(
        return_value=httpx.Response(200, json=fixture("routine.json"))
    )

    routine = client.get_routine(7)

    assert isinstance(routine, Routine)
    assert (routine.id, routine.start, routine.end) == (7, date(2026, 10, 26), date(2026, 11, 22))
    assert routine.fit_in_week is True


def test_routine_structure_is_returned_whole_for_the_snapshot(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    structure = fixture("routine-structure.json")
    wger.get("/api/v2/routine/7/structure/").mock(return_value=httpx.Response(200, json=structure))

    assert client.get_routine_structure(7) == structure


def test_list_routines_walks_every_page(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    first = fixture("routine.json")
    second = {**first, "id": 8, "name": "Outra"}
    route = wger.get("/api/v2/routine/").mock(
        side_effect=[
            httpx.Response(200, json=_page([first], count=2)),
            httpx.Response(200, json=_page([second], count=2)),
        ]
    )

    routines = client.list_routines()

    assert [r.id for r in routines] == [7, 8]
    offsets = [c.request.url.params.get("offset") for c in route.calls]
    assert offsets == ["0", "1"]


def test_exercise_map_is_built_locally_from_the_catalog(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    """A API não filtra por ``?uuid=`` (T-008): o mapa nasce do nosso lado."""
    other = "11111111-2222-4333-8444-555555555555"
    wger.get("/api/v2/exercise/").mock(
        side_effect=[
            httpx.Response(200, json=_page([{"id": 615, "uuid": str(SQUAT_UUID)}], count=2)),
            httpx.Response(200, json=_page([{"id": 9, "uuid": other}], count=2)),
        ]
    )

    assert client.exercise_ids_by_uuid() == {SQUAT_UUID: 615, UUID(other): 9}


def test_exercise_id_resolves_uuid_and_caches_the_catalog(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    route = wger.get("/api/v2/exercise/").mock(
        return_value=httpx.Response(
            200, json=_page([{"id": 615, "uuid": str(SQUAT_UUID)}], count=1)
        )
    )

    assert client.exercise_id(SQUAT_UUID) == 615
    assert client.exercise_id(str(SQUAT_UUID)) == 615
    assert route.call_count == 1


def test_unknown_exercise_uuid_reloads_once_then_raises_not_found(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    route = wger.get("/api/v2/exercise/").mock(
        return_value=httpx.Response(
            200, json=_page([{"id": 615, "uuid": str(SQUAT_UUID)}], count=1)
        )
    )
    client.exercise_id(SQUAT_UUID)

    with pytest.raises(WgerNotFound, match="00000000"):
        client.exercise_id(UUID("00000000-0000-4000-8000-000000000000"))

    assert route.call_count == 2


# --- criação ----------------------------------------------------------------


def test_session_creates_routine_tree_and_parses_recorded_responses(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    routine_route = wger.post("/api/v2/routine/").mock(
        return_value=httpx.Response(201, json=fixture("routine.json"))
    )
    day_route = wger.post("/api/v2/day/").mock(
        return_value=httpx.Response(201, json=fixture("day-treino.json"))
    )
    wger.post("/api/v2/slot/").mock(
        return_value=httpx.Response(201, json=fixture("slot-superset.json"))
    )
    entry_route = wger.post("/api/v2/slot-entry/").mock(
        return_value=httpx.Response(201, json=fixture("slot-entry-prancha.json"))
    )
    reps_route = wger.post("/api/v2/max-repetitions-config/").mock(
        return_value=httpx.Response(201, json=fixture("max-repetitions-config.json"))
    )

    session = client.begin_write("novo mesociclo", [])
    routine = session.create_routine(
        RoutineCreate(
            name="T-008 mesociclo de prova",
            description="Prova",
            start=date(2026, 10, 26),
            end=date(2026, 11, 22),
            fit_in_week=True,
        )
    )
    day = session.create_day(DayCreate(routine=routine.id, order=1, name="Forca A"))
    slot = session.create_slot(SlotCreate(day=day.id, order=1, comment="Superset"))
    entry = session.create_slot_entry(
        SlotEntryCreate(slot=slot.id, exercise=615, order=1, type="iso", repetition_unit=3)
    )
    config = session.create_config(
        ConfigKind.MAX_REPETITIONS,
        IterationConfigCreate(slot_entry=entry.id, iteration=1, value=12, repeat=True),
    )

    assert _json(routine_route.calls.last.request) == {
        "name": "T-008 mesociclo de prova",
        "description": "Prova",
        "start": "2026-10-26",
        "end": "2026-11-22",
        "fit_in_week": True,
        "is_template": False,
        "is_public": False,
    }
    assert _json(day_route.calls.last.request)["routine"] == 7
    assert _json(entry_route.calls.last.request)["repetition_unit"] == 3
    reps_body = _json(reps_route.calls.last.request)
    assert reps_body["slot_entry"] == entry.id
    assert Decimal(str(reps_body["value"])) == Decimal(12)
    assert (reps_body["operation"], reps_body["step"], reps_body["repeat"]) == ("r", "na", True)
    assert (day.id, slot.id, entry.id) == (19, 19, 28)
    assert config.iteration == 1


@pytest.mark.parametrize(
    ("kind", "path"),
    [
        (ConfigKind.SETS, "/api/v2/sets-config/"),
        (ConfigKind.MAX_SETS, "/api/v2/max-sets-config/"),
        (ConfigKind.REPETITIONS, "/api/v2/repetitions-config/"),
        (ConfigKind.MAX_REPETITIONS, "/api/v2/max-repetitions-config/"),
        (ConfigKind.RIR, "/api/v2/rir-config/"),
        (ConfigKind.MAX_RIR, "/api/v2/max-rir-config/"),
        (ConfigKind.REST, "/api/v2/rest-config/"),
        (ConfigKind.MAX_REST, "/api/v2/max-rest-config/"),
        (ConfigKind.WEIGHT, "/api/v2/weight-config/"),
        (ConfigKind.MAX_WEIGHT, "/api/v2/max-weight-config/"),
    ],
)
def test_config_kinds_map_to_wger_routes(kind: ConfigKind, path: str) -> None:
    assert kind.path == path


def test_routine_create_enforces_wger_limits() -> None:
    with pytest.raises(ValidationError):
        RoutineCreate(name="x" * 26, start=date(2026, 11, 1), end=date(2026, 11, 28))
    with pytest.raises(ValidationError):
        RoutineCreate(name="ok", start=date(2026, 11, 28), end=date(2026, 11, 1))


# --- erros tipados ----------------------------------------------------------


def test_not_found_is_typed(client: WgerClient, wger: respx.MockRouter) -> None:
    wger.get("/api/v2/routine/404/").mock(
        return_value=httpx.Response(404, json={"detail": "No Routine matches the given query."})
    )

    with pytest.raises(WgerNotFound) as caught:
        client.get_routine(404)
    assert caught.value.status_code == 404


def test_validation_error_carries_the_response_body(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    body = {"end": ["A data final deve ser posterior à inicial"]}
    wger.post("/api/v2/routine/").mock(return_value=httpx.Response(400, json=body))
    session = client.begin_write("novo mesociclo", [])

    with pytest.raises(WgerValidationError) as caught:
        session.create_routine(
            RoutineCreate(name="ok", start=date(2026, 11, 1), end=date(2026, 11, 28))
        )

    assert caught.value.body == body
    assert caught.value.status_code == 400
    assert session.created_routines == frozenset()


def test_server_error_is_a_wger_error_with_status(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    wger.get("/api/v2/routine/7/").mock(return_value=httpx.Response(502, text="Bad Gateway"))

    with pytest.raises(WgerError) as caught:
        client.get_routine(7)

    assert caught.value.status_code == 502
    assert not isinstance(caught.value, (WgerNotFound, WgerValidationError, WgerAuthError))


def test_network_failure_is_typed_as_unavailable(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    wger.get("/api/v2/routine/7/").mock(side_effect=httpx.ConnectError("recusada"))

    with pytest.raises(WgerUnavailable):
        client.get_routine(7)
