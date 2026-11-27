"""``read_wellness`` (T-114): as medições do wger viram dados de wellness.

O gateway (:meth:`WgerClient.list_measurements`) lê a medição crua; aqui ela
é conferida contra o contrato com o app (SPEC-005): as quatro categorias são
achadas pelo nome e cada medição é validada — fora do formato é ignorada e
contada, nunca exceção.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from coach.domain.vocab import BodyRegion
from coach.wellness.models import (
    Moment,
    Side,
    WellnessEntry,
    WellnessKind,
    WellnessRead,
)
from coach.wger.models import Measurement, MeasurementCategory

#: O contrato (SPEC-005): item → (nome da categoria, mínimo, máximo).
_CONTRACT: tuple[tuple[WellnessKind, str, int, int], ...] = (
    (WellnessKind.SLEEP, "Check-in: sono", 1, 5),
    (WellnessKind.ENERGY, "Check-in: energia", 1, 5),
    (WellnessKind.PAIN, "Dor", 0, 10),
    (WellnessKind.EFFORT, "Esforço da sessão", 0, 10),
)


class MeasurementReader(Protocol):
    """O que a leitura usa do wger: as duas leituras de medição do ``WgerClient``."""

    def list_measurement_categories(self) -> list[MeasurementCategory]: ...

    def list_measurements(self, category_id: UUID) -> list[Measurement]: ...


def read_wellness(client: MeasurementReader) -> WellnessRead:
    """Lê as medições do check-in e do fechamento (RF-07/RF-08, SPEC-005).

    Acha as quatro categorias pelo nome — categoria que não existe deixa o
    item sem dado, sem erro. O wger aceita duas categorias livres com o
    mesmo nome: com mais de uma, todas são lidas e a chave ``personal``
    separa o que o app gravou. Cada medição fora do formato é ignorada e
    contada em ``ignored``.
    """
    ids_by_name: dict[str, list[UUID]] = {}
    for category in client.list_measurement_categories():
        ids_by_name.setdefault(category.name, []).append(category.id)
    entries: list[WellnessEntry] = []
    ignored = 0
    for kind, name, minimum, maximum in _CONTRACT:
        for category_id in ids_by_name.get(name, []):
            for measurement in client.list_measurements(category_id):
                entry = _entry_or_none(kind, minimum, maximum, measurement)
                if entry is None:
                    ignored += 1
                else:
                    entries.append(entry)
    return WellnessRead(entries=tuple(entries), ignored=ignored)


def _entry_or_none(
    kind: WellnessKind, minimum: int, maximum: int, measurement: Measurement
) -> WellnessEntry | None:
    """A medição no formato do contrato, ou ``None`` se estiver fora dele."""
    extra = measurement.extra_data if isinstance(measurement.extra_data, dict) else None
    if extra is None or extra.get("personal") != 1:
        return None
    routine, day = _as_id(extra.get("routine")), _as_id(extra.get("day"))
    if routine is None or day is None:
        return None
    region_raw, side_raw = extra.get("region"), extra.get("side")
    try:
        moment = Moment(extra["moment"])
        region = BodyRegion(region_raw) if region_raw is not None else None
        side = Side(side_raw) if side_raw is not None else None
    except (KeyError, TypeError, ValueError):
        return None
    value = measurement.value
    if value != value.to_integral_value() or not minimum <= int(value) <= maximum:
        return None
    return WellnessEntry(
        kind=kind,
        moment=moment,
        value=int(value),
        region=region,
        side=side,
        note=measurement.notes,
        routine=routine,
        day=day,
        date=measurement.date,
    )


def _as_id(raw: object) -> int | None:
    """Id de rotina ou dia no ``extra_data``: inteiro, nunca bool."""
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    return None
