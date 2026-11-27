"""Leituras de sessões e logs da rotina (T-071): só GET, paginadas e filtradas aqui.

O respx finge a rede a partir das respostas reais do T-008. O wger 2.7 aplica
``?routine=`` e ``?session=`` de verdade (FilterSets oficiais) — e o filtro
exato esconde os órfãos (``routine`` vazia), que o resumo precisa contar.
Aqui o endpoint falso filtra como o servidor, e a última palavra segue sendo
do cliente.
"""

from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
import respx

from coach.wger import GuardedTransport, WgerClient, WgerWriteRefused
from coach.wger.models import WorkoutSession

SESSIONS = "/api/v2/workoutsession/"
LOGS = "/api/v2/workoutlog/"


def _page(results: list[dict[str, Any]], count: int) -> dict[str, Any]:
    return {"count": count, "next": None, "previous": None, "results": results}


def _filter_like_wger(payloads: list[dict[str, Any]]) -> Callable[[httpx.Request], httpx.Response]:
    """Endpoint de logs que aplica ``routine`` e ``session`` como o wger 2.7."""

    def handle(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        results = list(payloads)
        if "routine" in params:
            wanted = int(params["routine"])
            results = [item for item in results if item["routine"] == wanted]
        if "session" in params:
            results = [item for item in results if item["session"] == params["session"]]
        return httpx.Response(200, json=_page(results, count=len(results)))

    return handle


def test_list_sessions_walks_every_page_of_the_routine(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    first = fixture("workoutsession.json")
    second = {
        **first,
        "id": str(uuid4()),
        "day": 21,
        "datetime_start": "2026-10-28T19:00:00-03:00",
        "datetime_end": "2026-10-28T19:50:00-03:00",
    }
    route = wger.get(SESSIONS).mock(
        side_effect=[
            httpx.Response(200, json=_page([first], count=2)),
            httpx.Response(200, json=_page([second], count=2)),
        ]
    )

    sessions = client.list_sessions(7)

    assert [s.id for s in sessions] == [
        UUID("01a1b9e2-0baa-71d1-b697-f32a3ff7d47e"),
        UUID(second["id"]),
    ]
    assert sessions[0].impression == "3"
    assert [c.request.url.params.get("offset") for c in route.calls] == ["0", "1"]


def test_list_sessions_filters_the_routine_on_our_side(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    """Se o servidor ignorar o ``?routine=``, a lista sai limpa de qualquer jeito."""
    mine = fixture("workoutsession.json")
    other = {**mine, "id": str(uuid4()), "routine": 8}
    route = wger.get(SESSIONS).mock(
        return_value=httpx.Response(200, json=_page([other, mine], count=2))
    )

    sessions = client.list_sessions(7)

    assert [s.routine for s in sessions] == [7]
    assert route.calls.last.request.url.params["routine"] == "7"


def test_list_logs_walks_every_page_of_the_routine(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    first = fixture("workoutlog-vinculado.json")
    second = {**first, "id": str(uuid4()), "weight": "62.50"}
    wger.get(SESSIONS).mock(return_value=httpx.Response(200, json=_page([], count=0)))
    route = wger.get(LOGS).mock(
        side_effect=[
            httpx.Response(200, json=_page([first], count=2)),
            httpx.Response(200, json=_page([second], count=2)),
        ]
    )

    logs = client.list_logs(7)

    assert [log.exercise for log in logs] == [615, 615]
    assert [c.request.url.params.get("offset") for c in route.calls] == ["0", "1"]


def test_list_logs_recovers_the_orphans_of_the_plan_sessions(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    """O ``?routine=`` do wger 2.7 é exato: o órfão (rotina vazia) não volta
    por ele. As sessões do plano dizem onde procurar — o órfão de dentro do
    plano atravessa; o de outra sessão e o de outra rotina, não."""
    linked = fixture("workoutlog-vinculado.json")
    orphan = {**fixture("workoutlog-orfao.json"), "session": linked["session"]}
    orphan_elsewhere = {**orphan, "id": str(uuid4()), "session": str(uuid4())}
    other_routine = {**linked, "id": str(uuid4()), "routine": 8}
    sessao_do_plano = fixture("workoutsession.json")
    wger.get(SESSIONS).mock(
        return_value=httpx.Response(200, json=_page([sessao_do_plano], count=1))
    )
    wger.get(LOGS).mock(
        side_effect=_filter_like_wger([linked, orphan, orphan_elsewhere, other_routine])
    )

    logs = client.list_logs(7)

    assert [log.id for log in logs] == [UUID(linked["id"]), UUID(orphan["id"])]
    assert [log.routine for log in logs] == [7, None]


def test_complete_session_needs_no_extra_log_read(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    linked = fixture("workoutlog-vinculado.json")
    session = WorkoutSession.model_validate(fixture("workoutsession.json"))
    linked_series = [
        {**linked, "id": str(uuid4()), "iteration": iteration}
        for iteration in range(1, 5)
    ]
    wger.get(LOGS).mock(side_effect=_filter_like_wger(linked_series))

    logs = client.list_logs(
        7,
        sessions=[session],
        expected_series_by_session={session.id: 4},
    )

    assert len(logs) == 4
    session_params = [
        call.request.url.params.get("session")
        for call in wger.calls
        if call.request.url.path == LOGS
    ]
    assert session_params == [None]


def test_incomplete_session_still_brings_its_orphans(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    linked = fixture("workoutlog-vinculado.json")
    session = WorkoutSession.model_validate(fixture("workoutsession.json"))
    linked_series = [
        {**linked, "id": str(uuid4()), "iteration": iteration}
        for iteration in range(1, 4)
    ]
    orphan = {**fixture("workoutlog-orfao.json"), "session": str(session.id)}

    def handle(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        results = [orphan] if "session" in params else linked_series
        return httpx.Response(200, json=_page(results, count=len(results)))

    wger.get(LOGS).mock(side_effect=handle)

    logs = client.list_logs(
        7,
        sessions=[session],
        expected_series_by_session={session.id: 4},
    )

    assert [log.id for log in logs] == [
        *(UUID(item["id"]) for item in linked_series),
        UUID(orphan["id"]),
    ]
    session_params = [
        call.request.url.params.get("session")
        for call in wger.calls
        if call.request.url.path == LOGS
    ]
    assert session_params == [None, str(session.id)]


def test_the_new_reads_talk_to_the_api_with_get_only(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    wger.get(SESSIONS).mock(return_value=httpx.Response(200, json=_page([], count=0)))
    wger.get(LOGS).mock(return_value=httpx.Response(200, json=_page([], count=0)))

    client.list_sessions(7)
    client.list_logs(7)

    api_calls = [c for c in wger.calls if c.request.url.path.startswith("/api/v2/")]
    assert api_calls, "as leituras novas deveriam bater na API"
    assert {c.request.method for c in api_calls} == {"GET"}


class _RecordingTransport(httpx.BaseTransport):
    """Transporte interno falso: registra o que tentaria sair para a rede."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(500)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("DELETE", "/api/v2/workoutlog/0b5d3c2e-0000-4000-8000-000000000000/"),
        ("PATCH", "/api/v2/workoutsession/3/"),
    ],
)
def test_the_guarded_transport_refuses_writes_before_the_network(
    method: str, path: str
) -> None:
    """Escrita na API não passa: mesmo quem usa o ``httpx.Client`` direto
    esbarra no ``GuardedTransport`` e nada chega à rede."""
    inner = _RecordingTransport()
    with (
        httpx.Client(transport=GuardedTransport(inner)) as http,
        pytest.raises(WgerWriteRefused),
    ):
        http.request(method, path, json={"notes": "x"})

    assert inner.requests == []  # a recusa veio antes de qualquer tráfego
