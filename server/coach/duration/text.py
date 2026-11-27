"""``duration_text`` (T-172): a medida vira o texto em PT-BR do comando.

Só tempos e contagens (privacidade, como o texto que a IA lê): nada de
nome da pessoa, e-mail ou id — nem de rotina, nem de sessão, nem de
exercício do wger. As estimativas usam o arredondamento oficial
:func:`coach.validation.duration.format_minutes_up` — o mesmo do
«mostrar» — para a mesma sessão não ter dois números; os tempos reais
vêm com uma casa decimal, sem arredondar para cima: medir não é estimar.
"""

from __future__ import annotations

from datetime import date

from coach.domain.vocab import Block, Weekday, WorkoutVersion
from coach.duration.measure import (
    BlockDuration,
    DurationReport,
    ExcludedSessions,
    IntervalCalibration,
)
from coach.validation.duration import format_minutes_up

_HEADER = "Duração real dos treinos da rotina atual"

_NO_WORKOUTS = "Nenhum treino com início e fim para medir."

_MEDIANS_TITLE = "Medianas que calibram a estimativa"

_SET_INTERVAL_LABEL = "entre séries do mesmo exercício"

_TRANSITION_LABEL = "entre um exercício e o seguinte"

_NO_SAMPLES = "sem medidas"

_BLOCK_LABELS: dict[Block, str] = {
    Block.PREP: "preparo",
    Block.STRENGTH: "força",
    Block.UNILATERAL_STABILITY: "unilateral e estabilidade",
    Block.PREVENTION: "prevenção",
}


def duration_text(report: DurationReport) -> str:
    """O texto que ``coach duracao medir`` imprime; veja o módulo para o formato."""
    lines = [_HEADER]
    if report.workouts:
        for measured in report.workouts:
            lines.append("")
            lines.append(_workout_header(measured.when, measured.version))
            lines.append(_duration_line(measured.real_minutes, measured.estimated_minutes))
            lines.extend(_block_line(block) for block in measured.blocks)
    else:
        lines.append("")
        lines.append(_NO_WORKOUTS)
    lines.append("")
    lines.append(_MEDIANS_TITLE)
    lines.append(_median_line(_SET_INTERVAL_LABEL, report.set_interval))
    lines.append(_median_line(_TRANSITION_LABEL, report.transition))
    if report.excluded.without_end or report.excluded.without_an_exercise_of_two_sets:
        lines.append("")
        lines.append(f"Fora das medianas: {_exclusions_line(report.excluded)}")
    return "\n".join(lines)


def _workout_header(when: date, version: WorkoutVersion | None) -> str:
    weekday = Weekday.from_iso(when.isoweekday()).value
    label = version.value if version is not None else "não dada pelos checks"
    return f"Treino {when:%d/%m} ({weekday}) · versão {label}"


def _duration_line(real: float, estimated: float | None) -> str:
    planned = (
        f" · {format_minutes_up(estimated)} min estimados" if estimated is not None else ""
    )
    return f"  treino: {_minutes(real)} min reais{planned}"


def _block_line(block: BlockDuration) -> str:
    real = _minutes(block.real_minutes) if block.real_minutes is not None else "sem check"
    return (
        f"  {_BLOCK_LABELS[block.block]}: {real} min reais"
        f" · {format_minutes_up(block.estimated_minutes)} min estimados"
    )


def _median_line(label: str, calibration: IntervalCalibration | None) -> str:
    if calibration is None:
        return f"  {label}: {_NO_SAMPLES}"
    return (
        f"  {label}: {_seconds(calibration.real_seconds)} s reais"
        f" · {_seconds(calibration.planned_seconds)} s previstos"
        f" · {_plural(calibration.samples, 'medida', 'medidas')}"
    )


def _exclusions_line(excluded: ExcludedSessions) -> str:
    reasons: list[str] = []
    if excluded.without_end:
        reasons.append(f"{_plural(excluded.without_end, 'sessão', 'sessões')} sem fim")
    if excluded.without_an_exercise_of_two_sets:
        reasons.append(
            f"{_plural(excluded.without_an_exercise_of_two_sets, 'sessão', 'sessões')} "
            "sem exercício do plano com duas séries"
        )
    return " · ".join(reasons)


def _minutes(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def _seconds(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"
