"""``describe_text_loads`` (T-106): a história do texto da carga, por exercício.

A carga pode ser um texto curto (RF-20): «elástico verde», «polia no furo 7».
A frase conta o que foi anotado, sessão a sessão, sem tentar medir. Os
esperados são as frases do aceite, escritas à mão.
"""

from __future__ import annotations

import time
from datetime import date, timedelta
from uuid import uuid4

import pytest

from coach.progress.loads import describe_text_loads
from tests.progress.conftest import BENCH_ID, SQUAT_ID, at, log

MONDAY = date(2026, 10, 26)
WEDNESDAY = date(2026, 10, 28)
NEXT_MONDAY = date(2026, 11, 2)
NEXT_WEDNESDAY = date(2026, 11, 4)
FRIDAY = date(2026, 11, 6)


def test_the_same_text_in_every_session_shows_once() -> None:
    """Três sessões, sempre «elástico verde»: a frase diz o texto uma vez só."""
    first, second, third = uuid4(), uuid4(), uuid4()
    logs = [
        log(first, SQUAT_ID, when=at(MONDAY), weight_text="elástico verde"),
        log(second, SQUAT_ID, when=at(WEDNESDAY), weight_text="elástico verde"),
        log(third, SQUAT_ID, when=at(NEXT_MONDAY), weight_text="elástico verde"),
    ]

    assert describe_text_loads(logs) == {SQUAT_ID: "carga em texto: «elástico verde»"}


def test_a_change_of_text_shows_both_in_order() -> None:
    """Mudou o texto: os dois aparecem, na ordem das datas, não da lista."""
    with_green, with_blue = uuid4(), uuid4()
    logs = [
        log(with_blue, SQUAT_ID, when=at(NEXT_MONDAY), weight_text="elástico azul"),
        log(with_green, SQUAT_ID, when=at(MONDAY), weight_text="elástico verde"),
    ]

    assert describe_text_loads(logs) == {
        SQUAT_ID: "carga em texto: «elástico verde» → «elástico azul»"
    }


def test_a_text_that_comes_back_in_a_later_session_counts_again() -> None:
    """Texto que volta depois de outro não é repetição seguida: aparece de novo."""
    with_green, with_blue, back_to_green = uuid4(), uuid4(), uuid4()
    logs = [
        log(with_green, SQUAT_ID, when=at(MONDAY), weight_text="verde"),
        log(with_blue, SQUAT_ID, when=at(WEDNESDAY), weight_text="azul"),
        log(back_to_green, SQUAT_ID, when=at(NEXT_MONDAY), weight_text="verde"),
    ]

    assert describe_text_loads(logs) == {
        SQUAT_ID: "carga em texto: «verde» → «azul» → «verde»"
    }


def test_more_than_three_texts_keep_the_last_three() -> None:
    """Quatro textos na história: ficam os três últimos, com «… → » na frente."""
    yellow, green, blue, blue_with_purple = uuid4(), uuid4(), uuid4(), uuid4()
    logs = [
        log(yellow, SQUAT_ID, when=at(MONDAY), weight_text="amarelo"),
        log(green, SQUAT_ID, when=at(WEDNESDAY), weight_text="verde"),
        log(blue, SQUAT_ID, when=at(NEXT_MONDAY), weight_text="azul"),
        log(blue_with_purple, SQUAT_ID, when=at(NEXT_WEDNESDAY), weight_text="azul com roxo"),
    ]

    assert describe_text_loads(logs) == {
        SQUAT_ID: "carga em texto: … → «verde» → «azul» → «azul com roxo»"
    }


def test_the_session_text_is_the_one_of_its_last_set_with_text() -> None:
    """Vale a última série com texto da sessão; série sem texto não muda nada."""
    workout = uuid4()
    start = at(MONDAY)
    logs = [
        log(workout, SQUAT_ID, when=start, weight_text="elástico verde"),
        log(workout, SQUAT_ID, when=start + timedelta(minutes=3), weight=60),
        log(workout, SQUAT_ID, when=start + timedelta(minutes=6), weight_text="elástico azul"),
    ]

    assert describe_text_loads(logs) == {SQUAT_ID: "carga em texto: «elástico azul»"}


def test_logs_without_text_and_blank_texts_are_left_out() -> None:
    """Série sem texto e texto em branco não entram; a sessão só com eles
    não divide a história nem cria entrada."""
    with_green, blank_only, green_again = uuid4(), uuid4(), uuid4()
    logs = [
        log(with_green, SQUAT_ID, when=at(MONDAY), weight=60),
        log(with_green, SQUAT_ID, when=at(MONDAY), weight_text="elástico verde"),
        log(blank_only, SQUAT_ID, when=at(WEDNESDAY), weight_text=""),
        log(blank_only, SQUAT_ID, when=at(WEDNESDAY), weight_text="   "),
        log(green_again, SQUAT_ID, when=at(FRIDAY), weight_text="elástico verde"),
    ]

    assert describe_text_loads(logs) == {SQUAT_ID: "carga em texto: «elástico verde»"}


def test_the_text_is_normalised_and_cut_at_sixty() -> None:
    """O texto vai numa linha só, como a pessoa escreveu, e corta em 60."""
    squat, bench = uuid4(), uuid4()
    messy = "  elástico\tverde\ncom a   faixa dobrada  "
    long_text = (
        "faixa elástica roxa dobrada, presa na coluna do rack pelo furo sete, "
        "com pegada supinada e aberta"
    )
    assert len(long_text) == 97  # o corte em 60 perde o fim
    logs = [
        log(squat, SQUAT_ID, when=at(MONDAY), weight_text=messy),
        log(bench, BENCH_ID, when=at(MONDAY), weight_text=long_text),
    ]

    described = describe_text_loads(logs)

    assert described[SQUAT_ID] == "carga em texto: «elástico verde com a faixa dobrada»"
    assert described[BENCH_ID] == (
        "carga em texto: «faixa elástica roxa dobrada, presa na coluna do rack pelo fu»"
    )


def test_an_exercise_without_text_is_absent() -> None:
    """Exercício em que toda série tem carga em kg não aparece no resultado."""
    with_text, kg_only = uuid4(), uuid4()
    logs = [
        log(with_text, SQUAT_ID, when=at(MONDAY), weight_text="elástico verde"),
        log(kg_only, BENCH_ID, when=at(MONDAY), weight=60),
        log(kg_only, BENCH_ID, when=at(WEDNESDAY), weight=62.5),
    ]

    assert describe_text_loads(logs) == {SQUAT_ID: "carga em texto: «elástico verde»"}


def test_describe_text_loads_does_not_read_the_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Guarda (nasce verde): função pura — consultar o relógio na chamada é erro."""

    def _forbidden() -> float:
        raise AssertionError("describe_text_loads consultou o relógio (time.time)")

    monkeypatch.setattr(time, "time", _forbidden)
    one_session = uuid4()
    logs = [log(one_session, SQUAT_ID, when=at(MONDAY), weight_text="elástico verde")]

    assert describe_text_loads(logs) == {SQUAT_ID: "carga em texto: «elástico verde»"}
