"""O repositório SQL grava os snapshots em ``coach.routine_snapshot`` numa transação só."""

from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select

from coach.db.models import RoutineSnapshot
from coach.db.session import build_engine, build_session_factory
from coach.wger import RoutineSnapshotRecord, SqlSnapshotRepository

pytestmark = pytest.mark.docker


def test_sql_repository_persists_every_record(
    coach_database_url: str, fixture: Callable[[str], Any]
) -> None:
    structure = fixture("routine-structure.json")
    engine = build_engine(coach_database_url)
    factory = build_session_factory(engine)
    repository = SqlSnapshotRepository(factory)

    ids = repository.save(
        [
            RoutineSnapshotRecord(reason="novo mesociclo", wger_routine_id=7, content=structure),
            RoutineSnapshotRecord(reason="novo mesociclo", wger_routine_id=None, content={}),
        ]
    )

    with factory() as session:
        rows = {
            row.id: row
            for row in session.scalars(select(RoutineSnapshot).where(RoutineSnapshot.id.in_(ids)))
        }
    engine.dispose()
    assert len(ids) == 2
    assert rows[ids[0]].content == structure
    assert rows[ids[0]].wger_routine_id == 7
    assert rows[ids[1]].wger_routine_id is None
    assert rows[ids[1]].reason == "novo mesociclo"


def test_sql_repository_is_all_or_nothing(coach_database_url: str) -> None:
    engine = build_engine(coach_database_url)
    factory = build_session_factory(engine)
    repository = SqlSnapshotRepository(factory)
    with factory() as session:
        before = len(session.scalars(select(RoutineSnapshot)).all())

    with pytest.raises(Exception):  # noqa: B017 - qualquer erro do banco serve
        repository.save(
            [
                RoutineSnapshotRecord(reason="ok", wger_routine_id=1, content={"a": 1}),
                RoutineSnapshotRecord(reason=None, wger_routine_id=2, content={}),  # type: ignore[arg-type]
            ]
        )

    with factory() as session:
        after = len(session.scalars(select(RoutineSnapshot)).all())
    engine.dispose()
    assert after == before
