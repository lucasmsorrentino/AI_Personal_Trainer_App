"""Leituras de medição (T-114): só GET, paginadas, com o filtro por categoria.

O respx finge a rede a partir das respostas reais que o spike das medições
(T-102) guardou em ``spikes/medicoes_canal/``. A sonda usava outras chaves em
``extra_data`` e outros nomes de categoria — o contrato com o app é outro
(SPEC-005) —, mas o shape da resposta é o que o gateway precisa ler; o que as
medições carregam é conferido em ``tests/wellness/``.
"""

from collections.abc import Callable
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx
import respx

from coach.wger import WgerClient
from coach.wger.models import Measurement, MeasurementCategory

CATEGORIES = "/api/v2/measurement-category/"
MEASUREMENTS = "/api/v2/measurement/"


def _page(results: list[dict[str, Any]], count: int) -> dict[str, Any]:
    return {"count": count, "next": None, "previous": None, "results": results}


def test_list_measurement_categories_follows_the_pages(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    saved = fixture("measurement-category.json")
    first, rest = saved["results"][:3], saved["results"][3:]
    route = wger.get(CATEGORIES).mock(
        side_effect=[
            httpx.Response(200, json=_page(first, count=saved["count"])),
            httpx.Response(200, json=_page(rest, count=saved["count"])),
        ]
    )

    categories = client.list_measurement_categories()

    assert [category.name for category in categories] == [
        "Body weight",
        "Check-in · dor",
        "Check-in · energia",
        "Check-in · sono",
        "Fechamento · esforço geral",
    ]
    assert [call.request.url.params.get("offset") for call in route.calls] == ["0", "3"]


def test_list_measurements_filters_by_category(
    client: WgerClient, wger: respx.MockRouter, fixture: Callable[[str], Any]
) -> None:
    saved = fixture("measurement.json")
    dor = "ae0791b3-d842-5786-a84d-1f57c0ff2a9e"
    of_pain = [item for item in saved["results"] if item["category"] == dor]
    route = wger.get(MEASUREMENTS).mock(
        return_value=httpx.Response(200, json=_page(of_pain, count=len(of_pain)))
    )

    measurements = client.list_measurements(UUID(dor))

    assert [measurement.id for measurement in measurements] == [
        UUID(item["id"]) for item in of_pain
    ]
    params = route.calls.last.request.url.params
    assert params["category"] == dor
    assert params["ordering"] == "date"


def test_measurement_models_accept_the_recorded_responses(
    fixture: Callable[[str], Any],
) -> None:
    categories = [
        MeasurementCategory.model_validate(item)
        for item in fixture("measurement-category.json")["results"]
    ]
    measurements = [
        Measurement.model_validate(item) for item in fixture("measurement.json")["results"]
    ]

    assert len(categories) == 5
    assert len(measurements) == 8
    assert categories[1].id == UUID("ae0791b3-d842-5786-a84d-1f57c0ff2a9e")
    assert measurements[0].value == Decimal("9.0")
    assert measurements[0].extra_data == {"sessao": "B", "momento": "pos"}
    assert measurements[4].notes == "ombro direito"
