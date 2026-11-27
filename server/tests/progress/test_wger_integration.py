"""Integração ``WgerClient`` → resumo (T-071, S1 do retorno do revisor).

O wger 2.7 aplica os filtros de query de verdade: ``?routine=`` exclui os
órfãos (``routine`` vazia) antes de qualquer contagem. Aqui o ``WgerClient``
é o de verdade e só a HTTP é falsa (respx), com um endpoint que filtra como o
servidor — a leitura tem de trazer o órfão da sessão do plano de volta, para
o resumo contá-lo sem somá-lo às séries realizadas.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
import respx

from coach.catalog import Catalog
from coach.domain.vocab import Weekday
from coach.progress import active_progress_text
from coach.wger import WgerClient, WgerCredentials
from tests.progress.conftest import ROUTINE_ID, SQUAT, day, prescription
from tests.progress.conftest import plan as make_plan

BASE_URL = "http://wger.test"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "wger"
SESSIONS = "/api/v2/workoutsession/"
LOGS = "/api/v2/workoutlog/"


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _login_ok() -> dict[str, Any]:
    """Login allauth headless sintético; tokens falsos, só a forma importa."""
    return {
        "status": 200,
        "data": {"user": {"id": 1, "display": "x"}},
        "meta": {
            "is_authenticated": True,
            "session_token": "sessao",
            "access_token": "access-1",
            "refresh_token": "refresh-1",
        },
    }


def _page(results: list[dict[str, Any]]) -> dict[str, Any]:
    return {"count": len(results), "next": None, "previous": None, "results": results}


def _filter_like_wger(payloads: list[dict[str, Any]]) -> Any:
    """Endpoint que aplica ``routine`` e ``session`` como o wger 2.7: exatos."""

    def handle(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        results = list(payloads)
        if "routine" in params:
            wanted = int(params["routine"])
            results = [item for item in results if item["routine"] == wanted]
        if "session" in params:
            results = [item for item in results if item["session"] == params["session"]]
        return httpx.Response(200, json=_page(results))

    return handle


class _ActiveVersion:
    """O mínimo de ``PlanVersionInfo`` que o serviço lê."""

    def __init__(self, plan: object, routine_id: int) -> None:
        self.plan = plan
        self.wger_routine_id = routine_id


class _ActiveStore:
    def __init__(self, active: object) -> None:
        self._active = active

    def active_version(self) -> object:
        return self._active


def test_the_summary_counts_the_orphan_the_exact_filter_hides(
    catalog: Catalog,
) -> None:
    """Uma série vinculada e uma órfã na mesma sessão do plano: o resumo conta
    1 órfã, sem somá-la às séries realizadas do exercício."""
    linked = _fixture("workoutlog-vinculado.json")  # rotina 7, sessão do plano
    orphan = {
        **_fixture("workoutlog-orfao.json"),
        "session": linked["session"],  # a mesma sessão do plano
        "exercise": 615,  # o mesmo exercício do log vinculado
    }
    orphan_elsewhere = {**orphan, "id": str(UUID(int=99)), "session": str(UUID(int=98))}
    other_routine = {**linked, "id": str(UUID(int=97)), "routine": 8}
    session_of_plan = _fixture("workoutsession.json")  # rotina 7
    exercise_map = [
        {"id": 615, "uuid": "ba481fe3-f2f7-4165-979f-c7d6bddd3c61"},
        {"id": 687, "uuid": "3717d144-7815-4a97-9a56-956fb889c996"},
    ]
    plan = _three_day_plan(catalog)

    with respx.mock(base_url=BASE_URL, assert_all_called=False) as wger:
        wger.post("/allauth/app/v1/auth/login").mock(
            return_value=httpx.Response(200, json=_login_ok())
        )
        wger.get("/api/v2/routine/7/").mock(
            return_value=httpx.Response(200, json=_fixture("routine.json"))
        )
        wger.get("/api/v2/routine/7/structure/").mock(
            return_value=httpx.Response(200, json=_fixture("routine-structure.json"))
        )
        exercise_route = wger.get("/api/v2/exercise/")
        exercise_route.mock(return_value=httpx.Response(200, json=_page(exercise_map)))
        wger.get(SESSIONS).mock(side_effect=_filter_like_wger([session_of_plan]))
        wger.get(LOGS).mock(
            side_effect=_filter_like_wger([linked, orphan, orphan_elsewhere, other_routine])
        )
        with WgerClient(BASE_URL, WgerCredentials("atleta", "senha-falsa")) as client:
            text = active_progress_text(
                client,
                _ActiveStore(_ActiveVersion(plan, ROUTINE_ID)),
                catalog,
                today=date(2026, 11, 4),
            )

    assert "1 série sem vínculo com o plano foi ignorada." in text
    # a órfã não vira série realizada: 1 feita das 3 planejadas do dia
    assert f"{catalog.get(SQUAT).name}: 1 treino, 1/3 séries" in text
    assert "2/3 séries" not in text


@pytest.mark.parametrize(
    ("turns_of_sessions", "orphan_read"),
    [
        (5, True),  # 5ª volta: progressão, 3 séries esperadas — falta 1, a órfã é lida
        (6, False),  # 6ª volta: recalibração, 2 esperadas — as 2 vinculadas completam
    ],
)
def test_the_orphan_read_follows_the_sets_of_the_turn_the_workout_falls_in(
    catalog: Catalog, turns_of_sessions: int, orphan_read: bool
) -> None:
    """Duas séries vinculadas e uma órfã na última sessão de uma sequência
    de treinos de 5 em 5 dias que começou em 26/10/2026 (cada sessão do
    mesmo dia abre volta nova): o que decide a leitura da órfã é a volta em
    que o treino cai — na 5ª (progressão, 3 esperadas) a leitura por sessão
    traz a órfã; na 6ª (recalibração, 2 esperadas) a sessão já está completa
    e a órfã nem é lida. O que a pessoa vê é a linha da órfã."""
    linked = _fixture("workoutlog-vinculado.json")
    sessions = []
    for n in range(turns_of_sessions):
        day_iso = date(2026, 10, 26) + timedelta(days=5 * n)
        base = dict(_fixture("workoutsession.json"))
        base.update(
            id=str(UUID(int=100 + n)),
            datetime_start=f"{day_iso}T19:00:00-03:00",
            datetime_end=f"{day_iso}T20:00:00-03:00",
        )
        sessions.append(base)
    two_linked = [
        {
            **linked,
            "id": str(UUID(int=10 + iteration)),
            "iteration": iteration,
            "session": sessions[-1]["id"],
        }
        for iteration in (1, 2)
    ]
    orphan = {
        **_fixture("workoutlog-orfao.json"),
        "session": sessions[-1]["id"],
        "exercise": 615,
    }
    exercise_map = [{"id": 615, "uuid": "ba481fe3-f2f7-4165-979f-c7d6bddd3c61"}]

    with respx.mock(base_url=BASE_URL, assert_all_called=False) as wger:
        wger.post("/allauth/app/v1/auth/login").mock(
            return_value=httpx.Response(200, json=_login_ok())
        )
        wger.get("/api/v2/routine/7/").mock(
            return_value=httpx.Response(200, json=_fixture("routine.json"))
        )
        wger.get("/api/v2/routine/7/structure/").mock(
            return_value=httpx.Response(200, json=_fixture("routine-structure.json"))
        )
        wger.get("/api/v2/exercise/").mock(
            return_value=httpx.Response(200, json=_page(exercise_map))
        )
        wger.get(SESSIONS).mock(side_effect=_filter_like_wger(sessions))
        wger.get(LOGS).mock(side_effect=_filter_like_wger([*two_linked, orphan]))
        with WgerClient(BASE_URL, WgerCredentials("atleta", "senha-falsa")) as client:
            text = active_progress_text(
                client,
                _ActiveStore(_ActiveVersion(_three_day_plan(catalog), ROUTINE_ID)),
                catalog,
                today=date(2026, 10, 26) + timedelta(days=5 * (turns_of_sessions - 1)),
            )

    assert ("1 série sem vínculo com o plano foi ignorada." in text) is orphan_read


def _three_day_plan(catalog: Catalog) -> object:
    return make_plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, SQUAT)),
        day(Weekday.FRIDAY, prescription(catalog, SQUAT)),
    )
