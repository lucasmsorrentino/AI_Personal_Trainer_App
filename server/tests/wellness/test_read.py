"""``read_wellness``: as quatro categorias pelo nome e o fora do formato contado.

Costura: ``WgerClient`` com o transporte dublado (respx), como os testes de
leitura do gateway. As respostas são escritas à mão no contrato do app
(SPEC-005): sem ``personal`` a medição não é do app e fica fora.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import httpx
import respx

from coach.domain.vocab import BodyRegion
from coach.wellness import Side, WellnessKind, read_wellness
from coach.wger import WgerClient

CATEGORIES = "/api/v2/measurement-category/"
MEASUREMENTS = "/api/v2/measurement/"

SONO = "11111111-1111-4111-8111-111111111111"
ENERGIA = "22222222-2222-4222-8222-222222222222"
DOR = "33333333-3333-4333-8333-333333333333"
ESFORCO = "44444444-4444-4444-8444-444444444444"

_SP = timezone(timedelta(hours=-3))


def _page(results: list[dict[str, Any]]) -> dict[str, Any]:
    return {"count": len(results), "next": None, "previous": None, "results": results}


def _category(id_: str, name: str) -> dict[str, Any]:
    return {"id": id_, "name": name, "unit": "0-10"}


def _measurement(
    category: str,
    date: str,
    value: float,
    extra: dict[str, Any] | None,
    notes: str = "",
) -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "category": category,
        "date": date,
        "value": value,
        "notes": notes,
        "source": "user",
        "external_id": None,
        "extra_data": extra,
    }


def _app_extra(
    moment: str, routine: int = 7, day: int = 21, **extra: Any
) -> dict[str, Any]:
    return {"personal": 1, "moment": moment, "routine": routine, "day": day, **extra}


FOUR_CATEGORIES = [
    _category(SONO, "Check-in: sono"),
    _category(ENERGIA, "Check-in: energia"),
    _category(DOR, "Dor"),
    _category(ESFORCO, "Esforço da sessão"),
]


def _mock(
    wger: respx.MockRouter,
    categories: list[dict[str, Any]],
    by_category: dict[str, list[dict[str, Any]]],
) -> None:
    """Rede falsa: categorias no contrato (e mais alguma) e medição filtrada
    por ``category`` como o wger filtra."""
    wger.get(CATEGORIES).mock(
        return_value=httpx.Response(200, json=_page(categories))
    )

    def handle(request: httpx.Request) -> httpx.Response:
        wanted = request.url.params.get("category")
        results = by_category.get(wanted, [])
        return httpx.Response(200, json=_page(results))

    wger.get(MEASUREMENTS).mock(side_effect=handle)


def test_reads_the_four_categories_by_name(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    _mock(
        wger,
        [*FOUR_CATEGORIES, _category(str(uuid4()), "Peso corporal")],
        {
            SONO: [
                _measurement(SONO, "2026-11-16T06:50:00-03:00", 4.0, _app_extra("pre"))
            ],
            ENERGIA: [
                _measurement(
                    ENERGIA, "2026-11-16T06:50:00-03:00", 3.0, _app_extra("pre")
                )
            ],
            DOR: [
                _measurement(
                    DOR,
                    "2026-11-16T06:50:00-03:00",
                    2.0,
                    _app_extra("pre", region="ombro", side="direito"),
                )
            ],
            ESFORCO: [
                _measurement(
                    ESFORCO, "2026-11-16T08:05:00-03:00", 7.0, _app_extra("post")
                )
            ],
        },
    )

    result = read_wellness(client)

    assert [(entry.kind, entry.value) for entry in result.entries] == [
        (WellnessKind.SLEEP, 4),
        (WellnessKind.ENERGY, 3),
        (WellnessKind.PAIN, 2),
        (WellnessKind.EFFORT, 7),
    ]
    assert result.ignored == 0
    read_categories = {
        call.request.url.params.get("category")
        for call in wger.calls
        if call.request.url.path == MEASUREMENTS
    }
    assert read_categories == {SONO, ENERGIA, DOR, ESFORCO}


def test_a_missing_category_just_has_no_data(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    """Sem a categoria «Dor» não há erro: o item fica sem dado."""
    _mock(
        wger,
        [FOUR_CATEGORIES[0], FOUR_CATEGORIES[3]],
        {SONO: [_measurement(SONO, "2026-11-16T06:50:00-03:00", 4.0, _app_extra("pre"))]},
    )

    result = read_wellness(client)

    assert [entry.kind for entry in result.entries] == [WellnessKind.SLEEP]
    assert result.ignored == 0
    read_categories = [
        call.request.url.params.get("category")
        for call in wger.calls
        if call.request.url.path == MEASUREMENTS
    ]
    assert set(read_categories) == {SONO, ESFORCO}


def test_a_full_check_in_becomes_sleep_energy_and_pains(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    _mock(
        wger,
        FOUR_CATEGORIES,
        {
            SONO: [_measurement(SONO, "2026-11-16T06:50:00-03:00", 4.0, _app_extra("pre"))],
            DOR: [
                _measurement(
                    DOR,
                    "2026-11-16T06:50:00-03:00",
                    2.0,
                    _app_extra("pre", region="ombro", side="direito"),
                    notes="pontada ao levantar o braço",
                )
            ],
        },
    )

    result = read_wellness(client)

    pain = next(entry for entry in result.entries if entry.kind is WellnessKind.PAIN)
    assert pain.value == 2
    assert pain.region is BodyRegion.SHOULDER
    assert pain.side is Side.RIGHT
    assert pain.note == "pontada ao levantar o braço"
    assert pain.routine == 7
    assert pain.day == 21
    assert pain.date == datetime(2026, 11, 16, 6, 50, tzinfo=_SP)


def test_a_zero_pain_measurement_is_kept_as_no_pain(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    """«Sem dor» é uma medição da categoria Dor com valor 0 (SPEC-005): entra
    como dor de intensidade 0, sem região, e nada é contado como ignorado."""
    _mock(
        wger,
        FOUR_CATEGORIES,
        {
            DOR: [
                _measurement(DOR, "2026-11-16T06:50:00-03:00", 0.0, _app_extra("pre"))
            ]
        },
    )

    result = read_wellness(client)

    assert [(entry.kind, entry.value, entry.region) for entry in result.entries] == [
        (WellnessKind.PAIN, 0, None)
    ]
    assert result.ignored == 0


def test_entries_outside_the_format_are_ignored_and_counted(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    """Um caso por motivo do aceite: sem ``personal``, valor fora da faixa,
    valor que não é inteiro e região desconhecida — nada vira exceção."""
    _mock(
        wger,
        FOUR_CATEGORIES,
        {
            SONO: [
                # boa: fica
                _measurement(SONO, "2026-11-16T06:50:00-03:00", 4.0, _app_extra("pre")),
                # valor fora da faixa, pelo teto: sono 9 numa escala de 1 a 5
                _measurement(SONO, "2026-11-16T06:51:00-03:00", 9.0, _app_extra("pre")),
                # valor fora da faixa, pelo piso: sono 0 numa escala de 1 a 5
                _measurement(SONO, "2026-11-16T06:54:00-03:00", 0.0, _app_extra("pre")),
            ],
            DOR: [
                # sem extra_data.personal: não é do app
                _measurement(
                    DOR,
                    "2026-11-16T06:50:00-03:00",
                    2.0,
                    {"moment": "pre", "routine": 7, "day": 21},
                ),
                # valor que não é inteiro
                _measurement(
                    DOR, "2026-11-16T06:52:00-03:00", 4.5, _app_extra("pre")
                ),
                # região desconhecida
                _measurement(
                    DOR,
                    "2026-11-16T06:53:00-03:00",
                    3.0,
                    _app_extra("pre", region="palma"),
                ),
            ],
        },
    )

    result = read_wellness(client)

    assert [entry.kind for entry in result.entries] == [WellnessKind.SLEEP]
    assert result.entries[0].value == 4
    assert result.ignored == 5


def test_pain_and_effort_above_10_are_ignored_and_zero_effort_is_kept(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    """Dor e esforço são 0–10 (SPEC-005): 11 é fora do formato, ignorado e
    contado. Esforço 0 («nenhum esforço») é resposta válida e fica."""
    _mock(
        wger,
        FOUR_CATEGORIES,
        {
            DOR: [
                _measurement(DOR, "2026-11-16T06:50:00-03:00", 11.0, _app_extra("pre"))
            ],
            ESFORCO: [
                _measurement(
                    ESFORCO, "2026-11-16T08:05:00-03:00", 11.0, _app_extra("post")
                ),
                _measurement(
                    ESFORCO, "2026-11-16T08:06:00-03:00", 0.0, _app_extra("post")
                ),
            ],
        },
    )

    result = read_wellness(client)

    assert [(entry.kind, entry.value) for entry in result.entries] == [
        (WellnessKind.EFFORT, 0)
    ]
    assert result.ignored == 2


def test_two_categories_with_the_same_name_are_both_read(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    """O wger aceita duas categorias livres com o mesmo nome (SPEC-005): as
    medições das duas vêm, e a chave ``personal`` separa as do app."""
    outra_dor = "55555555-5555-4555-8555-555555555555"
    _mock(
        wger,
        [FOUR_CATEGORIES[2], _category(outra_dor, "Dor")],
        {
            DOR: [
                _measurement(
                    DOR,
                    "2026-11-16T06:50:00-03:00",
                    2.0,
                    _app_extra("pre", region="ombro", side="direito"),
                )
            ],
            outra_dor: [
                _measurement(
                    outra_dor,
                    "2026-11-16T18:55:00-03:00",
                    4.0,
                    _app_extra("pre", region="joelho", side="esquerdo"),
                )
            ],
        },
    )

    result = read_wellness(client)

    assert sorted(entry.value for entry in result.entries) == [2, 4]
    assert all(entry.kind is WellnessKind.PAIN for entry in result.entries)
    assert result.ignored == 0


def test_energy_outside_1_to_5_is_ignored_and_counted(
    client: WgerClient, wger: respx.MockRouter
) -> None:
    """Energia é 1–5 (SPEC-005), como o sono: 0 e 6 são fora do formato,
    ignorados e contados; 1 e 5 ficam."""
    _mock(
        wger,
        FOUR_CATEGORIES,
        {
            ENERGIA: [
                _measurement(ENERGIA, "2026-11-16T06:50:00-03:00", 0.0, _app_extra("pre")),
                _measurement(ENERGIA, "2026-11-16T06:51:00-03:00", 1.0, _app_extra("pre")),
                _measurement(ENERGIA, "2026-11-16T06:52:00-03:00", 5.0, _app_extra("pre")),
                _measurement(ENERGIA, "2026-11-16T06:53:00-03:00", 6.0, _app_extra("pre")),
            ],
        },
    )

    result = read_wellness(client)

    assert [(entry.kind, entry.value) for entry in result.entries] == [
        (WellnessKind.ENERGY, 1),
        (WellnessKind.ENERGY, 5),
    ]
    assert result.ignored == 2
