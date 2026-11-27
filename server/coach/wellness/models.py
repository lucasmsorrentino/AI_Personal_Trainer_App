"""Modelos do wellness: o check-in e o fechamento como dados puros.

«Não respondido» e «sem dor» são distintos (SPEC-005): a dor respondida
como zero é uma :class:`Pain` com intensidade ``0``; a pergunta pulada não
gera medição nenhuma, e o campo fica ``None`` (ou a tupla vazia).
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from coach.domain.vocab import BodyRegion

_MODEL_CONFIG = ConfigDict(frozen=True)


class Moment(StrEnum):
    """Quando a medição foi feita: antes (``pre``) ou depois (``post``) do treino."""

    PRE = "pre"
    POST = "post"


class Side(StrEnum):
    """Lado da dor, como o app grava em ``extra_data.side``."""

    LEFT = "esquerdo"
    RIGHT = "direito"
    BOTH = "ambos"


class WellnessKind(StrEnum):
    """Os quatro itens do contrato (SPEC-005): sono, energia, dor e esforço."""

    SLEEP = "sleep"
    ENERGY = "energy"
    PAIN = "pain"
    EFFORT = "effort"


class Pain(BaseModel):
    """Uma dor relatada: intensidade, região, lado, nota e momento.

    Intensidade ``0`` sem região é «sem dor»; sem medição não há
    :class:`Pain` — é «não respondido».
    """

    model_config = _MODEL_CONFIG

    intensity: int
    region: BodyRegion | None = None
    side: Side | None = None
    note: str = ""
    moment: Moment


class CheckIn(BaseModel):
    """O check-in pré-treino: sono, energia e dores."""

    model_config = _MODEL_CONFIG

    sleep: int | None = None
    energy: int | None = None
    pains: tuple[Pain, ...] = ()


class Closing(BaseModel):
    """O fechamento da sessão: esforço geral e dores."""

    model_config = _MODEL_CONFIG

    effort: int | None = None
    pains: tuple[Pain, ...] = ()


class WellnessEntry(BaseModel):
    """Uma medição do contrato (SPEC-005), já validada.

    É o que :func:`coach.wellness.read_wellness` produz de cada medição:
    valor inteiro na faixa, momento, e os vínculos que o app gravou em
    ``extra_data``. Fora do formato não vira entrada: é ignorada e contada.
    """

    model_config = _MODEL_CONFIG

    kind: WellnessKind
    moment: Moment
    value: int
    region: BodyRegion | None = None
    side: Side | None = None
    note: str = ""
    routine: int
    day: int
    date: datetime


class SessionWellness(BaseModel):
    """O wellness de uma sessão: o check-in e o fechamento que recebeu.

    Aqui «não respondido» continua distinto: sem nada respondido naquele
    momento, o campo fica ``None`` e o texto não traz linha nenhuma.
    """

    model_config = _MODEL_CONFIG

    check_in: CheckIn | None = None
    closing: Closing | None = None


class WellnessRead(BaseModel):
    """O que :func:`coach.wellness.read_wellness` devolve.

    As entradas válidas e quantas medições foram ignoradas por estarem fora
    do formato (SPEC-005) — dado ruim nunca vira exceção.
    """

    model_config = _MODEL_CONFIG

    entries: tuple[WellnessEntry, ...] = ()
    ignored: int = 0
