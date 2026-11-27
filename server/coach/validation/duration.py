"""Duração estimada da sessão (SPEC-002 § Duração; spec § Regras de equilíbrio, P-10).

A leitura é pessimista, porque serve de teto («até o limite do perfil»), e é calibrada com
a duração real dos treinos (medida do arquiteto em 24/11/2026, T-173):

- o preparo vale ``prep_seconds_per_exercise`` por exercício de preparo da versão (280 s:
  mediana de 23,25 min em 5 exercícios), o que quer que o exercício peça de séries e
  descanso;
- fora do preparo, cada série vale o trabalho (:func:`work_seconds`) mais o descanso mais
  ``set_overhead_seconds`` (60 s: arrumar a carga, marcar a série, descanso que passa);
- cada exercício fora do preparo soma ``transition_seconds``;
- superset economiza tempo: os exercícios da rodada somam o trabalho e a rodada tem um
  descanso só, o do último exercício do grupo (spec, revisão 45). As rodadas emparelham uma
  série de cada exercício; série sem par — grupo com contagens de séries diferentes — conta
  como exercício separado, com o descanso próprio.

Cada versão do treino (RF-17) é medida com a mesma leitura, sobre os exercícios que nela
entram (``exercises_for_version``): a curta leva o preparo inteiro e paga só os exercícios
de preparo que nela entram.
"""

import math
from collections.abc import Sequence

from coach.domain.plan import DayPlan, ExercisePrescription, exercises_for_version
from coach.domain.rules import PlanLimits
from coach.domain.vocab import BLOCK_ORDER, Block, Laterality, Unit, WorkoutVersion


def work_seconds(exercise: ExercisePrescription, limits: PlanLimits) -> int:
    """Segundos de trabalho de uma série fora do preparo.

    O teto da faixa × ``seconds_per_rep`` em repetições, ou o teto da faixa em segundos, e
    dobra no unilateral, porque a faixa é por lado. É o termo de trabalho da estimativa
    aqui e do previsto do medidor (:mod:`coach.duration.measure`) — um lugar só para os
    dois, para que a mediana prevista mude junto com a estimativa (carona de 23/11/2026).
    """
    per_side = exercise.range_max
    if exercise.unit == Unit.REPETITIONS:
        per_side *= limits.seconds_per_rep
    sides = 2 if exercise.laterality == Laterality.UNILATERAL else 1
    return per_side * sides


def exercise_seconds(exercise: ExercisePrescription, limits: PlanLimits) -> int:
    """Segundos estimados de um exercício fora do preparo, com a transição.

    Fora de superset: séries × (trabalho + descanso + termo por série) + transição. Dentro
    de um grupo em superset, este valor é só a parte do exercício na conta do grupo — o
    desconto de quem perde os descansos das rodadas emparelhadas vem de
    :func:`_seconds_with_supersets`.
    """
    per_set = work_seconds(exercise, limits) + exercise.rest_seconds
    return exercise.sets * (per_set + limits.set_overhead_seconds) + limits.transition_seconds


def _prep_seconds(day: DayPlan, limits: PlanLimits, version: WorkoutVersion) -> int:
    """Segundos do preparo da ``version``: 280 s por exercício de preparo que nela entra."""
    prep = [ex for ex in exercises_for_version(day, version) if ex.block == Block.PREP]
    return len(prep) * limits.prep_seconds_per_exercise


def estimate(
    day: DayPlan,
    limits: PlanLimits | None = None,
    version: WorkoutVersion = WorkoutVersion.FULL,
) -> float:
    """Minutos estimados da ``version`` da sessão (padrão: completa; RF-17).

    Os parâmetros vêm de ``limits`` (padrão: ``PlanLimits()``).
    """
    limits = limits or PlanLimits()
    chosen = [ex for ex in exercises_for_version(day, version) if ex.block != Block.PREP]
    seconds = _prep_seconds(day, limits, version) + sum(_seconds_with_supersets(chosen, limits))
    return seconds / 60


def minutes_by_block(
    day: DayPlan,
    limits: PlanLimits | None = None,
    version: WorkoutVersion = WorkoutVersion.FULL,
) -> dict[Block, float]:
    """Minutos estimados por bloco da ``version`` (padrão: completa; RF-17, T-084).

    A mesma leitura de ``estimate``: o preparo entra com os exercícios de preparo da versão
    e cada exercício fora dele soma na chave do próprio bloco, então a soma dos blocos é a
    estimativa do dia e versão. Blocos vazios entram com 0.
    """
    limits = limits or PlanLimits()
    seconds: dict[Block, int] = {block: 0 for block in BLOCK_ORDER if block != Block.PREP}
    chosen = [ex for ex in exercises_for_version(day, version) if ex.block != Block.PREP]
    for exercise, seconds_of_exercise in zip(
        chosen, _seconds_with_supersets(chosen, limits), strict=True
    ):
        seconds[exercise.block] += seconds_of_exercise
    return {
        Block.PREP: _prep_seconds(day, limits, version) / 60,
        **{block: value / 60 for block, value in seconds.items()},
    }


def format_minutes_up(value: float) -> str:
    """Minutos arredondados para cima na primeira casa, com vírgula (T-089).

    O recuo de um milionésimo neutraliza o erro de ponto flutuante: 52,4 guardado como
    52,400…01 subia para 52,5 sem ele. Assim uma estimativa acima do teto nunca aparece
    igual ao teto e uma dentro da folga nunca aparece acima dela. T-093: é também o
    arredondamento da linha das versões do «mostrar», para a mesma sessão não ter dois
    números — o do aviso e o da linha.
    """
    return f"{math.ceil(value * 10 - 1e-6) / 10:.1f}".replace(".", ",")


def _seconds_with_supersets(
    exercises: Sequence[ExercisePrescription], limits: PlanLimits
) -> list[int]:
    """Os segundos de cada exercício, com o desconto de quem está em superset.

    Um grupo em superset (exercícios contíguos com a mesma letra, todos na mesma versão —
    a regra ``regra.superset_partido`` garante) emparelha uma série de cada por rodada, e a
    rodada tem um descanso só, o do último exercício do grupo: cada exercício soma as
    próprias séries com o termo por série e a própria transição, os descansos das rodadas
    ficam com o último e o que sobra de séries sem par (grupo com contagens diferentes)
    conta como exercício separado, com o descanso próprio.
    """
    seconds: list[int] = []
    index = 0
    while index < len(exercises):
        letter = exercises[index].superset_group
        if not letter:
            seconds.append(exercise_seconds(exercises[index], limits))
            index += 1
            continue
        end = index
        while end < len(exercises) and exercises[end].superset_group == letter:
            end += 1
        group = exercises[index:end]
        rounds = min(member.sets for member in group)
        for member in group:
            unpaired_rests = (member.sets - rounds) * member.rest_seconds
            round_rests = rounds * group[-1].rest_seconds if member is group[-1] else 0
            seconds.append(
                member.sets * (work_seconds(member, limits) + limits.set_overhead_seconds)
                + unpaired_rests
                + round_rests
                + limits.transition_seconds
            )
        index = end
    return seconds
