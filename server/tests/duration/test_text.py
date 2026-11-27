"""O texto da medida (T-172): PT-BR, tempos e contagens, sem nada que identifique.

O oráculo do cenário completo é o mesmo do teste de blocos: 75 min reais
contra 28,6 estimados; medianas de 600 s · 198 s (5 medidas) e 420 s ·
168 s (3 medidas).
"""

from __future__ import annotations

from datetime import date

from coach.catalog import Catalog
from coach.domain.vocab import Block, Weekday
from coach.duration import build_duration_report, duration_text
from tests.duration.conftest import (
    BULGARIAN,
    BULGARIAN_ID,
    DAY_QUARTA,
    DAY_SEGUNDA,
    MOBILITY,
    MOBILITY_ID,
    PLANK,
    PLANK_ID,
    SQUAT,
    SQUAT_ID,
    WGER_IDS,
    at,
    check,
    day,
    prescription,
    workout,
)

D1 = date(2026, 11, 21)  # sábado
D2 = date(2026, 11, 24)  # terça


def _full_report(catalog: Catalog):
    """O cenário de quatro blocos com horas à mão (75 min de sessão)."""
    dia = day(
        Weekday.MONDAY,
        prescription(
            catalog, MOBILITY, block=Block.PREP, sets=2, range_min=10, range_max=12,
            rest_seconds=30,
        ),
        prescription(catalog, SQUAT),
        prescription(
            catalog,
            BULGARIAN,
            block=Block.UNILATERAL_STABILITY,
            sets=2,
            range_min=6,
            range_max=10,
            rest_seconds=60,
        ),
        prescription(
            catalog,
            PLANK,
            block=Block.PREVENTION,
            sets=2,
            range_min=30,
            range_max=40,
            rest_seconds=30,
        ),
    )
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 20, 15))
    checks = [
        check(treino, MOBILITY_ID, at(D1, 19, 2)),
        check(treino, MOBILITY_ID, at(D1, 19, 6)),
        check(treino, SQUAT_ID, at(D1, 19, 10)),
        check(treino, SQUAT_ID, at(D1, 19, 20)),
        check(treino, SQUAT_ID, at(D1, 19, 35)),
        check(treino, BULGARIAN_ID, at(D1, 19, 45)),
        check(treino, BULGARIAN_ID, at(D1, 19, 58)),
        check(treino, PLANK_ID, at(D1, 20, 5)),
        check(treino, PLANK_ID, at(D1, 20, 11)),
    ]
    return treino, build_duration_report(
        [treino], checks, day_plans={DAY_SEGUNDA: dia}, wger_exercise_ids=WGER_IDS
    )


def test_the_text_carries_times_and_counts_only(catalog: Catalog) -> None:
    """Tempos com vírgula e contagens; nada de id de sessão, de rotina ou de
    exercício do wger, nem e-mail — só tempos, contagens e blocos."""
    treino, report = _full_report(catalog)

    text = duration_text(report)

    assert text.splitlines()[0] == "Duração real dos treinos da rotina atual"
    assert "Treino 21/11 (sabado) · versão completa" in text
    assert "  treino: 75,0 min reais · 28,6 min estimados" in text
    assert "  preparo: 8,0 min reais · 4,7 min estimados" in text
    assert "  força: 35,0 min reais · 10,9 min estimados" in text
    assert "  unilateral e estabilidade: 20,0 min reais · 7,7 min estimados" in text
    assert "  prevenção: 10,0 min reais · 5,4 min estimados" in text
    assert "entre séries do mesmo exercício: 600 s reais · 198 s previstos · 5 medidas" in text
    assert "entre um exercício e o seguinte: 420 s reais · 168 s previstos · 3 medidas" in text
    assert "Fora das medianas" not in text
    # privacidade: nenhum identificador atravessa para o texto
    assert str(treino.id) not in text
    assert "@" not in text
    for wger_id in WGER_IDS:
        assert str(wger_id) not in text


def test_the_text_counts_the_sessions_left_out(catalog: Catalog) -> None:
    """«1 sessão sem fim · 1 sessão sem exercício do plano com duas séries»."""
    dia = day(
        Weekday.MONDAY,
        prescription(catalog, SQUAT),
        prescription(catalog, PLANK, block=Block.PREVENTION),
    )
    aberta = workout(DAY_SEGUNDA, at(D1), None)
    unica = workout(DAY_SEGUNDA, at(D2), at(D2, 19, 30))
    checks = [
        check(aberta, SQUAT_ID, at(D1, 19, 0)),
        check(aberta, SQUAT_ID, at(D1, 19, 4)),
        check(unica, SQUAT_ID, at(D2, 19, 0)),
        check(unica, PLANK_ID, at(D2, 19, 5)),
    ]
    report = build_duration_report(
        [aberta, unica], checks, day_plans={DAY_SEGUNDA: dia}, wger_exercise_ids=WGER_IDS
    )

    text = duration_text(report)

    assert (
        "Fora das medianas: 1 sessão sem fim · "
        "1 sessão sem exercício do plano com duas séries" in text
    )


def test_the_text_without_workouts_or_samples_says_so() -> None:
    """Sem sessão medível e sem amostras, o texto diz em vez de somir linha."""
    report = build_duration_report([], [], day_plans={}, wger_exercise_ids={})

    text = duration_text(report)

    assert "Nenhum treino com início e fim para medir." in text
    assert "entre séries do mesmo exercício: sem medidas" in text
    assert "entre um exercício e o seguinte: sem medidas" in text


def test_the_text_counts_only_the_reason_that_happened(catalog: Catalog) -> None:
    """«Fora das medianas» com só a razão que aconteceu — aqui, «sem exercício com duas
    séries», sem a de sessão sem fim (carona de 23/11/2026): sessão fechada com uma série
    por exercício."""
    dia = day(
        Weekday.MONDAY,
        prescription(catalog, SQUAT, sets=1),
        prescription(catalog, PLANK, block=Block.PREVENTION, sets=1),
    )
    treino = workout(DAY_SEGUNDA, at(D1), at(D1, 19, 30))
    checks = [
        check(treino, SQUAT_ID, at(D1, 19, 5)),
        check(treino, PLANK_ID, at(D1, 19, 10)),
    ]
    report = build_duration_report(
        [treino], checks, day_plans={DAY_SEGUNDA: dia}, wger_exercise_ids=WGER_IDS
    )

    text = duration_text(report)

    assert "Fora das medianas: 1 sessão sem exercício do plano com duas séries" in text
    assert "sem fim" not in text


def test_a_session_whose_day_is_not_in_the_plan_is_counted_in_the_output(catalog: Catalog) -> None:
    """A sessão de um dia sem DayPlan entra na saída com a linha dela: real, versão não dada
    pelos checks, sem estimativa (carona de 23/11/2026)."""
    dia = day(Weekday.MONDAY, prescription(catalog, SQUAT))
    fora_do_plano = workout(DAY_QUARTA, at(D2), at(D2, 20))
    checks = [
        check(fora_do_plano, SQUAT_ID, at(D2, 19, 0)),
        check(fora_do_plano, SQUAT_ID, at(D2, 19, 4)),
    ]
    report = build_duration_report(
        [fora_do_plano], checks, day_plans={DAY_SEGUNDA: dia}, wger_exercise_ids=WGER_IDS
    )

    text = duration_text(report)

    assert "Treino 24/11 (terca) · versão não dada pelos checks" in text
    assert "  treino: 60,0 min reais" in text
    assert "min estimados" not in text
