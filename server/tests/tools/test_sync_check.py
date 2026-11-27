import json
import runpy
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://wger.test"
ARGS = [
    "--url",
    BASE,
    "--user",
    "atleta",
    "--since",
    "2026-10-26T00:00:00-03:00",
    "--until",
    "2026-10-28T00:00:00-03:00",
]
OTHER_ID = "01a1b9e2-0baa-71d1-b697-f32a3ff7d999"


@pytest.fixture
def main(monkeypatch: pytest.MonkeyPatch) -> Callable[..., int]:
    monkeypatch.setenv("COACH_WGER_PASSWORD", "senha-ficticia")
    return runpy.run_path(str(ROOT / "tools/sync_check/__main__.py"))["main"]


@pytest.fixture
def records() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    # Respostas reais do wger 2.7 capturadas pelo T-008, sem rede.
    source = ROOT / "tests/fixtures/wger"
    session = json.loads((source / "workoutsession.json").read_text(encoding="utf-8"))
    log = json.loads((source / "workoutlog-vinculado.json").read_text(encoding="utf-8"))
    return [session], [log]


def page(records: list[dict[str, Any]], *, count: int | None = None) -> dict[str, Any]:
    return {
        "count": len(records) if count is None else count,
        "next": None,
        "previous": None,
        "results": records,
    }


def read_report(capsys: Any) -> dict[str, Any]:
    output = capsys.readouterr().out
    assert output.strip(), "O conferidor deve listar as sessões, logs e problemas em JSON"
    return json.loads(output)


@pytest.fixture
def api() -> Any:
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        router.post("/allauth/app/v1/auth/login").respond(
            200, json={"meta": {"access_token": "access", "refresh_token": "refresh"}}
        )
        yield router


def serve(api: Any, sessions: list[dict[str, Any]], logs: list[dict[str, Any]]) -> None:
    api.get("/api/v2/workoutsession/").respond(200, json=page(sessions))
    api.get("/api/v2/workoutlog/").respond(200, json=page(logs))


@pytest.mark.parametrize("same_id", [True, False], ids=["uuid", "inicio-com-fuso"])
def test_detecta_sessao_duplicada(
    main: Any, records: Any, api: Any, capsys: Any, same_id: bool
) -> None:
    sessions, logs = records
    duplicate = deepcopy(sessions[0])
    if same_id:
        duplicate["datetime_start"] = "2026-10-26T20:00:00-03:00"
    else:
        duplicate["id"] = OTHER_ID
        duplicate["datetime_start"] = "2026-10-26T22:00:00Z"
    serve(api, sessions + [duplicate], logs)
    assert main(ARGS) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert any(i["code"] == f"duplicate_session_{'id' if same_id else 'start'}" for i in issues)


@pytest.mark.parametrize("field", ["routine", "slot_entry", "iteration"])
@pytest.mark.parametrize("missing", [False, True], ids=["nulo", "ausente"])
def test_detecta_log_orfao(
    main: Any, records: Any, api: Any, capsys: Any, field: str, missing: bool
) -> None:
    sessions, logs = records
    if missing:
        logs[0].pop(field)
    else:
        logs[0][field] = None
    serve(api, sessions, logs)
    assert main(ARGS) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert any(i["code"] == "orphan_log" and field in i["fields"] for i in issues)


@pytest.mark.parametrize("same_id", [True, False], ids=["uuid", "mesmo-evento"])
def test_detecta_log_duplicado(
    main: Any, records: Any, api: Any, capsys: Any, same_id: bool
) -> None:
    sessions, logs = records
    duplicate = deepcopy(logs[0])
    if same_id:
        duplicate["date"] = "2026-10-27T19:16:00-03:00"
    else:
        duplicate["id"] = OTHER_ID
        duplicate["date"] = "2026-10-27T22:15:00Z"
    serve(api, sessions, logs + [duplicate])
    assert main(ARGS) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert any(i["code"] == f"duplicate_log_{'id' if same_id else 'event'}" for i in issues)


def test_tudo_certo_sai_com_zero(main: Any, records: Any, api: Any, capsys: Any) -> None:
    sessions, logs = records
    serve(api, sessions, logs)
    assert main(ARGS) == 0  # Guarda: o esqueleto já retorna zero.
    report = read_report(capsys)
    assert report["sessions"] == sessions
    assert report["logs"] == logs
    assert report["issues"] == []
    for call in api.calls:
        if call.request.url.path.startswith("/api/"):
            assert call.request.method == "GET"
            assert call.request.headers["Authorization"] == "Bearer access"
    login = api.calls[0].request
    assert json.loads(login.content)["username"] == "atleta"


def test_series_e_lados_distintos_nao_sao_duplicatas(
    main: Any, records: Any, api: Any, capsys: Any
) -> None:
    sessions, logs = records
    next_set = deepcopy(logs[0])
    next_set.update(id=OTHER_ID, date="2026-10-27T19:17:00-03:00")
    other_side = deepcopy(logs[0])
    other_side.update(id="01a1b9e2-0baa-71d1-b697-f32a3ff7d998", slot_entry=26)
    serve(api, sessions, logs + [next_set, other_side])
    assert main(ARGS) == 0
    assert read_report(capsys)["issues"] == []


def test_periodo_e_semiaberto_com_fuso(main: Any, records: Any, api: Any, capsys: Any) -> None:
    sessions, logs = records
    sessions[0]["datetime_start"] = "2026-10-26T03:00:00Z"  # Limite inicial incluído.
    logs[0]["date"] = "2026-10-28T03:00:00Z"  # Limite final excluído.
    serve(api, sessions, logs)
    assert main(ARGS) == 0
    report = read_report(capsys)
    assert len(report["sessions"]) == 1
    assert report["logs"] == []


def test_busca_paginas_e_acha_defeito_na_ultima(
    main: Any, records: Any, api: Any, capsys: Any
) -> None:
    sessions, logs = records
    orphan = deepcopy(logs[0])
    orphan.update(id=OTHER_ID, routine=None)
    api.get("/api/v2/workoutsession/").respond(200, json=page(sessions))
    route = api.get("/api/v2/workoutlog/").mock(
        side_effect=[
            httpx.Response(200, json=page(logs, count=2)),
            httpx.Response(200, json=page([orphan], count=2)),
        ]
    )
    assert main(ARGS) == 1
    assert json.loads(capsys.readouterr().out)["issues"][0]["code"] == "orphan_log"
    assert route.calls[1].request.url.params["offset"] == "1"


@pytest.mark.parametrize("body", [{"count": 1, "results": []}, {"detail": "erro"}])
def test_paginacao_incompleta_nao_vira_sucesso(main: Any, api: Any, capsys: Any, body: Any) -> None:
    api.get("/api/v2/workoutsession/").respond(200, json=body)
    assert main(ARGS) == 2
    assert "Não foi possível" in capsys.readouterr().err


def test_falha_de_autenticacao_nao_expoe_segredo(main: Any, api: Any, capsys: Any) -> None:
    api.post("/allauth/app/v1/auth/login").respond(403, json={"password": "senha-ficticia"})
    assert main(ARGS) == 2
    captured = capsys.readouterr()
    assert "senha-ficticia" not in captured.out + captured.err
    assert "Não foi possível" in captured.err


def test_timestamp_sem_fuso_na_api_nao_vira_sucesso(
    main: Any, records: Any, api: Any, capsys: Any
) -> None:
    sessions, logs = records
    logs[0]["date"] = "2026-10-27T19:15:00"
    serve(api, sessions, logs)
    assert main(ARGS) == 2
    assert "Não foi possível" in capsys.readouterr().err


@pytest.mark.parametrize(
    "since,until",
    [
        ("2026-10-26T00:00:00", "2026-10-28T00:00:00-03:00"),
        ("2026-10-28T00:00:00-03:00", "2026-10-26T00:00:00-03:00"),
    ],
)
def test_recusa_periodo_invalido_antes_da_rede(main: Any, since: str, until: str) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--url", BASE, "--user", "atleta", "--since", since, "--until", until])
    assert exc.value.code == 2
