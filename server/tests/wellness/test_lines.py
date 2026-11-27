"""``wellness_lines``: o texto do check-in e do fechamento de cada treino.

Costura: a função pública, com o wellness construído à mão. Os literais são
contrato (SPEC-005): escritos à mão aqui, vêm do aceite do T-114.
"""

from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from coach.domain.vocab import BodyRegion
from coach.wellness import (
    CheckIn,
    Closing,
    Moment,
    Pain,
    SessionWellness,
    Side,
    WellnessEntry,
    WellnessKind,
    wellness_by_session,
    wellness_lines,
)
from coach.wger.models import WorkoutSession


def _pain(
    intensity: int,
    region: BodyRegion | None = None,
    side: Side | None = None,
    note: str = "",
    moment: Moment = Moment.PRE,
) -> Pain:
    return Pain(intensity=intensity, region=region, side=side, note=note, moment=moment)


def test_full_check_in_line() -> None:
    wellness = {
        uuid4(): SessionWellness(
            check_in=CheckIn(
                sleep=4,
                energy=3,
                pains=(_pain(2, BodyRegion.SHOULDER, Side.RIGHT),),
            )
        )
    }

    assert wellness_lines(wellness) == [
        "Check-in: sono 4/5, energia 3/5, dor 2/10 (ombro, direito)"
    ]


def test_check_in_line_with_note() -> None:
    wellness = {
        uuid4(): SessionWellness(
            check_in=CheckIn(
                sleep=4,
                energy=3,
                pains=(_pain(2, BodyRegion.SHOULDER, Side.RIGHT, "pontada ao levantar o braço"),),
            )
        )
    }

    assert wellness_lines(wellness) == [
        "Check-in: sono 4/5, energia 3/5, dor 2/10 "
        "(ombro, direito: «pontada ao levantar o braço»)"
    ]


def test_check_in_line_without_pain() -> None:
    wellness = {
        uuid4(): SessionWellness(
            check_in=CheckIn(sleep=4, energy=3, pains=(_pain(0),))
        )
    }

    assert wellness_lines(wellness) == ["Check-in: sono 4/5, energia 3/5, sem dor"]


def test_check_in_line_with_a_single_item() -> None:
    wellness = {uuid4(): SessionWellness(check_in=CheckIn(sleep=4))}

    assert wellness_lines(wellness) == ["Check-in: sono 4/5"]


def test_check_in_line_with_two_pains() -> None:
    wellness = {
        uuid4(): SessionWellness(
            check_in=CheckIn(
                sleep=4,
                energy=3,
                pains=(
                    _pain(2, BodyRegion.SHOULDER, Side.RIGHT),
                    _pain(4, BodyRegion.LOWER_BACK),
                ),
            )
        )
    }

    assert wellness_lines(wellness) == [
        "Check-in: sono 4/5, energia 3/5, dor 2/10 (ombro, direito), "
        "dor 4/10 (coluna lombar)"
    ]


def test_closing_line_with_pain() -> None:
    knee = _pain(3, BodyRegion.KNEE, Side.LEFT, moment=Moment.POST)
    wellness = {uuid4(): SessionWellness(closing=Closing(effort=7, pains=(knee,)))}

    assert wellness_lines(wellness) == ["Fechamento: esforço 7/10, dor 3/10 (joelho, esquerdo)"]


def test_closing_line_without_pain() -> None:
    wellness = {
        uuid4(): SessionWellness(
            closing=Closing(effort=7, pains=(_pain(0, moment=Moment.POST),))
        )
    }

    assert wellness_lines(wellness) == ["Fechamento: esforço 7/10, sem dor"]


def test_nothing_answered_gives_no_line() -> None:
    wellness = {uuid4(): SessionWellness(check_in=CheckIn(), closing=Closing())}

    assert wellness_lines(wellness) == []


def test_both_sides_pain_names_the_region_once() -> None:
    wellness = {
        uuid4(): SessionWellness(
            check_in=CheckIn(pains=(_pain(5, BodyRegion.HIP, Side.BOTH),))
        )
    }

    assert wellness_lines(wellness) == ["Check-in: dor 5/10 (quadril, os dois lados)"]


def test_the_note_is_cut_at_100_characters() -> None:
    note = "a" * 120
    wellness = {
        uuid4(): SessionWellness(
            check_in=CheckIn(pains=(_pain(2, BodyRegion.KNEE, Side.LEFT, note),))
        )
    }

    cut = "a" * 100
    assert wellness_lines(wellness) == [f"Check-in: dor 2/10 (joelho, esquerdo: «{cut}»)"]


def test_midline_regions_come_without_a_side() -> None:
    wellness = {
        uuid4(): SessionWellness(
            check_in=CheckIn(pains=(_pain(3, BodyRegion.NECK, Side.BOTH),))
        )
    }

    assert wellness_lines(wellness) == ["Check-in: dor 3/10 (pescoço)"]


@pytest.mark.parametrize(
    ("region", "expected_line"),
    [
        (BodyRegion.NECK, "Check-in: dor 2/10 (pescoço)"),
        (BodyRegion.SHOULDER, "Check-in: dor 2/10 (ombro, direito)"),
        (BodyRegion.ELBOW, "Check-in: dor 2/10 (cotovelo, direito)"),
        (BodyRegion.WRIST_HAND, "Check-in: dor 2/10 (punho ou mão, direito)"),
        (BodyRegion.THORACIC_SPINE, "Check-in: dor 2/10 (coluna torácica)"),
        (BodyRegion.LOWER_BACK, "Check-in: dor 2/10 (coluna lombar)"),
        (BodyRegion.HIP, "Check-in: dor 2/10 (quadril, direito)"),
        (BodyRegion.KNEE, "Check-in: dor 2/10 (joelho, direito)"),
        (BodyRegion.ANKLE_FOOT, "Check-in: dor 2/10 (tornozelo ou pé, direito)"),
    ],
)
def test_region_names_and_sides_follow_the_contract(
    region: BodyRegion, expected_line: str
) -> None:
    """As nove regiões do RF-07 com o nome do contrato; as que têm lado o
    trazem, e pescoço e as duas colunas saem sem."""
    wellness = {
        uuid4(): SessionWellness(
            check_in=CheckIn(pains=(_pain(2, region, Side.RIGHT),))
        )
    }

    assert wellness_lines(wellness) == [expected_line]


def test_the_lines_carry_no_ids() -> None:
    """Nem id de sessão (UUID), nem rotina, nem dia: o texto é para a IA ler."""
    tz = ZoneInfo("America/Sao_Paulo")
    session = WorkoutSession(
        id=uuid4(),
        routine=77,
        day=2121,
        datetime_start=datetime(2026, 11, 18, 19, 0, tzinfo=tz),
        datetime_end=datetime(2026, 11, 18, 19, 50, tzinfo=tz),
        impression="3",
        notes="",
    )
    entries = [
        WellnessEntry(
            kind=WellnessKind.SLEEP,
            moment=Moment.PRE,
            value=4,
            routine=77,
            day=2121,
            date=datetime(2026, 11, 18, 18, 55, tzinfo=tz),
        ),
        WellnessEntry(
            kind=WellnessKind.PAIN,
            moment=Moment.POST,
            value=2,
            region=BodyRegion.KNEE,
            side=Side.LEFT,
            routine=77,
            day=2121,
            date=datetime(2026, 11, 18, 19, 55, tzinfo=tz),
        ),
    ]

    lines = wellness_lines(wellness_by_session([session], entries, tz))

    assert lines == ["Check-in: sono 4/5", "Fechamento: dor 2/10 (joelho, esquerdo)"]
    text = " ".join(lines)
    assert str(session.id) not in text
    assert "77" not in text
    assert "2121" not in text
