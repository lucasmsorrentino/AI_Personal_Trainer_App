"""Snapshot da rotina antes de escrever no wger (o wger não desfaz).

O gateway fala com o banco por :class:`SnapshotRepository`, um protocolo: o
teste unitário usa um falso; a produção usa :class:`SqlSnapshotRepository`, que
grava em ``coach.routine_snapshot`` (modelo do T-020).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from coach.db.models import RoutineSnapshot


@dataclass(frozen=True)
class RoutineSnapshotRecord:
    """Um snapshot a gravar: rotina afetada (``None`` se não há) e o conteúdo completo."""

    reason: str
    wger_routine_id: int | None
    content: dict[str, Any] = field(default_factory=dict)
    plan_version_id: UUID | None = None


class SnapshotRepository(Protocol):
    """Grava os snapshots de uma vez e devolve os ids, na ordem; falha levanta."""

    def save(self, records: Sequence[RoutineSnapshotRecord]) -> list[UUID]: ...


class SqlSnapshotRepository:
    """Grava em ``coach.routine_snapshot`` numa transação só: todos ou nenhum."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save(self, records: Sequence[RoutineSnapshotRecord]) -> list[UUID]:
        rows = [
            RoutineSnapshot(
                reason=record.reason,
                wger_routine_id=record.wger_routine_id,
                content=record.content,
                plan_version_id=record.plan_version_id,
            )
            for record in records
        ]
        with self._session_factory.begin() as session:
            session.add_all(rows)
            session.flush()
            return [row.id for row in rows]
