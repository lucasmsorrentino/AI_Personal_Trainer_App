"""Gateway do wger: o único código do Coach que fala com a API do wger.

Lê à vontade; escreve só dentro de uma :class:`WriteSession`, que nasce de
:meth:`WgerClient.begin_write` depois de gravar o snapshot das rotinas afetadas.
Não existe método que apague, e o transporte recusa DELETE antes da rede.
"""

from coach.wger.auth import WgerCredentials
from coach.wger.client import WgerClient, WriteSession
from coach.wger.errors import (
    WgerAuthError,
    WgerError,
    WgerNotFound,
    WgerUnavailable,
    WgerValidationError,
    WgerWriteRefused,
)
from coach.wger.models import (
    ConfigKind,
    Day,
    DayCreate,
    Exercise,
    IterationConfig,
    IterationConfigCreate,
    Routine,
    RoutineCreate,
    RoutineUpdate,
    Slot,
    SlotCreate,
    SlotEntry,
    SlotEntryCreate,
)
from coach.wger.settings import WgerSettings
from coach.wger.snapshots import RoutineSnapshotRecord, SnapshotRepository, SqlSnapshotRepository
from coach.wger.transport import GuardedTransport

__all__ = [
    "ConfigKind",
    "Day",
    "DayCreate",
    "Exercise",
    "GuardedTransport",
    "IterationConfig",
    "IterationConfigCreate",
    "Routine",
    "RoutineCreate",
    "RoutineSnapshotRecord",
    "RoutineUpdate",
    "Slot",
    "SlotCreate",
    "SlotEntry",
    "SlotEntryCreate",
    "SnapshotRepository",
    "SqlSnapshotRepository",
    "WgerAuthError",
    "WgerClient",
    "WgerCredentials",
    "WgerError",
    "WgerNotFound",
    "WgerSettings",
    "WgerUnavailable",
    "WgerValidationError",
    "WgerWriteRefused",
    "WriteSession",
]
