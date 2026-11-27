"""O gateway nunca apaga: nenhum método emite DELETE e o transporte recusa.

O wger apaga em cascata da rotina até os logs e não tem desfazer
(``docs/spikes/S-api-rotinas.md``). Duas camadas: a superfície pública não tem
método que apague nem que edite fora do permitido, e o transporte HTTP recusa
DELETE (e PUT/PATCH fora das rotas permitidas) antes de sair para a rede.
"""

import inspect
import re
from pathlib import Path

import httpx
import pytest
import respx

import coach.wger as gateway
from coach.wger import GuardedTransport, WgerClient, WgerWriteRefused, WriteSession

_PACKAGE_DIR = Path(gateway.__file__).resolve().parent
_FORBIDDEN_NAME = re.compile(r"delete|remove|destroy|purge|drop|erase|wipe", re.IGNORECASE)

BASE = "http://wger.test"

_DETAIL_PATHS = [
    "/api/v2/routine/7/",
    "/api/v2/day/19/",
    "/api/v2/slot/20/",
    "/api/v2/slot-entry/25/",
    "/api/v2/sets-config/25/",
    "/api/v2/workoutsession/3/",
    "/api/v2/workoutlog/0b5d3c2e-0000-4000-8000-000000000000/",
]


def _public_methods(cls: type) -> set[str]:
    return {
        name
        for name, member in inspect.getmembers(cls)
        if not name.startswith("_") and (callable(member) or isinstance(member, property))
    }


@pytest.mark.parametrize("cls", [WgerClient, WriteSession, GuardedTransport])
def test_no_public_method_is_named_like_a_deletion(cls: type) -> None:
    assert not {name for name in _public_methods(cls) if _FORBIDDEN_NAME.search(name)}


def test_write_session_surface_is_only_create_and_update_own_routine() -> None:
    assert _public_methods(WriteSession) == {
        "create_routine",
        "create_day",
        "create_slot",
        "create_slot_entry",
        "create_config",
        "update_routine",
        "end_routine_early",
        "close",
        "closed",
        "reason",
        "snapshot_ids",
        "snapshot_period",
        "created_routines",
    }


def test_client_public_surface_reads_and_only_opens_write_sessions() -> None:
    assert _public_methods(WgerClient) == {
        "from_settings",
        "get_routine",
        "get_routine_structure",
        "list_routines",
        "list_sessions",
        "list_logs",
        "list_measurement_categories",
        "list_measurements",
        "exercise_ids_by_uuid",
        "exercise_id",
        "begin_write",
        "close",
    }


def test_gateway_source_never_builds_a_delete_or_put_request() -> None:
    """Só o transporte cita DELETE, e só para recusá-lo."""
    offenders = []
    pattern = re.compile(r"""\.delete\(|\.put\(|["'](DELETE|PUT)["']""")
    for source in sorted(_PACKAGE_DIR.glob("*.py")):
        if source.name == "transport.py":
            continue
        for number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{source.name}:{number}: {line.strip()}")
    assert offenders == []


def _guarded_client() -> httpx.Client:
    return httpx.Client(base_url=BASE, transport=GuardedTransport(httpx.HTTPTransport()))


@pytest.mark.parametrize("path", _DETAIL_PATHS)
def test_transport_refuses_delete_without_touching_the_network(path: str) -> None:
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        anything = router.route().mock(return_value=httpx.Response(204))
        with _guarded_client() as http, pytest.raises(WgerWriteRefused):
            http.delete(path)
        assert anything.call_count == 0
        assert router.calls.call_count == 0


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PATCH", "/api/v2/day/19/"),
        ("PATCH", "/api/v2/slot/20/"),
        ("PATCH", "/api/v2/slot-entry/25/"),
        ("PATCH", "/api/v2/sets-config/25/"),
        ("PATCH", "/api/v2/workoutsession/3/"),
        ("PATCH", "/api/v2/routine/"),
        ("PATCH", "/api/v2/routine/7/structure/"),
        ("PATCH", "/api/v2/routine/7/../../day/19/"),
        ("PUT", "/api/v2/routine/7/"),
        ("PUT", "/api/v2/day/19/"),
        ("TRACE", "/api/v2/routine/7/"),
    ],
)
def test_transport_refuses_put_patch_and_odd_methods_outside_allowed_routes(
    method: str, path: str
) -> None:
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        router.route().mock(return_value=httpx.Response(200, json={}))
        with _guarded_client() as http, pytest.raises(WgerWriteRefused):
            http.request(method, path, json={"name": "x"})
        assert router.calls.call_count == 0


def test_transport_refuses_method_override_header() -> None:
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        router.route().mock(return_value=httpx.Response(200, json={}))
        with _guarded_client() as http, pytest.raises(WgerWriteRefused):
            http.post(
                "/api/v2/routine/7/",
                headers={"X-HTTP-Method-Override": "DELETE"},
                json={},
            )
        assert router.calls.call_count == 0


def test_transport_lets_patch_reach_routine_detail() -> None:
    """Guarda: a única edição permitida (nome e datas da rotina) passa."""
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        patch = router.patch("/api/v2/routine/7/").mock(return_value=httpx.Response(200, json={}))
        with _guarded_client() as http:
            http.patch("/api/v2/routine/7/", json={"name": "novo"})
        assert patch.call_count == 1


def test_transport_honors_a_base_path_prefix() -> None:
    base = "http://wger.test/wger"
    with respx.mock(base_url=base) as router:
        patch = router.patch("/api/v2/routine/7/").mock(return_value=httpx.Response(200, json={}))
        transport = GuardedTransport(httpx.HTTPTransport(), base_path="/wger")
        with httpx.Client(base_url=base, transport=transport) as http:
            http.patch("/api/v2/routine/7/", json={"name": "novo"})
            with pytest.raises(WgerWriteRefused):
                http.patch("/api/v2/day/19/", json={"name": "novo"})
        assert patch.call_count == 1
        assert router.calls.call_count == 1


def test_client_refuses_delete_before_even_logging_in(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    """Nem o login sai: a recusa vem antes de pedir token."""
    wger.route().mock(return_value=httpx.Response(204))
    with pytest.raises(WgerWriteRefused):
        client._request("DELETE", "/api/v2/routine/7/")
    assert wger.calls.call_count == 0
