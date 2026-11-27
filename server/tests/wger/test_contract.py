"""Contrato contra o wger 2.7 da stack: grava uma rotina pequena e lê de volta igual.

Precisa da stack do T-004 de pé (``docs/DEPLOY.md``) e de um usuário de teste:
``COACH_WGER_URL``, ``COACH_WGER_USER`` e ``COACH_WGER_PASSWORD`` no ambiente
(ver ``coach/wger/README.md``). Sem eles, ou sem o wger respondendo, pula com
motivo. Cada execução cria uma rotina nova no wger: nada é apagado, por regra.
O snapshot vai para um Postgres de teste migrado, e fica lá.
"""

import json
import os
from collections.abc import Callable, Iterator
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from coach.db.models import RoutineSnapshot
from coach.db.session import build_engine, build_session_factory
from coach.wger import (
    ConfigKind,
    DayCreate,
    IterationConfigCreate,
    RoutineCreate,
    RoutineUpdate,
    SlotCreate,
    SlotEntryCreate,
    SqlSnapshotRepository,
    WgerClient,
    WgerCredentials,
)

pytestmark = pytest.mark.docker

_TZ = ZoneInfo("America/Sao_Paulo")


@pytest.fixture(scope="module")
def wger_credentials() -> tuple[str, WgerCredentials]:
    url = os.environ.get("COACH_WGER_URL")
    user = os.environ.get("COACH_WGER_USER")
    password = os.environ.get("COACH_WGER_PASSWORD")
    if not (url and user and password):
        pytest.skip(
            "wger da stack exigido: defina COACH_WGER_URL, COACH_WGER_USER e COACH_WGER_PASSWORD"
        )
    try:
        httpx.get(f"{url.rstrip('/')}/api/v2/", timeout=5).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"wger da stack não respondeu em {url}: {exc}")
    return url, WgerCredentials(username=user, password=password)


@pytest.fixture
def repository(coach_database_url: str) -> Iterator[SqlSnapshotRepository]:
    engine = build_engine(coach_database_url)
    yield SqlSnapshotRepository(build_session_factory(engine))
    engine.dispose()


def _configs(entry: dict[str, Any], key: str) -> list[tuple[int, str, bool]]:
    return [(c["iteration"], f"{float(c['value']):g}", c["repeat"]) for c in entry[key]]


def test_small_routine_round_trips_and_snapshot_stays_in_the_database(
    wger_credentials: tuple[str, WgerCredentials],
    repository: SqlSnapshotRepository,
    coach_database_url: str,
    fixture: Callable[[str], Any],
) -> None:
    url, credentials = wger_credentials
    squat = UUID(fixture("exercise-agachamento.json")["uuid"])
    stamp = datetime.now(_TZ).strftime("%m%d %H%M%S")
    start = datetime.now(_TZ).date() + timedelta(days=1)
    end = start + timedelta(days=27)

    with WgerClient(url, credentials, snapshots=repository) as client:
        exercise = client.exercise_id(squat)
        with client.begin_write("T-025 contrato: rotina nova", []) as session:
            routine = session.create_routine(
                RoutineCreate(
                    name=f"T-025 {stamp}",
                    description="Contrato do gateway",
                    start=start,
                    end=end,
                    fit_in_week=True,
                )
            )
            day = session.create_day(DayCreate(routine=routine.id, order=1, name="Forca A"))
            rest = session.create_day(
                DayCreate(routine=routine.id, order=2, name="Descanso", is_rest=True)
            )
            slot = session.create_slot(SlotCreate(day=day.id, order=1, comment="Agachamento"))
            entry = session.create_slot_entry(
                SlotEntryCreate(slot=slot.id, exercise=exercise, order=1)
            )
            for kind, iteration, value, repeat in [
                (ConfigKind.SETS, 1, 4, True),
                (ConfigKind.SETS, 4, 2, False),
                (ConfigKind.REPETITIONS, 1, 8, True),
                (ConfigKind.MAX_REPETITIONS, 1, 12, True),
                (ConfigKind.RIR, 1, 2, True),
                (ConfigKind.REST, 1, 120, True),
            ]:
                session.create_config(
                    kind,
                    IterationConfigCreate(
                        slot_entry=entry.id, iteration=iteration, value=value, repeat=repeat
                    ),
                )
            renamed = session.update_routine(routine.id, RoutineUpdate(name=f"T-025 {stamp} ok"))

        assert renamed.name == f"T-025 {stamp} ok"
        structure = client.get_routine_structure(routine.id)
        assert structure["name"] == f"T-025 {stamp} ok"
        assert date.fromisoformat(structure["start"]) == start
        assert [(d["id"], d["is_rest"]) for d in structure["days"]] == [
            (day.id, False),
            (rest.id, True),
        ]
        [read_entry] = structure["days"][0]["slots"][0]["entries"]
        assert (read_entry["id"], read_entry["exercise"]) == (entry.id, exercise)
        assert _configs(read_entry, "set_nr_configs") == [(1, "4", True), (4, "2", False)]
        assert _configs(read_entry, "repetitions_configs") == [(1, "8", True)]
        assert _configs(read_entry, "max_repetitions_configs") == [(1, "12", True)]
        assert _configs(read_entry, "rir_configs") == [(1, "2", True)]
        assert _configs(read_entry, "rest_configs") == [(1, "120", True)]

        later = client.begin_write("T-025 contrato: antes de mexer de novo", [routine.id])
        later.close()

    engine = build_engine(coach_database_url)
    with build_session_factory(engine)() as db:
        snapshot = db.scalars(
            select(RoutineSnapshot).where(RoutineSnapshot.id.in_(later.snapshot_ids))
        ).one()
    engine.dispose()
    assert snapshot.wger_routine_id == routine.id
    assert json.loads(json.dumps(snapshot.content)) == structure
