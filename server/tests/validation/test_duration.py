"""Duração estimada da sessão (SPEC-002 § Duração; spec P-10): casos dourados.

Leitura: preparo de 280 s por exercício de preparo da versão (medida de 24/11/2026, T-173:
23,25 min ÷ 5 exercícios), no lugar das séries dos exercícios do preparo; fora do preparo, por
série, repetições × 4 s (ou o tempo da isometria), vezes 2 se unilateral, mais o descanso e
mais 60 s de série (medida de 24/11/2026: arrumar a carga, marcar a série, descanso que
passa); 60 s de transição por exercício. As repetições são o teto da faixa. Em superset, os
dois exercícios da rodada somam o trabalho e a rodada tem um descanso só, o do segundo
(spec, revisão 45).
"""

from typing import Any
from uuid import UUID

import pytest

from coach.domain.plan import DayPlan, example_plan
from coach.domain.rules import PlanLimits
from coach.domain.vocab import Block, WorkoutVersion
from coach.validation import duration

try:
    from coach.validation.duration import format_minutes_up
except ImportError:  # a função chega no commit feat: vermelho por asserção (molde do T-082)
    format_minutes_up = None  # type: ignore[assignment]

EXERCISE_ID = UUID("ba481fe3-f2f7-4165-979f-c7d6bddd3c61")


def _exercise(**fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "exercise_id": str(EXERCISE_ID),
        "block": "forca",
        "pattern": "dominante_de_joelho",
        "laterality": "bilateral",
        "starting_side": "ambos",
        "method": "carga_por_esforco",
        "unit": "repeticoes",
        "sets": 4,
        "range_min": 4,
        "range_max": 6,
        "target_rir": 2,
        "rest_seconds": 120,
        "superset_group": "",
        "notes": "",
    }
    base.update(fields)
    return base


def _unilateral(**fields: Any) -> dict[str, Any]:
    unilateral: dict[str, Any] = {
        "block": "unilateral_estabilidade",
        "laterality": "unilateral",
        "starting_side": "esquerdo",
        "method": "dupla_progressao",
    }
    return _exercise(**(unilateral | fields))


def _day(*exercises: dict[str, Any]) -> DayPlan:
    return DayPlan.model_validate({"position": 1, "exercises": list(exercises)})


def _minutes(seconds: int, prep_exercises: int = 0) -> float:
    return prep_exercises * 280 / 60 + seconds / 60


def _prep(**fields: Any) -> dict[str, Any]:
    return _exercise(
        block="preparo",
        pattern="mobilidade",
        method="por_amplitude",
        starting_side="esquerdo",
        laterality="unilateral",
        **fields,
    )


def test_prep_costs_two_hundred_eighty_seconds_per_exercise() -> None:
    # medida do arquiteto em 24/11/2026 (T-173): 23,25 min em 5 exercícios de preparo —
    # 4,65 min ≈ 280 s por exercício, o que quer que o exercício peça de séries e descanso
    prep = _exercise(block="preparo", pattern="mobilidade", sets=6, rest_seconds=300)
    assert duration.estimate(_day(prep, prep)) == pytest.approx(2 * 280 / 60)  # 9,3 min
    assert duration.estimate(_day(prep, prep, prep)) == pytest.approx(14.0)


def test_prep_of_the_day_counts_exercises_of_the_version_only() -> None:
    # um preparo só na curta (o segundo entra na média): a curta paga 280 s, a média 560 s
    warmup = _prep(version="curta")
    activation = _prep(version="media")
    day = _day(warmup, activation)
    assert duration.estimate(day, version=WorkoutVersion.SHORT) == pytest.approx(280 / 60)
    assert duration.estimate(day, version=WorkoutVersion.MEDIUM) == pytest.approx(2 * 280 / 60)


def test_bilateral_reps_count_the_range_top_plus_rest_and_overhead() -> None:
    # 4 × (6 × 4 s + 120 s + 60 s) + 60 s = 876 s
    assert duration.estimate(_day(_exercise())) == pytest.approx(_minutes(876))


def test_the_estimate_uses_the_measured_constants() -> None:
    # as constantes medidas em 24/11/2026 (T-173): 280 s por exercício de preparo e, por série
    # fora do preparo, 60 s além do trabalho e do descanso — arrumar a carga, marcar a série,
    # descanso que passa do previsto. Dois preparos (560 s) + o básico de 4 séries (876 s) =
    # 1436 s, 23,9 min
    assert duration.estimate(_day(_prep(), _prep(), _exercise())) == pytest.approx(1436 / 60)
    # sem o termo por série e sem o preparo, a leitura volta à da época do T-084 (636 s)
    old = PlanLimits().overridden({"prep_seconds_per_exercise": 0, "set_overhead_seconds": 0})
    assert duration.estimate(_day(_exercise()), old) == pytest.approx(636 / 60)


def test_unilateral_reps_count_both_sides() -> None:
    # 3 × (10 × 4 s × 2 lados + 60 s + 60 s) + 60 s = 660 s
    day = _day(_unilateral(sets=3, range_min=8, range_max=10, rest_seconds=60))
    assert duration.estimate(day) == pytest.approx(_minutes(660))


def test_unilateral_isometry_counts_its_time_per_side() -> None:
    # carregamento unilateral 30–40 s: 3 × (40 s × 2 lados + 45 s + 60 s) + 60 s = 615 s
    carry = _unilateral(
        pattern="carregar",
        method="por_tempo",
        unit="segundos",
        sets=3,
        range_min=30,
        range_max=40,
        rest_seconds=45,
    )
    assert duration.estimate(_day(carry)) == pytest.approx(_minutes(615))


def test_bilateral_isometry_counts_its_time_once() -> None:
    # prancha 30–40 s: 2 × (40 s + 30 s + 60 s) + 60 s = 320 s
    plank = _exercise(
        block="prevencao",
        pattern="core",
        method="por_tempo",
        unit="segundos",
        sets=2,
        range_min=30,
        range_max=40,
        rest_seconds=30,
    )
    assert duration.estimate(_day(plank)) == pytest.approx(_minutes(320))


def test_a_superset_pair_counts_one_rest_per_round() -> None:
    # a spec, revisão 45, manda o superset economizar tempo: os dois exercícios da rodada
    # somam o trabalho e a rodada tem um descanso só, o do segundo. Remada 96 s de trabalho +
    # anti-rotação 80 s + 30 s de descanso + 2 × 60 s de série: 3 rodadas × 326 s = 978 s,
    # mais a transição de cada exercício (2 × 60 s) = 1098 s
    row = _unilateral(
        pattern="puxar_horizontal",
        sets=3,
        range_min=8,
        range_max=12,
        rest_seconds=45,
        superset_group="A",
    )
    press = _unilateral(
        pattern="anti_rotacao",
        sets=3,
        range_min=8,
        range_max=10,
        rest_seconds=30,
        superset_group="A",
    )
    assert duration.estimate(_day(row, press)) == pytest.approx(_minutes(1098))
    # fora do superset, cada exercício soma o descanso próprio: 663 s + 570 s = 1233 s — o
    # par economiza os 3 descansos da remada (135 s)
    separate = duration.estimate(_day(row | {"superset_group": ""}, press | {"superset_group": ""}))
    assert separate == pytest.approx(_minutes(1233))
    assert separate - duration.estimate(_day(row, press)) == pytest.approx(135 / 60)


def test_full_session_mixes_prep_and_every_block() -> None:
    # preparo de 2 exercícios (560 s) + força 876 s + unilateral 660 s + prancha 320 s =
    # 2416 s = 40,3 min
    day = _day(
        _prep(sets=2, range_min=8, range_max=10, rest_seconds=0),
        _prep(sets=2, range_min=6, range_max=8, rest_seconds=0),
        _exercise(),
        _unilateral(sets=3, range_min=8, range_max=10, rest_seconds=60),
        _exercise(
            block="prevencao",
            pattern="core",
            method="por_tempo",
            unit="segundos",
            sets=2,
            range_min=30,
            range_max=40,
            rest_seconds=30,
        ),
    )
    assert duration.estimate(day) == pytest.approx(_minutes(876 + 660 + 320, prep_exercises=2))


def test_estimate_by_block_sums_to_estimate() -> None:
    # T-084: a conta por bloco (o preparo de cada exercício + cada bloco da versão) soma na
    # estimativa do mesmo dia e versão — é a conta que a mensagem de duração mostra
    day = example_plan().days[0]
    blocks = duration.minutes_by_block(day, version=WorkoutVersion.SHORT)
    assert blocks[Block.PREP] == pytest.approx(2 * 280 / 60)  # 2 exercícios de preparo: 9,3 min
    # agachamento: 3 × (24 + 150 + 60) + 60
    assert blocks[Block.STRENGTH] == pytest.approx(762 / 60)
    assert blocks[Block.UNILATERAL_STABILITY] == 0.0
    assert blocks[Block.PREVENTION] == 0.0
    for day in example_plan().days:
        for version in WorkoutVersion:
            blocks = duration.minutes_by_block(day, version=version)
            assert sum(blocks.values()) == pytest.approx(duration.estimate(day, version=version))


@pytest.mark.parametrize(
    ("day_index", "seconds"),
    # segundos fora do preparo, com o preparo de 2 exercícios (560 s) por cima:
    # Treino A: 762 + 672 + 660 + 570 + 320 = 2984 s; Treino B: 672 + 630 + 567 + 780 = 2649 s
    # (567 = prancha com remada de kettlebell, 3 × (8 × 4 × 2 + 45 + 60) + 60; 780 = superset
    # glúteo + tibial: um descanso por rodada); Treino C: 894 + 660 + 570 + 432 = 2556 s (894 =
    # par de antagonistas remada + desenvolvimento). Completas: 59,1, 53,5 e 51,9 min — cada uma
    # no teto do Lucas (60)
    [(0, 2984), (1, 2649), (2, 2556)],
    ids=["treino-a", "treino-b", "treino-c"],
)
def test_example_plan_days(day_index: int, seconds: int) -> None:
    day = example_plan().days[day_index]
    assert duration.estimate(day) == pytest.approx(_minutes(seconds, prep_exercises=2))


def test_estimate_reads_its_parameters_from_plan_limits() -> None:
    # 1 preparo (480 s); 4 × (6 × 3 s + 120 s + 20 s) + 30 s = 662 s
    limits = PlanLimits().overridden(
        {
            "prep_seconds_per_exercise": 480,
            "seconds_per_rep": 3,
            "transition_seconds": 30,
            "set_overhead_seconds": 20,
        }
    )
    assert duration.estimate(_day(_prep(version="curta"), _exercise()), limits) == pytest.approx(
        (480 + 662) / 60
    )


def test_estimate_measures_a_workout_version_with_the_same_reading() -> None:
    # Treino A: curta = preparo (560 s) + agachamento (762 s) = 22,0 min; média soma o supino
    # (672 s) = 33,2 min; completa = 3544 s = 59,1 min (RF-17)
    day = example_plan().days[0]
    assert duration.estimate(day, version=WorkoutVersion.SHORT) == pytest.approx(_minutes(762, 2))
    assert duration.estimate(day, version=WorkoutVersion.MEDIUM) == pytest.approx(
        _minutes(762 + 672, 2)
    )
    assert duration.estimate(day, version=WorkoutVersion.FULL) == pytest.approx(
        _minutes(762 + 672 + 660 + 570 + 320, 2)
    )


def test_seconds_per_rep_does_not_scale_isometries() -> None:
    plank = _exercise(
        block="prevencao", pattern="core", method="por_tempo", unit="segundos", range_max=40
    )
    limits = PlanLimits().overridden({"seconds_per_rep": 10})
    assert duration.estimate(_day(plank), limits) == duration.estimate(_day(plank))


def test_format_minutes_up_rounds_the_first_decimal_up() -> None:
    # T-093: literais escritos à mão, sem repetir a fórmula. A segunda casa 1–4 sobe
    # (50,61 → 50,7) e a 5 também (50,65 → 50,7); o valor com uma casa só fica (52,4
    # não vira 52,5); o inteiro ganha «,0» (63 → 63,0) e 0,01 sobe para 0,1
    assert format_minutes_up is not None, (
        "coach.validation.duration.format_minutes_up falta (commit feat)"
    )
    assert format_minutes_up(50.61) == "50,7"
    assert format_minutes_up(50.65) == "50,7"
    assert format_minutes_up(52.4) == "52,4"
    assert format_minutes_up(63.0) == "63,0"
    assert format_minutes_up(0.01) == "0,1"
