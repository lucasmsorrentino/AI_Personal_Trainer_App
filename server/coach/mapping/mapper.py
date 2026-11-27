"""Plano do mesociclo → rascunho da rotina do wger (spec § Como o personal se encaixa no wger).

Regras do mapeamento:

- **Sequência de treinos (spec rev. 45).** A rotina tem só os dias de treino, um por treino do
  plano, na ordem da sequência: o Treino A é o dia de ``order`` 1, o B o de ``order`` 2, e assim por
  diante. Dia de descanso não entra: o próximo treino é o seguinte ao último feito, no dia em que a
  pessoa puder treinar. ``fit_in_week`` e ``need_logs_to_advance`` ficam desligados.
- **Iterações.** Cada volta (uma passada pela sequência) é uma iteração: as de progressão e, por
  último, a de recalibração.
- **Descrição da rotina.** A descrição começa com a linha ``Voltas: <total de voltas>`` (progressão
  + recalibração), para o app ler quantas voltas o mesociclo tem (SPEC-004 § Rotina); o texto de
  apresentação vem na linha seguinte.
- **Datas.** A rotina começa em ``start_date`` e acaba quando as voltas cabem no ritmo de
  ``workouts_per_week`` (os treinos por semana do perfil), com 2 semanas de folga: ``start_date +
  7 × (semanas estimadas + 2) − 1``. A folga deixa a rotina seguir como a atual se a pessoa treinar
  menos que o previsto. Sem ``workouts_per_week``, vale uma volta por semana (tantos treinos por
  semana quantos a sequência tem). O wger aceita rotina de até 120 dias (``ROUTINE_MAX_DAYS``):
  quando a estimativa com a folga passa disso, o fim fica no 120º dia.
- **Slots.** Um slot por exercício, ou um por superset (as entradas dele no mesmo slot, na ordem do
  plano). Os slots seguem a ordem dos blocos (preparo → força → unilateral e estabilidade →
  prevenção), estável dentro do bloco; o superset vai no bloco do primeiro exercício.
- **Entradas e lado (SPEC-004).** Uma entrada por exercício, menos o unilateral feito um lado de
  cada vez nos blocos de força e de unilateral e estabilidade: esse vira duas entradas seguidas no
  mesmo slot, primeiro o ``starting_side`` e depois o outro. O alternado do catálogo (troca de lado
  a cada repetição) fica com uma entrada em qualquer bloco; o unilateral do preparo e da prevenção
  também, marcado «Cada lado». O comentário da entrada diz o lado, a versão, as alternativas com o
  id local no wger e a nota da IA, em até 100 caracteres (``coach.mapping.notes``).
- **Configs.** ``sets``, ``repetitions``, ``max-repetitions``, ``rir`` e ``rest`` em toda iteração,
  com o mesmo valor; na recalibração, ``ceil(séries / 2)`` séries (mínimo 1). Sem ``weight`` na F1
  (P-08). Isometria vai como ``iso`` com unidade em segundos. No exercício feito por lado, a
  primeira entrada tem ``rest`` 0 (entre um lado e o outro não há descanso) e a segunda, o do plano.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cache
from pathlib import Path
from uuid import UUID

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.plan import (
    DayPlan,
    ExercisePrescription,
    MesocyclePlan,
    estimated_calendar_weeks,
    recalibration_sets,
)
from coach.domain.vocab import Block, Implement, Laterality, Side, Unit
from coach.mapping.draft import (
    DAY_NAME_MAX_LENGTH,
    ENTRY_COMMENT_MAX_LENGTH,
    ROUTINE_DESCRIPTION_MAX_LENGTH,
    ROUTINE_MAX_DAYS,
    ROUTINE_NAME_MAX_LENGTH,
    SLOT_COMMENT_MAX_LENGTH,
    ConfigDraft,
    ConfigKind,
    DayDraft,
    EntryDraft,
    EntryType,
    RepetitionUnit,
    RoutineDraft,
    SlotDraft,
)
from coach.mapping.notes import (
    ALTERNATIVES_JOINER,
    ALTERNATIVES_LABEL,
    BLOCK_LABELS,
    NOTE_SEPARATOR,
    SUPERSET_LABEL,
    VERSION_LABELS,
    EntrySide,
    FirstSide,
    implement_suffix,
    name_breaks_the_format,
    side_prefix,
)

# BLOCK_LABELS e VERSION_LABELS moram em notes; seguem exportados daqui para quem já os lia.
__all__ = [
    "BLOCK_LABELS",
    "DEFAULT_CATALOG_PATH",
    "VERSION_LABELS",
    "routine_name",
    "to_draft",
    "validate_draft",
]

DAYS_IN_WEEK = 7
SLACK_WEEKS = 2
"""Folga no fim da rotina: a rotina segue como a atual se a pessoa treinar menos que o previsto."""
ELLIPSIS = "…"
DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalog" / "exercises.yaml"

BY_SIDE_BLOCKS = frozenset({Block.STRENGTH, Block.UNILATERAL_STABILITY})
"""Blocos em que o unilateral não alternado vira uma entrada por lado (RF-06)."""
ALTERNATIVE_NAME_MIN_LENGTH = 12
"""O nome encurtado de uma alternativa nunca fica abaixo disto, contando o «…»."""
NOTE_GUARD = "Alt.:"
NOTE_GUARD_PREFIX = "Obs.: "
"""A nota que começa por ``Alt.:`` ganha este prefixo, para o leitor não a tomar por alternativa."""

_ENTRY_SIDES = {Side.LEFT: EntrySide.LEFT, Side.RIGHT: EntrySide.RIGHT}
_FIRST_SIDES = {Side.LEFT: FirstSide.LEFT, Side.RIGHT: FirstSide.RIGHT}
_OTHER_SIDE = {Side.LEFT: Side.RIGHT, Side.RIGHT: Side.LEFT}


@cache
def _default_catalog() -> Catalog:
    return load_catalog(DEFAULT_CATALOG_PATH)


def routine_name(number: int, start_date: date) -> str:
    """``Mesociclo <n> · <dd/mm/aaaa>``, dentro dos 25 caracteres do wger."""
    name = f"Mesociclo {number} · {start_date:%d/%m/%Y}"
    if number < 1 or len(name) > ROUTINE_NAME_MAX_LENGTH:
        raise ValueError(
            f"número do mesociclo {number} fora do aceito: de 1 até caber nos "
            f"{ROUTINE_NAME_MAX_LENGTH} caracteres do nome da rotina"
        )
    return name


def to_draft(
    plan: MesocyclePlan,
    exercise_ids: Mapping[UUID, int],
    start_date: date,
    *,
    number: int,
    catalog: Catalog | None = None,
    workouts_per_week: int | None = None,
) -> RoutineDraft:
    """O rascunho da rotina nova do mesociclo ``number``, começando em ``start_date``.

    ``exercise_ids`` mapeia a UUID do catálogo para o id local do exercício no wger (resolvido
    antes, pelo T-026), do exercício e das alternativas. Falta de id é erro: nenhum exercício some
    do plano em silêncio.

    ``catalog`` dá os nomes das alternativas e diz quem é alternado. Sem ele, os nomes vêm do
    catálogo do repositório e nenhum exercício é alternado (SPEC-004).

    ``workouts_per_week`` são os treinos por semana do perfil: só estimam a data de fim. Sem ele,
    vale uma volta por semana.
    """
    if isinstance(start_date, datetime):
        raise TypeError("start_date é uma data de calendário (date), não um datetime")
    name = routine_name(number, start_date)
    missing = sorted(
        {
            str(e.exercise_id)
            for d in plan.days
            for e in d.exercises
            if e.exercise_id not in exercise_ids
        }
    )
    if missing:
        raise ValueError(f"exercício sem id local no wger: {', '.join(missing)}")
    missing_alternatives = sorted(
        {
            f"{alternative} (alternativa de {e.exercise_id})"
            for d in plan.days
            for e in d.exercises
            for alternative in e.alternatives
            if alternative not in exercise_ids
        }
    )
    if missing_alternatives:
        raise ValueError(f"alternativa sem id local no wger: {', '.join(missing_alternatives)}")

    names = catalog if catalog is not None else _default_catalog()
    context = _Context(exercise_ids=exercise_ids, names=names, alternating=catalog)
    turns = plan.total_weeks
    per_week = workouts_per_week if workouts_per_week is not None else len(plan.days)
    draft = RoutineDraft(
        name=name,
        description=_routine_description(plan),
        start=start_date,
        end=_routine_end(start_date, estimated_calendar_weeks(plan, per_week)),
        days=tuple(_day(day, turns, context) for day in plan.days),
    )
    validate_draft(draft)
    return draft


def _routine_description(plan: MesocyclePlan) -> str:
    return (
        f"Voltas: {plan.total_weeks}\n"
        f"Mesociclo de {plan.progression_weeks} voltas de progressão + 1 de recalibração "
        f"(volta {plan.recalibration_week}, metade das séries), com {_workouts(len(plan.days))} "
        "em sequência: o próximo é o seguinte ao último feito. Gerado pelo Coach."
    )


def _workouts(count: int) -> str:
    return f"{count} treino" if count == 1 else f"{count} treinos"


def _routine_end(start_date: date, weeks: int) -> date:
    days = min(DAYS_IN_WEEK * (weeks + SLACK_WEEKS), ROUTINE_MAX_DAYS)
    return start_date + timedelta(days=days - 1)


def validate_draft(draft: RoutineDraft) -> None:
    """Confere textos e contagens contra os limites do wger (draft.py)."""
    if len(draft.name) > ROUTINE_NAME_MAX_LENGTH:
        raise ValueError(
            f"nome da rotina «{draft.name}» tem {len(draft.name)} caracteres, "
            f"limite é {ROUTINE_NAME_MAX_LENGTH}"
        )
    if len(draft.description) > ROUTINE_DESCRIPTION_MAX_LENGTH:
        raise ValueError(
            f"descrição da rotina tem {len(draft.description)} caracteres, "
            f"limite é {ROUTINE_DESCRIPTION_MAX_LENGTH}"
        )
    duration = (draft.end - draft.start).days + 1
    if duration > ROUTINE_MAX_DAYS:
        raise ValueError(
            f"duração da rotina ({duration} dias) excede o limite de {ROUTINE_MAX_DAYS} dias"
        )
    if len(draft.days) > ROUTINE_MAX_DAYS:
        raise ValueError(
            f"contagem de dias da rotina ({len(draft.days)}) excede o limite de {ROUTINE_MAX_DAYS}"
        )
    for day in draft.days:
        if len(day.name) > DAY_NAME_MAX_LENGTH:
            raise ValueError(
                f"nome do dia «{day.name}» tem {len(day.name)} caracteres, "
                f"limite é {DAY_NAME_MAX_LENGTH}"
            )
        for slot in day.slots:
            if len(slot.comment) > SLOT_COMMENT_MAX_LENGTH:
                raise ValueError(
                    f"comentário do slot «{slot.comment}» tem {len(slot.comment)} caracteres, "
                    f"limite é {SLOT_COMMENT_MAX_LENGTH}"
                )
            for entry in slot.entries:
                if len(entry.comment) > ENTRY_COMMENT_MAX_LENGTH:
                    raise ValueError(
                        f"comentário da entrada tem {len(entry.comment)} caracteres, "
                        f"limite é {ENTRY_COMMENT_MAX_LENGTH}"
                    )


@dataclass(frozen=True)
class _Context:
    """O que toda entrada consulta: os ids do wger, os nomes e quem é alternado."""

    exercise_ids: Mapping[UUID, int]
    names: Catalog
    alternating: Catalog | None

    def implement(self, exercise: ExercisePrescription) -> Implement | None:
        """O implemento do exercício, vindo do catálogo; fora dele, nenhum."""
        try:
            return self.names.get(exercise.exercise_id).implement
        except KeyError:
            return None

    def is_alternating(self, exercise: ExercisePrescription) -> bool:
        """Alternado só pelo catálogo passado; sem ele, ou fora dele, ninguém é."""
        if self.alternating is None:
            return False
        try:
            return self.alternating.get(exercise.exercise_id).alternating
        except KeyError:
            return False


def _day(session: DayPlan, weeks: int, context: _Context) -> DayDraft:
    groups = sorted(_groups(session.exercises), key=lambda group: group[0].block.order)
    return DayDraft(
        order=session.position,
        name=session.label,
        description="",
        slots=tuple(_slot(index, group, weeks, context) for index, group in enumerate(groups, 1)),
    )


def _groups(
    exercises: tuple[ExercisePrescription, ...],
) -> list[tuple[ExercisePrescription, ...]]:
    """Agrupa os exercícios por slot: o superset (mesma letra, lado a lado) vira um grupo só."""
    groups: list[list[ExercisePrescription]] = []
    for exercise in exercises:
        letter = exercise.superset_group
        if letter and groups and groups[-1][0].superset_group == letter:
            groups[-1].append(exercise)
        else:
            groups.append([exercise])
    return [tuple(group) for group in groups]


def _slot(
    order: int,
    group: tuple[ExercisePrescription, ...],
    weeks: int,
    context: _Context,
) -> SlotDraft:
    head = group[0]
    comment = BLOCK_LABELS[head.block]
    if head.superset_group:
        comment += f"{SUPERSET_LABEL}{head.superset_group}"
    entries: list[EntryDraft] = []
    for exercise in group:
        sides = _sides(exercise, context)
        # O corpo cabe no espaço do prefixo mais longo: prefixo + corpo nunca passa do limite.
        room = ENTRY_COMMENT_MAX_LENGTH - max(len(prefix) for prefix, _ in sides)
        body = _entry_body(exercise, context, room)
        for prefix, rest in sides:
            entries.append(
                _entry(
                    len(entries) + 1,
                    exercise,
                    context,
                    prefix + body,
                    rest,
                    weeks,
                )
            )
    return SlotDraft(order=order, comment=comment, entries=tuple(entries))


def _sides(exercise: ExercisePrescription, context: _Context) -> list[tuple[str, int]]:
    """Cada entrada do exercício: o prefixo de lado do comentário e o ``rest`` (SPEC-004)."""
    rest = exercise.rest_seconds
    if exercise.laterality == Laterality.BILATERAL:
        return [("", rest)]
    first = exercise.starting_side
    if context.is_alternating(exercise):
        return [(side_prefix(EntrySide.ALTERNATING, _FIRST_SIDES[first]), rest)]
    if exercise.block in BY_SIDE_BLOCKS:
        return [
            (side_prefix(_ENTRY_SIDES[first]), 0),
            (side_prefix(_ENTRY_SIDES[_OTHER_SIDE[first]]), rest),
        ]
    return [(side_prefix(EntrySide.EACH_SIDE, _FIRST_SIDES[first]), rest)]


def _entry(
    order: int,
    exercise: ExercisePrescription,
    context: _Context,
    comment: str,
    rest: int,
    weeks: int,
) -> EntryDraft:
    seconds = exercise.unit == Unit.SECONDS
    return EntryDraft(
        order=order,
        exercise=context.exercise_ids[exercise.exercise_id],
        type=EntryType.ISO if seconds else EntryType.NORMAL,
        repetition_unit=RepetitionUnit.SECONDS if seconds else RepetitionUnit.REPETITIONS,
        comment=comment,
        configs=tuple(
            config
            for week in range(1, weeks + 1)
            for config in _configs(exercise, week, weeks, rest)
        ),
    )


def _entry_body(exercise: ExercisePrescription, context: _Context, room: int) -> str:
    """Versão, implemento, alternativas com o id e a nota da IA, em ``room`` caracteres (sem o
    prefixo de lado).

    A nota cede primeiro; depois os nomes das alternativas; a versão, o implemento e os ids nunca.
    """
    implement = implement_suffix(context.implement(exercise))
    version = VERSION_LABELS[exercise.version] + implement
    alternatives = [_alternative(uuid, exercise, context) for uuid in exercise.alternatives]
    listed = _listed(alternatives, room - len(version))
    header = version + listed
    note = exercise.notes
    if note.startswith(NOTE_GUARD):
        note = NOTE_GUARD_PREFIX + note
    if not note or listed != _listed_in_full(alternatives):
        return _shorten(header, room)
    sep = NOTE_SEPARATOR if listed or implement else " "
    with_note = f"{header}{sep}{note}"
    if len(with_note) <= room or len(header) + len(sep) + 1 + len(ELLIPSIS) <= room:
        return _shorten(with_note, room)
    return _shorten(header, room)


def _alternative(uuid: UUID, exercise: ExercisePrescription, context: _Context) -> tuple[str, int]:
    name = context.names.get(uuid).name
    if name_breaks_the_format(name):
        raise ValueError(
            f"a alternativa «{name}» ({uuid}) do exercício {exercise.exercise_id} tem « ou », "
            "« · » ou « (dígitos)» no fim do nome: o leitor das notas não saberia separá-la"
        )
    return name, context.exercise_ids[uuid]


def _listed_in_full(alternatives: Sequence[tuple[str, int]]) -> str:
    if not alternatives:
        return ""
    return ALTERNATIVES_LABEL + ALTERNATIVES_JOINER.join(
        f"{name} ({local_id})" for name, local_id in alternatives
    )


def _listed(alternatives: Sequence[tuple[str, int]], room: int) -> str:
    """As alternativas que cabem em ``room``: nomes encurtados por igual, sem passar do mínimo, e,
    se nem assim couberem, a última sai. O ``(id)`` de quem fica vai sempre inteiro."""
    kept = list(alternatives)
    while kept:
        listed = _listed_in_full(kept)
        if len(listed) <= room:
            return listed
        fixed = len(listed) - sum(len(name) for name, _ in kept)
        lengths = _shortened_lengths([len(name) for name, _ in kept], room - fixed)
        if lengths is not None:
            return _listed_in_full(
                [
                    (_shorten(name, length), local_id)
                    for (name, local_id), length in zip(kept, lengths, strict=True)
                ]
            )
        kept.pop()
    return ""


def _shortened_lengths(lengths: Sequence[int], budget: int) -> list[int] | None:
    """O tamanho de cada nome para a soma caber em ``budget``: o maior teto comum que cabe, e o
    caractere que sobrar vai para os primeiros nomes cortados. ``None`` se nem o mínimo cabe."""
    if sum(min(length, ALTERNATIVE_NAME_MIN_LENGTH) for length in lengths) > budget:
        return None
    cap = ALTERNATIVE_NAME_MIN_LENGTH
    while sum(min(length, cap + 1) for length in lengths) <= budget and cap < max(lengths):
        cap += 1
    spare = budget - sum(min(length, cap) for length in lengths)
    result = []
    for length in lengths:
        if length > cap and spare > 0:
            result.append(cap + 1)
            spare -= 1
        else:
            result.append(min(length, cap))
    return result


def _shorten(name: str, length: int) -> str:
    if len(name) <= length:
        return name
    return name[: length - len(ELLIPSIS)] + ELLIPSIS


def _configs(
    exercise: ExercisePrescription, week: int, weeks: int, rest: int
) -> tuple[ConfigDraft, ...]:
    """As configs de uma semana; a última é a recalibração, com metade das séries."""
    sets = recalibration_sets(exercise.sets) if week == weeks else exercise.sets
    values = (
        (ConfigKind.SETS, sets),
        (ConfigKind.REPETITIONS, exercise.range_min),
        (ConfigKind.MAX_REPETITIONS, exercise.range_max),
        (ConfigKind.RIR, exercise.target_rir),
        (ConfigKind.REST, rest),
    )
    return tuple(ConfigDraft(kind=kind, iteration=week, value=value) for kind, value in values)
