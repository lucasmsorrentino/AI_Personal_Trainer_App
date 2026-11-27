"""Reatribuição das séries feitas com exercício alternativo (T-105).

O plano traz alternativas para o exercício de equipamento disputado (spec ›
RF-18), e no modo de treino a pessoa pode trocar o exercício da entrada. A
série trocada é gravada no wger com o ``exercise`` do alternativo e o
``slot_entry`` da entrada **original** — o resumo de progresso, que liga a
série ao plano pelo exercício, a perderia. Aqui nasce a peça que conserta
isso, como função pura: :func:`entry_exercise_map` extrai o plano da
estrutura da rotina e :func:`reattribute_alternative_logs` devolve as séries
já atribuídas ao exercício do plano, com o registro de cada troca. Sem I/O e
sem relógio: o módulo recebe tudo pronto. A ligação com o resumo
(:mod:`coach.progress.build`) é feita em outro ticket; qualquer exercício
diferente do planejado dentro da entrada conta como troca, esteja ou não
entre as alternativas listadas no plano.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from coach.wger.models import WorkoutLog


class AlternativeUse(BaseModel):
    """Uma troca de exercício: as séries de uma entrada feitas com outro.

    ``planned_exercise`` é o exercício da entrada no plano; ``used_exercise``,
    o que a pessoa usou de fato; ``session`` e ``date`` vêm da primeira série
    da troca. Séries da mesma sessão, da mesma entrada e do mesmo exercício
    usado viram um registro só, com a contagem em ``sets``.
    """

    model_config = ConfigDict(frozen=True)

    planned_exercise: int
    used_exercise: int
    session: UUID
    date: datetime
    sets: int


def entry_exercise_map(structure: dict[str, Any]) -> dict[int, int]:
    """Mapa id da entrada da rotina → id do exercício planejado nela.

    Recebe a estrutura que ``WgerClient.get_routine_structure`` devolve
    (dias → slots → entradas) e percorre as entradas de todos os dias;
    devolve um dicionário pronto para alimentar
    :func:`reattribute_alternative_logs`.
    """
    entry_to_exercise: dict[int, int] = {}
    for day in structure.get("days", []):
        for slot in day.get("slots", []):
            for entry in slot.get("entries", []):
                entry_to_exercise[int(entry["id"])] = int(entry["exercise"])
    return entry_to_exercise


def reattribute_alternative_logs(
    logs: list[WorkoutLog], entry_exercises: dict[int, int]
) -> tuple[list[WorkoutLog], list[AlternativeUse]]:
    """Séries reatribuídas ao exercício do plano e o registro de cada troca.

    Série cujo ``slot_entry`` está no mapa e cujo ``exercise`` é diferente do
    planejado sai na primeira lista como uma cópia com o ``exercise``
    planejado — nada mais muda nela (o ``slot_entry`` continua o da entrada
    original). Série sem ``slot_entry``, com entrada fora do mapa ou com o
    exercício planejado sai igual e não gera registro. A ordem das séries é
    a de entrada e a lista recebida não é alterada; os registros de uso saem
    na ordem da primeira série de cada troca.
    """
    reattributed: list[WorkoutLog] = []
    uses: list[AlternativeUse] = []
    use_position: dict[tuple[UUID, int, int], int] = {}
    for original in logs:
        entry_id = original.slot_entry
        if entry_id is None:
            reattributed.append(original)
            continue
        planned = entry_exercises.get(entry_id)
        if planned is None or planned == original.exercise:
            reattributed.append(original)
            continue
        reattributed.append(original.model_copy(update={"exercise": planned}))
        key = (original.session, entry_id, original.exercise)
        position = use_position.get(key)
        if position is None:
            use_position[key] = len(uses)
            uses.append(
                AlternativeUse(
                    planned_exercise=planned,
                    used_exercise=original.exercise,
                    session=original.session,
                    date=original.date,
                    sets=1,
                )
            )
        else:
            earlier = uses[position]
            uses[position] = AlternativeUse(
                planned_exercise=earlier.planned_exercise,
                used_exercise=earlier.used_exercise,
                session=earlier.session,
                date=earlier.date,
                sets=earlier.sets + 1,
            )
    return reattributed, uses
