"""Rascunho da rotina do wger: ``RoutineDraft`` → ``DayDraft`` → ``SlotDraft`` → ``EntryDraft`` →
``ConfigDraft``.

Dataclasses imutáveis com os campos que a API do wger 2.7 pede para **criar** cada recurso (spike
T-008, ``docs/spikes/S-api-rotinas.md``). Nenhum nó tem ``id``: o rascunho só descreve o que criar;
não decide nada sobre apagar ou editar. Quem grava (T-026, pelo gateway do T-025) cria os nós de
cima para baixo e passa o id do pai a ``payload``.

``payload(pai)`` devolve o corpo do POST, já com os tipos que o wger devolve na resposta
(``tests/fixtures/wger/``); ``to_dict()`` é a árvore inteira sem os ids dos pais, para o golden e
para o snapshot de conferência.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import IntEnum, StrEnum
from typing import Any, Literal

Payload = dict[str, Any]

ROUTINE_NAME_MAX_LENGTH = 25
ROUTINE_DESCRIPTION_MAX_LENGTH = 1000
ROUTINE_MAX_DAYS = 120
DAY_NAME_MAX_LENGTH = 20
SLOT_COMMENT_MAX_LENGTH = 200
ENTRY_COMMENT_MAX_LENGTH = 100
"""Limites dos modelos do wger 2.7 (``wger/manager/models``)."""

DAY_TYPE = "custom"
WEIGHT_UNIT_KG = 1


class EntryType(StrEnum):
    """Tipo da entrada (``SlotEntry.type``): normal, ou isometria (``iso``) para tempo."""

    NORMAL = "normal"
    ISO = "iso"


class RepetitionUnit(IntEnum):
    """Unidade de repetição do wger (``repetition_unit``): 1 = Repetitions, 3 = Seconds."""

    REPETITIONS = 1
    SECONDS = 3


class ConfigKind(StrEnum):
    """Config por iteração que o Coach grava na F1. Sem ``weight`` (P-08, opção a)."""

    SETS = "sets"
    REPETITIONS = "repetitions"
    MAX_REPETITIONS = "max-repetitions"
    RIR = "rir"
    REST = "rest"

    @property
    def endpoint(self) -> str:
        """Recurso da API v2 onde a config é criada (``/api/v2/<endpoint>/``)."""
        return f"{self.value}-config"


_DECIMAL_PLACES: dict[ConfigKind, int] = {
    ConfigKind.REPETITIONS: 2,
    ConfigKind.MAX_REPETITIONS: 2,
    ConfigKind.RIR: 1,
}
"""Configs que o wger serializa como decimal em texto («8.00», «2.0»); sets e rest são inteiros."""


def _config_value(kind: ConfigKind, value: int) -> int | str:
    places = _DECIMAL_PLACES.get(kind)
    if places is None:
        return value
    return str(Decimal(value).quantize(Decimal(1).scaleb(-places)))


@dataclass(frozen=True, slots=True)
class ConfigDraft:
    """Valor de uma config numa iteração (semana do mesociclo). Substitui (``r``), sem passo."""

    kind: ConfigKind
    iteration: int
    value: int
    operation: Literal["r"] = "r"
    step: Literal["na"] = "na"
    repeat: bool = False

    def _fields(self) -> Payload:
        return {
            "iteration": self.iteration,
            "value": _config_value(self.kind, self.value),
            "operation": self.operation,
            "step": self.step,
            "repeat": self.repeat,
            "requirements": None,
        }

    def payload(self, slot_entry: int) -> Payload:
        """Corpo do POST em ``/api/v2/<kind.endpoint>/``."""
        return {"slot_entry": slot_entry, **self._fields()}

    def to_dict(self) -> Payload:
        return {"kind": str(self.kind), **self._fields()}


@dataclass(frozen=True, slots=True)
class EntryDraft:
    """Um exercício no slot (``SlotEntry``), com as configs de todas as iterações."""

    order: int
    exercise: int
    type: EntryType
    repetition_unit: RepetitionUnit
    comment: str
    configs: tuple[ConfigDraft, ...]

    def _fields(self) -> Payload:
        return {
            "order": self.order,
            "exercise": self.exercise,
            "type": str(self.type),
            "repetition_unit": int(self.repetition_unit),
            "repetition_rounding": None,
            "weight_unit": WEIGHT_UNIT_KG,
            "weight_rounding": None,
            "comment": self.comment,
            "config": {},
        }

    def payload(self, slot: int) -> Payload:
        """Corpo do POST em ``/api/v2/slot-entry/``."""
        return {"slot": slot, **self._fields()}

    def to_dict(self) -> Payload:
        return {**self._fields(), "configs": [c.to_dict() for c in self.configs]}


@dataclass(frozen=True, slots=True)
class SlotDraft:
    """Um slot do dia: um exercício, ou duas ou mais entradas quando é superset."""

    order: int
    comment: str
    entries: tuple[EntryDraft, ...]

    def _fields(self) -> Payload:
        return {"order": self.order, "comment": self.comment, "config": {}}

    def payload(self, day: int) -> Payload:
        """Corpo do POST em ``/api/v2/slot/``."""
        return {"day": day, **self._fields()}

    def to_dict(self) -> Payload:
        return {**self._fields(), "entries": [e.to_dict() for e in self.entries]}


@dataclass(frozen=True, slots=True)
class DayDraft:
    """Um treino da sequência, na ordem dela («Treino A» é o ``order`` 1). Nunca é descanso: dia
    de descanso não entra na rotina (spec § Estrutura do mesociclo, rev. 45)."""

    order: int
    name: str
    description: str
    slots: tuple[SlotDraft, ...]

    def _fields(self) -> Payload:
        return {
            "order": self.order,
            "name": self.name,
            "description": self.description,
            "is_rest": False,
            "need_logs_to_advance": False,
            "type": DAY_TYPE,
            "config": {},
        }

    def payload(self, routine: int) -> Payload:
        """Corpo do POST em ``/api/v2/day/``."""
        return {"routine": routine, **self._fields()}

    def to_dict(self) -> Payload:
        return {**self._fields(), "slots": [s.to_dict() for s in self.slots]}


@dataclass(frozen=True, slots=True)
class RoutineDraft:
    """A rotina nova do mesociclo: os treinos da sequência, repetidos a cada volta (progressão +
    recalibração), do ``start`` ao ``end``."""

    name: str
    description: str
    start: date
    end: date
    days: tuple[DayDraft, ...]

    def _fields(self) -> Payload:
        return {
            "name": self.name,
            "description": self.description,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "fit_in_week": False,
            "is_template": False,
            "is_public": False,
        }

    def payload(self) -> Payload:
        """Corpo do POST em ``/api/v2/routine/``."""
        return self._fields()

    def to_dict(self) -> Payload:
        return {**self._fields(), "days": [d.to_dict() for d in self.days]}
