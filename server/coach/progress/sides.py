"""Séries por lado (T-113, RF-06): juntar os lados e medir a diferença.

O exercício unilateral dos blocos de força e de unilateral e estabilidade é
gravado no wger como duas entradas no mesmo slot, uma por lado (SPEC-004,
versão 2 das notas), e cada lado gera a sua série. A spec conta série feita
nos dois lados como **uma**: este módulo junta os lados e mede a diferença
entre eles, como funções puras. A ligação com o resumo de progresso
(:mod:`coach.progress.build`) é feita em outro ticket.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from coach.mapping.notes import EntrySide, parse_entry_comment
from coach.wger.models import WorkoutLog


class SideMeasure(StrEnum):
    """A medida da diferença entre os lados de um exercício."""

    REPS = "rep"
    LOAD_TIMES_REPS = "kg_x_rep"
    SECONDS = "s"
    MIXED_UNITS = "mixed_units"


class SideEntry(BaseModel):
    """Uma entrada de lado da rotina: o lado e a chave do par dela.

    A chave do par é o slot com o exercício: as duas entradas de um
    exercício por lado no mesmo slot compartilham a chave.
    """

    model_config = ConfigDict(frozen=True)

    side: EntrySide
    slot: int
    exercise: int


class SideBalance(BaseModel):
    """A diferença entre os lados de um exercício que teve série de lado.

    ``measure`` é ``s`` quando as séries dos dois lados são em segundos;
    ``mixed_units`` quando o exercício mistura unidades das repetições (sem
    médias nem lado mais fraco: não há comparação); ``kg_x_rep`` quando
    todas as séries têm peso em quilo e repetições em repetições; senão,
    ``rep``. ``left_mean``
    e ``right_mean`` são a média por série da medida — todas as séries de
    lado do exercício entram, pareadas ou não —, com uma casa decimal; sem
    série de um lado, a média dele é ``None`` e não há lado mais fraco nem
    diferença. ``sessions`` conta as sessões em que o exercício teve série
    dos dois lados, ainda que em slots distintos, e ``unpaired``, as séries
    que ficaram sem par.
    """

    model_config = ConfigDict(frozen=True)

    exercise: int
    measure: SideMeasure
    left_mean: Decimal | None
    right_mean: Decimal | None
    weaker_side: EntrySide | None
    difference_pct: int
    sessions: int
    unpaired: int


def entry_sides(structure: dict[str, Any]) -> dict[int, SideEntry]:
    """Mapa id da entrada da rotina → lado e chave do par, das entradas de lado.

    Recebe a estrutura que ``WgerClient.get_routine_structure`` devolve
    (dias → slots → entradas) e lê o comentário de cada entrada com
    :func:`coach.mapping.notes.parse_entry_comment`. Entrada sem lado,
    «cada lado» ou «alternado» fica fora do mapa: só lado único entra, uma
    chave por entrada.
    """
    sides: dict[int, SideEntry] = {}
    for day in structure.get("days", []):
        for slot in day.get("slots", []):
            slot_id = int(slot["id"])
            for entry in slot.get("entries", []):
                note = parse_entry_comment(entry.get("comment", ""))
                if note.side not in (EntrySide.LEFT, EntrySide.RIGHT):
                    continue
                sides[int(entry["id"])] = SideEntry(
                    side=note.side,
                    slot=slot_id,
                    exercise=int(entry["exercise"]),
                )
    return sides


_SECONDS_UNIT = 3
"""A unidade das repetições do wger que conta segundos (isometria)."""

_PairKey = tuple[UUID, int, int]
"""Uma sessão com um par de lados: (sessão, slot, exercício)."""


def pair_side_logs(
    logs: list[WorkoutLog], sides: dict[int, SideEntry]
) -> tuple[list[WorkoutLog], list[SideBalance]]:
    """Séries com os lados juntados e o balanço da diferença por exercício.

    Dentro de uma sessão e de um par (o slot com o exercício), a 1ª série da
    esquerda junta com a 1ª da direita, a 2ª com a 2ª, na ordem de ``date``.
    A série juntada carrega o menor ``repetitions``, ``weight`` e ``rir``
    dos dois lados — sem o valor num lado, nenhum —, a ``date`` mais tardia
    e o ``slot_entry`` da entrada da esquerda; o resto vem da série da
    esquerda. É o lado fraco que diz se o alvo foi cumprido (spec ›
    «Simetria»: o lado forte iguala o fraco), por isso o menor valor. Série
    sem par não sai na lista e conta em ``unpaired`` do balanço do
    exercício. Série de entrada fora do mapa sai igual, na posição dela — a
    série juntada entra na posição da primeira série do par —, e a lista
    recebida não é alterada.

    Sai um :class:`SideBalance` por exercício com série de lado, na ordem da
    primeira série de cada exercício. Função pura: nada de I/O, nada de
    relógio.
    """
    grouped = _group_side_logs(logs, sides)
    joining = _join_pairs(grouped)
    paired = _replace_with_joined(logs, grouped.position_of, joining.joined_by_position)
    balances = [
        _balance(
            exercise,
            grouped.by_exercise[exercise],
            len(joining.sessions_with_both.get(exercise, set())),
            joining.unpaired_by_exercise.get(exercise, 0),
        )
        for exercise in grouped.exercise_order
    ]
    return paired, balances


@dataclass
class _SideGroups:
    """As séries de lado, agrupadas por par e por exercício."""

    position_of: dict[UUID, int]
    """A posição, na lista recebida, de cada série de lado (por id)."""
    by_pair: dict[_PairKey, dict[EntrySide, list[WorkoutLog]]]
    by_exercise: dict[int, dict[EntrySide, list[WorkoutLog]]]
    exercise_order: list[int]
    """Os exercícios na ordem da primeira série de cada um."""


@dataclass
class _Joining:
    """O que juntar os pares deixa: as séries juntadas e as contas dos balanços."""

    joined_by_position: dict[int, WorkoutLog]
    """A série juntada, na posição da primeira série do par."""
    unpaired_by_exercise: dict[int, int]
    sessions_with_both: dict[int, set[UUID]]
    """As sessões em que o exercício teve série dos dois lados, por exercício."""


def _group_side_logs(logs: list[WorkoutLog], sides: dict[int, SideEntry]) -> _SideGroups:
    """Separa as séries de lado (entrada no mapa) e as agrupa; o resto fica de fora."""
    grouped = _SideGroups(position_of={}, by_pair={}, by_exercise={}, exercise_order=[])
    for position, one_log in enumerate(logs):
        if one_log.slot_entry is None:
            continue
        info = sides.get(one_log.slot_entry)
        if info is None:
            continue
        grouped.position_of[one_log.id] = position
        grouped.by_pair.setdefault((one_log.session, info.slot, info.exercise), {}).setdefault(
            info.side, []
        ).append(one_log)
        if info.exercise not in grouped.by_exercise:
            grouped.by_exercise[info.exercise] = {}
            grouped.exercise_order.append(info.exercise)
        grouped.by_exercise[info.exercise].setdefault(info.side, []).append(one_log)
    return grouped


def _join_pairs(grouped: _SideGroups) -> _Joining:
    """Junta a 1ª série da esquerda com a 1ª da direita, e assim por diante, em cada par."""
    joining = _Joining(joined_by_position={}, unpaired_by_exercise={}, sessions_with_both={})
    sides_in_session: dict[tuple[UUID, int], set[EntrySide]] = {}
    for (session_id, _, exercise), by_side in grouped.by_pair.items():
        lefts = sorted(by_side.get(EntrySide.LEFT, []), key=_by_date)
        rights = sorted(by_side.get(EntrySide.RIGHT, []), key=_by_date)
        pairs = min(len(lefts), len(rights))
        for index in range(pairs):
            left, right = lefts[index], rights[index]
            first = left if grouped.position_of[left.id] < grouped.position_of[right.id] else right
            joining.joined_by_position[grouped.position_of[first.id]] = _join(left, right)
        unpaired = len(lefts) + len(rights) - 2 * pairs
        if unpaired:
            joining.unpaired_by_exercise[exercise] = (
                joining.unpaired_by_exercise.get(exercise, 0) + unpaired
            )
        sides_in_session.setdefault((session_id, exercise), set()).update(by_side)
    for (session_id, exercise), sides_seen in sides_in_session.items():
        if EntrySide.LEFT in sides_seen and EntrySide.RIGHT in sides_seen:
            joining.sessions_with_both.setdefault(exercise, set()).add(session_id)
    return joining


def _replace_with_joined(
    logs: list[WorkoutLog],
    position_of: dict[UUID, int],
    joined_by_position: dict[int, WorkoutLog],
) -> list[WorkoutLog]:
    """A lista com cada par trocado pela série juntada, na posição da primeira do par;
    a série sem par sai da lista e a série fora do mapa de lados fica como está."""
    paired: list[WorkoutLog] = []
    for one_log in logs:
        if one_log.id not in position_of:
            paired.append(one_log)
            continue
        joined_series = joined_by_position.get(position_of[one_log.id])
        if joined_series is not None:
            paired.append(joined_series)
    return paired


def _by_date(one_log: WorkoutLog) -> datetime:
    return one_log.date


def _join(left: WorkoutLog, right: WorkoutLog) -> WorkoutLog:
    """A série dos dois lados: o menor valor de cada campo, o resto da esquerda."""
    return left.model_copy(
        update={
            "date": max(left.date, right.date),
            "repetitions": _lower(left.repetitions, right.repetitions),
            "weight": _lower(left.weight, right.weight),
            "rir": _lower(left.rir, right.rir),
        }
    )


def _lower(one: Decimal | None, other: Decimal | None) -> Decimal | None:
    """O menor dos dois valores; sem o valor num dos lados, nenhum."""
    if one is None or other is None:
        return None
    return min(one, other)


def _balance(
    exercise: int,
    by_side: dict[EntrySide, list[WorkoutLog]],
    sessions: int,
    unpaired: int,
) -> SideBalance:
    logs_of_exercise = by_side.get(EntrySide.LEFT, []) + by_side.get(EntrySide.RIGHT, [])
    measure = _measure_of(logs_of_exercise)
    left_mean = _mean(by_side.get(EntrySide.LEFT, []), measure)
    right_mean = _mean(by_side.get(EntrySide.RIGHT, []), measure)
    return SideBalance(
        exercise=exercise,
        measure=measure,
        left_mean=left_mean,
        right_mean=right_mean,
        weaker_side=_weaker_side(left_mean, right_mean),
        difference_pct=_difference_pct(left_mean, right_mean),
        sessions=sessions,
        unpaired=unpaired,
    )


def _measure_of(logs: list[WorkoutLog]) -> SideMeasure:
    """A medida do exercício, pela unidade das repetições das séries com valor.

    Unidades diferentes no mesmo exercício (troca livre) não têm uma média
    em comum; só segundos, em todas, medem o tempo; o resto segue a regra do
    quilo e das repetições.
    """
    units = {one.repetitions_unit for one in logs if one.repetitions is not None}
    if len(units) > 1:
        return SideMeasure.MIXED_UNITS
    if units == {_SECONDS_UNIT}:
        return SideMeasure.SECONDS
    if all(_is_kg_x_rep(one) for one in logs):
        return SideMeasure.LOAD_TIMES_REPS
    return SideMeasure.REPS


def _is_kg_x_rep(one_log: WorkoutLog) -> bool:
    """Se a série tem peso em quilo e repetições em repetições."""
    return (
        one_log.weight is not None
        and one_log.repetitions is not None
        and one_log.weight_unit == 1
        and one_log.repetitions_unit == 1
    )


def _mean(logs: list[WorkoutLog], measure: SideMeasure) -> Decimal | None:
    values: list[Decimal] = []
    for one_log in logs:
        value = _value_of(one_log, measure)
        if value is not None:
            values.append(value)
    if not values:
        return None
    total = sum(values, start=Decimal(0)) / len(values)
    return total.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _value_of(one_log: WorkoutLog, measure: SideMeasure) -> Decimal | None:
    """O valor da série na medida, se a série tem o que ela pede."""
    if measure is SideMeasure.MIXED_UNITS:
        return None
    if measure is SideMeasure.LOAD_TIMES_REPS:
        if one_log.weight is None or one_log.repetitions is None:
            return None
        return one_log.weight * one_log.repetitions
    return one_log.repetitions


def _weaker_side(left: Decimal | None, right: Decimal | None) -> EntrySide | None:
    if left is None or right is None or left == right:
        return None
    return EntrySide.LEFT if left < right else EntrySide.RIGHT


def _difference_pct(left: Decimal | None, right: Decimal | None) -> int:
    if left is None or right is None or left == right:
        return 0
    highest, lowest = max(left, right), min(left, right)
    percentage = (highest - lowest) / highest * 100
    return int(percentage.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
