"""Schemas Pydantic dos recursos do wger 2.7 que o Coach usa.

Rotina e sessões: campos e limites conferidos pelo spike T-008
(``docs/spikes/S-api-rotinas.md``). Medição: spike T-102
(``docs/spikes/S-medicoes-canal.md``). Os modelos de resposta ignoram campos
extras (o wger pode crescer); os de criação são fechados (``extra="forbid"``)
para nada inesperado sair para a API.
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

#: Nome de rotina no wger 2.7: no máximo 25 caracteres.
ROUTINE_NAME_MAX = 25

DayType = Literal["custom", "enom", "amrap", "hiit", "tabata", "edt", "rft", "afap"]
EntryType = Literal["normal", "warmup", "dropset", "myo", "partial", "forced", "tut", "iso", "jump"]
Operation = Literal["r", "+", "-"]
Step = Literal["na", "abs", "percent"]


class _Response(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class _Create(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Routine(_Response):
    """Rotina (mesociclo) como o wger devolve."""

    id: int
    name: str
    description: str = ""
    start: date
    end: date
    fit_in_week: bool = False
    is_template: bool = False
    is_public: bool = False
    created: datetime | None = None


class RoutineCreate(_Create):
    """Corpo do POST ``/api/v2/routine/``."""

    name: str = Field(min_length=1, max_length=ROUTINE_NAME_MAX)
    description: str = ""
    start: date
    end: date
    fit_in_week: bool = False
    is_template: bool = False
    is_public: bool = False

    @model_validator(mode="after")
    def _end_not_before_start(self) -> Self:
        if self.end < self.start:
            raise ValueError("end antes de start")
        return self


class RoutineUpdate(_Create):
    """Corpo do PATCH ``/api/v2/routine/{id}/``: só nome e datas, e só o que foi dado."""

    name: str | None = Field(default=None, min_length=1, max_length=ROUTINE_NAME_MAX)
    start: date | None = None
    end: date | None = None

    @model_validator(mode="after")
    def _something_to_change(self) -> Self:
        if self.name is None and self.start is None and self.end is None:
            raise ValueError("nada a atualizar: informe name, start ou end")
        if self.start is not None and self.end is not None and self.end < self.start:
            raise ValueError("end antes de start")
        return self


class Day(_Response):
    """Dia da rotina; descanso é um dia com ``is_rest``."""

    id: int
    routine: int
    order: int
    name: str = ""
    description: str = ""
    is_rest: bool = False
    need_logs_to_advance: bool = False
    type: str = "custom"


class DayCreate(_Create):
    """Corpo do POST ``/api/v2/day/``."""

    routine: int
    order: int = Field(ge=1)
    name: str = ""
    description: str = ""
    is_rest: bool = False
    need_logs_to_advance: bool = False
    type: DayType = "custom"


class Slot(_Response):
    """Slot do dia; duas entradas no mesmo slot formam um superset."""

    id: int
    day: int
    order: int
    comment: str = ""


class SlotCreate(_Create):
    """Corpo do POST ``/api/v2/slot/``."""

    day: int
    order: int = Field(ge=1)
    comment: str = ""


class SlotEntry(_Response):
    """Exercício prescrito num slot."""

    id: int
    slot: int
    exercise: int
    order: int
    type: str = "normal"
    repetition_unit: int | None = None
    weight_unit: int | None = None
    comment: str = ""


class SlotEntryCreate(_Create):
    """Corpo do POST ``/api/v2/slot-entry/``; ``exercise`` é o id local do wger.

    ``repetition_unit``: 1 = repetições, 3 = segundos (isometria).
    """

    slot: int
    exercise: int
    order: int = Field(ge=1)
    type: EntryType = "normal"
    repetition_unit: int = 1
    weight_unit: int = 1
    comment: str = ""


class ConfigKind(StrEnum):
    """Tipos de config por iteração; ``max-`` fecha a faixa (ex.: 8–12 reps)."""

    SETS = "sets"
    MAX_SETS = "max-sets"
    REPETITIONS = "repetitions"
    MAX_REPETITIONS = "max-repetitions"
    RIR = "rir"
    MAX_RIR = "max-rir"
    REST = "rest"
    MAX_REST = "max-rest"
    WEIGHT = "weight"
    MAX_WEIGHT = "max-weight"

    @property
    def path(self) -> str:
        """Rota de criação no wger."""
        return f"/api/v2/{self.value}-config/"


class IterationConfig(_Response):
    """Config de uma entrada a partir de uma iteração (semana do mesociclo)."""

    id: int
    slot_entry: int
    iteration: int
    value: Decimal
    operation: str = "r"
    step: str = "na"
    repeat: bool = False
    requirements: dict[str, Any] | None = None


class IterationConfigCreate(_Create):
    """Corpo do POST nas rotas ``/{tipo}-config/``."""

    slot_entry: int
    iteration: int = Field(ge=1)
    value: Decimal
    operation: Operation = "r"
    step: Step = "na"
    repeat: bool = False
    requirements: dict[str, Any] | None = None


class WorkoutSession(_Response):
    """Sessão de treino como o wger devolve (UUID gerado no celular).

    ``impression`` vem como texto (``"1"`` ruim, ``"2"`` neutra, ``"3"``
    boa); ``notes`` é o feedback que a pessoa escreveu ao fechar a sessão —
    no app, «Feedback para o seu Personal de IA» — e vai para a IA, como
    está escrito, no resumo do progresso (spec › Privacidade).
    """

    id: UUID
    routine: int
    day: int
    datetime_start: datetime
    datetime_end: datetime | None = None
    impression: str = ""
    notes: str = ""


class WorkoutLog(_Response):
    """Série registrada; ``repetitions`` pode ser repetições ou segundos.

    Sem ``routine`` e ``slot_entry`` o log é órfão: some das estatísticas do
    wger e do resumo de progresso, que só conta quantos foram ignorados.
    ``weight_unit``/``repetitions_unit``: 1 = kg/repetições, 3 = segundos.
    ``weight_text`` (RF-20): a carga escrita em texto («elástico verde»,
    «polia no furo 7»), pela opção «texto» do menu de unidades do app;
    nessas séries ``weight`` vem nulo, e servidor sem a coluna devolve a
    resposta sem o campo — que chega aqui como ``None``.
    """

    id: UUID
    date: datetime
    session: UUID
    exercise: int
    routine: int | None = None
    slot_entry: int | None = None
    iteration: int | None = None
    repetitions: Decimal | None = None
    repetitions_unit: int = 1
    weight: Decimal | None = None
    weight_unit: int = 1
    weight_text: str | None = None
    rir: Decimal | None = None
    rest: int | None = None
    next_log: UUID | None = None


class Exercise(_Response):
    """Exercício do catálogo do wger: id local e UUID (igual em toda instância)."""

    id: int
    uuid: str


class MeasurementCategory(_Response):
    """Categoria de medição como o wger devolve; o id é UUID.

    O app cria as quatro categorias do contrato (SPEC-005) com ids
    determinísticos; o Coach acha as categorias pelo nome, nunca pelo id.
    """

    id: UUID
    name: str
    unit: str = ""


class Measurement(_Response):
    """Medição como o wger devolve; ``extra_data`` é JSONB livre.

    O valor vem com casa decimal (``4.0``) e a data com fuso (``-03:00``).
    Se o valor é inteiro e está na faixa da categoria, e o que
    ``extra_data`` carrega, é conferido em :mod:`coach.wellness`: o gateway
    só transporta o que a API devolveu.
    """

    id: UUID
    category: UUID
    date: datetime
    value: Decimal
    notes: str = ""
    source: str | None = None
    external_id: str | None = None
    extra_data: dict[str, Any] | None = None
