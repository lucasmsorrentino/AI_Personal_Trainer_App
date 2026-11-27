"""``build_progress`` (T-071): monta o resumo do progresso, sem nenhum I/O.

Os dados entram como parâmetros — plano aprovado, sessões, logs, catálogo e
``today`` — e quem busca no wger é o chamador. As traduções que dependem do
wger também entram prontas: o inverso de ``exercise_ids_by_uuid()`` (id local
→ UUID do catálogo) e o mapa dia do wger → ``DayPlan``
(:func:`coach.progress.service.day_plan_by_wger_id`).

Regras (spec › «Motor de treinamento › Limites que a IA não fura»):

- a **volta** é a unidade de progressão (revisão 45 da spec, T-170):
  :func:`session_turns` a tira da ordem das sessões da rotina — começa volta
  nova quando o treino feito vem antes do último na ordem, ou é o mesmo —, a
  adesão é por volta e as séries esperadas seguem a volta (metade na
  recalibração, que é a última volta);
- 1RM estimado por **Epley** com repetições feitas + RIR
  (``carga × (1 + (reps + RIR) / 30)``); séries com mais de 4 na reserva
  ficam fora, e só entram logs em kg e repetições;
- exercícios em segundos (isometria, mobilidade, equilíbrio, carregamento)
  ficam ``sem_dado`` de 1RM e contam só séries e tempo;
- **a versão do treino define o que estava planejado nele** (decisão do
  arquiteto de 12/11/2026): exercício de fora da versão treinada não é
  treino, nem pulado, nem denominador — as séries que houver contam como
  trabalho extra, sem o alvo do dia. Exercício de dentro da versão, sem
  série, é pulado: fica no denominador, não conta como treino feito e nunca
  é extremo do 1RM;
- **estagnado** = duas ou mais sessões seguidas abaixo do piso da faixa.

Glossário das marcas: uma sessão conta «abaixo do piso» quando a média das
séries do exercício fica sob o piso do **dia dela**; conta «no topo da faixa»
quando todas as séries batem o teto do dia com RIR no alvo do dia (igual ou
mais duro que o alvo). A mesma UUID pode ter prescrições diferentes em dias
diferentes: cada treino é avaliado pela prescrição do próprio dia, e a
primeira prescrição da UUID no plano define os campos descritivos (unidade e
RIR alvo) do balanço.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, NamedTuple
from uuid import UUID
from zoneinfo import ZoneInfo

from coach.catalog import Catalog
from coach.domain.plan import DayPlan, ExercisePrescription, MesocyclePlan, exercises_for_version
from coach.domain.vocab import WORKOUT_VERSION_ORDER, Unit, Weekday, WorkoutVersion
from coach.progress.alternatives import AlternativeUse
from coach.progress.models import (
    ActivePlanVersion,
    AlternativeDone,
    ExerciseBalance,
    OffPlanExercise,
    ProgressSummary,
    Trend,
    TurnAdherence,
    WorkoutLine,
)
from coach.progress.sides import SideBalance
from coach.wellness import SessionWellness, wellness_lines
from coach.wger.models import WorkoutLog, WorkoutSession

_TIMEZONE = ZoneInfo("America/Sao_Paulo")

#: Epley: 1RM = carga × (1 + (repetições + RIR) / 30).
_EPLEY_DENOMINATOR = Decimal(30)

#: Séries com mais de 4 na reserva ficam fora do 1RM estimado (spec).
_MAX_RIR_FOR_1RM = Decimal(4)

#: Unidade de repetição do wger: 1 = repetições (3 = segundos).
_REPETITIONS_UNIT = 1

#: Unidade de peso do wger: 1 = kg.
_KG_UNIT = 1

_TENTH = Decimal("0.1")


def build_progress(
    plan_version: ActivePlanVersion,
    sessions: Sequence[WorkoutSession],
    logs: Sequence[WorkoutLog],
    catalog: Catalog,
    today: date,
    *,
    wger_exercise_ids: Mapping[int, UUID],
    day_plans: Mapping[int, DayPlan],
    side_balances: Sequence[SideBalance] = (),
    alternative_uses: Sequence[AlternativeUse] = (),
    wellness: Mapping[UUID, SessionWellness] | None = None,
    text_loads: Mapping[int, str] | None = None,
) -> ProgressSummary:
    """Monta o :class:`ProgressSummary` do plano em vigor; determinístico e sem I/O.

    As séries chegam já com os lados juntados e as trocas reatribuídas — quem
    faz isso é o serviço — e ``side_balances`` e ``alternative_uses`` são os
    balanços de lado (:func:`coach.progress.sides.pair_side_logs`) e os usos
    de alternativa (:func:`coach.progress.alternatives.reattribute_alternative_logs`)
    que saem junto (T-123). ``wellness`` é o mapa sessão → check-in e
    fechamento (:func:`coach.wellness.wellness_by_session`), que vira as
    linhas de cada treino, e ``text_loads``, o mapa id do exercício no wger →
    frase de :func:`coach.progress.loads.describe_text_loads`, que vira a
    linha de carga em texto do balanço do exercício (T-125).
    """
    plan = plan_version.plan
    ordered = sorted(sessions, key=_session_date)
    turns = session_turns(ordered, day_plans)
    linked, orphan_count = _split_orphans(logs)
    logs_by_session = _group_by_session(linked)
    scopes = _session_scopes(
        ordered, logs_by_session, day_plans, wger_exercise_ids, wellness or {}, turns
    )

    side_by_uuid = {
        wger_exercise_ids[balance.exercise]: balance
        for balance in side_balances
        if balance.exercise in wger_exercise_ids
    }
    alternatives_by_uuid = _alternatives_by_uuid(alternative_uses, catalog, wger_exercise_ids)
    return ProgressSummary(
        plan_start=plan_version.start,
        today=today,
        turns_elapsed=max(turns.values(), default=0),
        turn_adherence=_turn_adherence(
            _turns_in_sequence(ordered, day_plans, turns), len(plan.days)
        ),
        workouts=tuple(_workout_line(scope) for scope in scopes),
        exercises=_exercise_balances(
            plan, scopes, catalog, wger_exercise_ids, side_by_uuid, alternatives_by_uuid,
            text_loads or {},
        ),
        off_plan=_off_plan_exercises(plan, linked, catalog, wger_exercise_ids),
        ignored_orphan_logs=orphan_count,
    )


# --- a volta do mesociclo e as séries esperadas ------------------------------


class TurnExpectation(NamedTuple):
    """A volta do mesociclo e as séries esperadas dos exercícios nela."""

    turn: int
    sets: int


def session_turns(
    sessions: Iterable[WorkoutSession],
    day_plans: Mapping[int, DayPlan],
) -> dict[UUID, int]:
    """A volta de cada treino, pela ordem das sessões da rotina — a regra
    única da volta (T-170; spec › «Estrutura do mesociclo», revisão 45).

    Começa volta nova quando o treino feito vem antes do último feito na
    ordem da sequência (a ``position`` do treino que ``day_plans`` liga ao
    dia), ou é o mesmo: o treino depois do último abre a volta seguinte, e o
    mesmo treino feito de novo também fecha uma volta e abre outra — perder
    um dia não perde o treino, só o adia. Treino em dia fora da sequência
    fica na volta corrente, sem mudar a ordem. A iteração gravada no log não
    decide: a volta sai dos dias feitos, na ordem em que foram feitos.
    """
    position_of = {day_id: day_plan.position for day_id, day_plan in day_plans.items()}
    turns: dict[UUID, int] = {}
    turn = 0
    previous: int | None = None
    for session in sorted(sessions, key=_session_date):
        day_position = position_of.get(session.day)
        if day_position is None:
            turns[session.id] = max(turn, 1)
            continue
        if previous is None or day_position <= previous:
            turn += 1
        turns[session.id] = turn
        previous = day_position
    return turns


def _turns_in_sequence(
    sessions: Sequence[WorkoutSession],
    day_plans: Mapping[int, DayPlan],
    turns: Mapping[UUID, int],
) -> dict[UUID, int]:
    """As voltas dos treinos da sequência: a sessão em dia fora dela
    (descanso, dia órfão) tem volta para a linha do treino, mas não é treino
    feito da volta — não entra na adesão, que nunca passa de feitos >
    planejados (T-180)."""
    return {
        session.id: turns[session.id]
        for session in sessions
        if session.day in day_plans
    }


def turn_and_expected_sets(
    turn: int,
    prescriptions: Iterable[ExercisePrescription],
    progression_turns: int,
) -> TurnExpectation:
    """A volta do mesociclo e as séries esperadas dos exercícios nela.

    Depois das ``progression_turns`` voltas de progressão vem a
    recalibração, a última volta do mesociclo: cada exercício pede metade
    das séries, arredondada para cima; antes, as séries cheias. (O campo do
    plano é ``progression_weeks`` e conta voltas desde a revisão 45 da
    spec.)
    """
    recalibrating = turn > progression_turns
    sets = sum(
        prescription.recalibration_sets if recalibrating else prescription.sets
        for prescription in prescriptions
    )
    return TurnExpectation(turn=turn, sets=sets)


# --- período e adesão ---------------------------------------------------------


def _session_date(session: WorkoutSession) -> date:
    """O dia da sessão no fuso do projeto (``America/Sao_Paulo``)."""
    started = session.datetime_start
    if started.tzinfo is None:
        return started.replace(tzinfo=_TIMEZONE).date()
    return started.astimezone(_TIMEZONE).date()


def _turn_adherence(turns: Mapping[UUID, int], planned: int) -> tuple[TurnAdherence, ...]:
    """Adesão por volta: treinos feitos na volta sobre os treinos da
    sequência (``planned``). A última volta, ainda incompleta, vem «em
    andamento» — atraso não é falta (T-170)."""
    last = max(turns.values(), default=0)
    done_by_turn = Counter(turns.values())
    return tuple(
        TurnAdherence(
            turn=turn,
            planned=planned,
            done=done_by_turn[turn],
            in_progress=turn == last and done_by_turn[turn] < planned,
        )
        for turn in range(1, last + 1)
    )


# --- uma linha por treino -------------------------------------------------------


class _SessionScope(NamedTuple):
    """O que uma sessão define para a linha e para o balanço: o dia do plano,
    a volta dela (pela ordem das sessões, T-170), a versão treinada
    (estimada pelas séries registradas), as séries dela e o wellness que a
    pessoa respondeu nela (T-125)."""

    session: WorkoutSession
    when: date
    turn: int
    day_plan: DayPlan | None
    trained_version: WorkoutVersion | None
    logs: tuple[WorkoutLog, ...]
    done_uuids: frozenset[UUID]
    wellness: SessionWellness | None = None


def _session_scopes(
    ordered_sessions: Sequence[WorkoutSession],
    logs_by_session: Mapping[UUID, list[WorkoutLog]],
    day_plans: Mapping[int, DayPlan],
    wger_exercise_ids: Mapping[int, UUID],
    wellness: Mapping[UUID, SessionWellness],
    turns: Mapping[UUID, int],
) -> list[_SessionScope]:
    scopes: list[_SessionScope] = []
    for session in ordered_sessions:
        session_logs = tuple(logs_by_session.get(session.id, ()))
        day_plan = day_plans.get(session.day)
        done_uuids = frozenset(
            wger_exercise_ids[entry.exercise]
            for entry in session_logs
            if entry.exercise in wger_exercise_ids
        )
        scopes.append(
            _SessionScope(
                session=session,
                when=_session_date(session),
                turn=turns[session.id],
                day_plan=day_plan,
                trained_version=estimated_version(day_plan, done_uuids),
                logs=session_logs,
                done_uuids=done_uuids,
                wellness=wellness.get(session.id),
            )
        )
    return scopes


def _workout_line(scope: _SessionScope) -> WorkoutLine:
    """A linha do treino vale a mesma regra do balanço: a versão treinada
    define o que estava planejado nela — sem versão estimada, o dia inteiro.

    Exercício de fora da versão com série registrada não some: entra na
    contagem «além da versão» (trabalho a mais, sem alvo no treino).
    """
    day_plan = scope.day_plan
    planned: tuple[ExercisePrescription, ...] = (
        tuple(day_plan.exercises) if day_plan is not None else ()
    )
    in_version = tuple(
        prescription
        for prescription in planned
        if _in_trained_version(prescription, scope.trained_version)
    )
    beyond_version = sum(
        1
        for prescription in planned
        if not _in_trained_version(prescription, scope.trained_version)
        and prescription.exercise_id in scope.done_uuids
    )
    done_in_plan = {prescription.exercise_id for prescription in in_version} & scope.done_uuids
    check_in, closing = _wellness_lines(scope)
    return WorkoutLine(
        date=scope.when,
        turn=scope.turn,
        planned_weekday=(
            day_plan.weekday
            if day_plan is not None and day_plan.weekday is not None
            else Weekday.from_iso(scope.when.isoweekday())
        ),
        exercises_done=len(done_in_plan),
        exercises_planned=len(in_version),
        exercises_beyond_version=beyond_version,
        estimated_version=scope.trained_version,
        impression=scope.session.impression,
        notes=_one_line(scope.session.notes),
        check_in=check_in,
        closing=closing,
    )


def _wellness_lines(scope: _SessionScope) -> tuple[str, str]:
    """As linhas de check-in e de fechamento da sessão, como
    :func:`coach.wellness.wellness_lines` as escreve, sem mudança (T-125);
    sem medição de um momento, a linha dele fica vazia e o texto não a traz."""
    if scope.wellness is None:
        return "", ""
    session_id = scope.session.id
    check_in_only = SessionWellness(check_in=scope.wellness.check_in)
    closing_only = SessionWellness(closing=scope.wellness.closing)
    return (
        next(iter(wellness_lines({session_id: check_in_only})), ""),
        next(iter(wellness_lines({session_id: closing_only})), ""),
    )


def _one_line(text: str) -> str:
    """O texto numa linha só: quebras de linha e sequências de espaços viram
    um espaço, sem espaço nas pontas (a anotação vai para a IA — T-094)."""
    return " ".join(text.split())


def estimated_version(
    day_plan: DayPlan | None, done_uuids: Collection[UUID]
) -> WorkoutVersion | None:
    """A maior versão cujos exercícios todos tiveram ao menos uma série registrada.

    Pública desde o T-173 (carona de 23/11/2026): o medidor da duração
    (:mod:`coach.duration.measure`) lê a mesma regra, sem import privado.
    """
    if day_plan is None:
        return None
    best: WorkoutVersion | None = None
    for version in WORKOUT_VERSION_ORDER:
        needed = exercises_for_version(day_plan, version)
        if needed and all(prescription.exercise_id in done_uuids for prescription in needed):
            best = version
    return best


# --- balanço por exercício ------------------------------------------------------


def _split_orphans(logs: Sequence[WorkoutLog]) -> tuple[list[WorkoutLog], int]:
    """Os órfãos (sem ``routine``/``slot_entry``) ficam fora; a conta sobe."""
    linked = [
        entry for entry in logs if entry.routine is not None and entry.slot_entry is not None
    ]
    return linked, len(logs) - len(linked)


def _group_by_session(logs: Sequence[WorkoutLog]) -> dict[UUID, list[WorkoutLog]]:
    grouped: dict[UUID, list[WorkoutLog]] = {}
    for entry in logs:
        grouped.setdefault(entry.session, []).append(entry)
    return grouped


def _exercise_balances(
    plan: MesocyclePlan,
    scopes: Sequence[_SessionScope],
    catalog: Catalog,
    wger_exercise_ids: Mapping[int, UUID],
    side_by_uuid: Mapping[UUID, SideBalance],
    alternatives_by_uuid: Mapping[UUID, tuple[AlternativeDone, ...]],
    text_loads: Mapping[int, str],
) -> tuple[ExerciseBalance, ...]:
    """Um balanço por UUID do plano; a primeira prescrição define os campos
    descritivos (unidade, RIR alvo) e cada treino é avaliado pela prescrição do
    próprio dia — a mesma UUID pode ter séries e faixas diferentes em dias
    diferentes."""
    first_by_uuid: dict[UUID, ExercisePrescription] = {}
    for day_plan in plan.days:
        for prescription in day_plan.exercises:
            first_by_uuid.setdefault(prescription.exercise_id, prescription)
    text_load_by_uuid = {
        wger_exercise_ids[exercise]: phrase
        for exercise, phrase in text_loads.items()
        if exercise in wger_exercise_ids
    }
    balances = [
        _one_balance(
            first_prescription,
            plan.progression_weeks,
            _appearances_of(
                first_prescription.exercise_id, scopes, wger_exercise_ids
            ),
            catalog,
            side_balance=side_by_uuid.get(first_prescription.exercise_id),
            alternatives=alternatives_by_uuid.get(first_prescription.exercise_id, ()),
            text_load=text_load_by_uuid.get(first_prescription.exercise_id),
        )
        for first_prescription in first_by_uuid.values()
    ]
    return tuple(balances)


def _one_balance(
    first_prescription: ExercisePrescription,
    progression_turns: int,
    appearances: Sequence[ExerciseAppearance],
    catalog: Catalog,
    *,
    side_balance: SideBalance | None = None,
    alternatives: tuple[AlternativeDone, ...] = (),
    text_load: str | None = None,
) -> ExerciseBalance:
    return ExerciseBalance(
        exercise_id=first_prescription.exercise_id,
        name=catalog.get(first_prescription.exercise_id).name,
        unit=first_prescription.unit,
        workouts=tuple(when for when, _, entries, _ in appearances if entries),
        sets_done=sum(len(entries) for _, _, entries, _ in appearances),
        sets_planned=_sets_planned(progression_turns, appearances),
        target_rir=first_prescription.target_rir,
        side_balance=side_balance,
        alternatives=alternatives,
        text_load=text_load,
        **_effort_fields(first_prescription, appearances),
    )


class ExerciseAppearance(NamedTuple):
    """Cada treino que contou para o exercício.

    ``prescription`` é a prescrição do dia — ``None`` se o treino não era dia
    de fazer o exercício, sem o alvo; ``logs`` são as séries registradas; e
    ``turn``, a volta da sessão pela ordem da rotina (T-170).
    """

    when: date
    prescription: ExercisePrescription | None
    logs: list[WorkoutLog]
    turn: int


def _appearances_of(
    exercise_uuid: UUID,
    scopes: Sequence[_SessionScope],
    wger_exercise_ids: Mapping[int, UUID],
) -> list[ExerciseAppearance]:
    """Cada treino que contou para o exercício, com a prescrição do dia dele.

    A versão treinada da sessão define o que estava planejado nela:
    exercício de fora da versão não é treino, nem pulado, nem denominador —
    as séries registradas contam como trabalho extra, sem o alvo do dia
    (prescrição ``None``). Exercício de dentro da versão, sem série, é
    pulado: entra com a prescrição do dia para o denominador, mas não tem
    treino. Sessão sem versão estimada não encurtou nada: vale o dia inteiro.
    """
    appearances: list[ExerciseAppearance] = []
    for scope in scopes:
        prescription = _prescribed_that_day(scope.day_plan, exercise_uuid)
        planned = (
            prescription is not None
            and _in_trained_version(prescription, scope.trained_version)
        )
        entries = [
            entry
            for entry in scope.logs
            if wger_exercise_ids.get(entry.exercise) == exercise_uuid
        ]
        if planned or entries:
            appearances.append(
                ExerciseAppearance(
                    when=scope.when,
                    prescription=prescription if planned else None,
                    logs=entries,
                    turn=scope.turn,
                )
            )
    return appearances


def _prescribed_that_day(
    day_plan: DayPlan | None, exercise_uuid: UUID
) -> ExercisePrescription | None:
    if day_plan is None:
        return None
    return next(
        (
            candidate
            for candidate in day_plan.exercises
            if candidate.exercise_id == exercise_uuid
        ),
        None,
    )


def _in_trained_version(
    prescription: ExercisePrescription, trained_version: WorkoutVersion | None
) -> bool:
    """O exercício estava no escopo da versão treinada na sessão?

    Sem versão estimada não há indício de treino curto: vale o dia inteiro.
    """
    if trained_version is None:
        return True
    return prescription.version.order <= trained_version.order


def _sets_planned(
    progression_turns: int,
    appearances: Sequence[ExerciseAppearance],
) -> int:
    """Séries planejadas por treino, pela prescrição do dia: cheias na
    progressão, metade na recalibração (a última volta do mesociclo). A
    volta é a da sessão, pela ordem da rotina (T-170) — treino sem série
    também sabe a volta dele, ao contrário da iteração, que faltava."""
    planned = 0
    for _, prescription, _, turn in appearances:
        if prescription is None:
            continue
        planned += turn_and_expected_sets(
            turn, (prescription,), progression_turns
        ).sets
    return planned


def _effort_fields(
    first_prescription: ExercisePrescription,
    appearances: Sequence[ExerciseAppearance],
) -> dict[str, Any]:
    """Os campos de esforço: séries e tempo para segundos; o resto completo.

    Faixa e RIR alvo de cada treino vêm da prescrição do dia dele.
    """
    if first_prescription.unit == Unit.SECONDS:
        total = sum(
            (
                entry.repetitions
                for _, _, entries, _ in appearances
                for entry in entries
                if entry.repetitions is not None
            ),
            Decimal(0),
        )
        return {"total_seconds": _round1(total)}
    reps_per_session = [
        (prescription, _reps_sets(entries)) for _, prescription, entries, _ in appearances
    ]
    first_1rm, last_1rm = _first_and_last_1rm(appearances)
    return {
        "times_at_range_top": _times_at_range_top(reps_per_session),
        "times_below_floor": _times_below_floor(reps_per_session),
        "average_rir": _average_rir(appearances),
        "first_1rm": first_1rm,
        "last_1rm": last_1rm,
        "trend_1rm": _trend(first_1rm, last_1rm),
        "stagnated": _stagnated(reps_per_session),
    }


def _reps_sets(entries: Sequence[WorkoutLog]) -> list[tuple[Decimal, Decimal | None]]:
    """(repetições, RIR) das séries contáveis: em repetições e com a contagem."""
    return [
        (entry.repetitions, entry.rir)
        for entry in entries
        if entry.repetitions is not None and entry.repetitions_unit == _REPETITIONS_UNIT
    ]


#: Séries contáveis de um treino, com a prescrição do dia (None se o treino
#: não era dia de fazer o exercício — as séries existem, o alvo não).
SessionSets = tuple[ExercisePrescription | None, list[tuple[Decimal, Decimal | None]]]


def _times_at_range_top(reps_per_session: Sequence[SessionSets]) -> int:
    """Treinos em que todas as séries bateram o teto do dia, no RIR alvo do dia."""
    counted = 0
    for prescription, sets in reps_per_session:
        if prescription is None or not sets:
            continue
        if all(
            reps >= prescription.range_max and rir is not None and rir <= prescription.target_rir
            for reps, rir in sets
        ):
            counted += 1
    return counted


def _times_below_floor(reps_per_session: Sequence[SessionSets]) -> int:
    """Treinos cuja média de repetições ficou abaixo do piso do dia."""
    return sum(
        1
        for prescription, sets in reps_per_session
        if prescription is not None
        and sets
        and _mean(reps for reps, _ in sets) < prescription.range_min
    )


def _stagnated(reps_per_session: Sequence[SessionSets]) -> bool:
    """A regra da spec: duas ou mais sessões seguidas abaixo do alvo do dia."""
    streak = 0
    for prescription, sets in reps_per_session:
        below = (
            prescription is not None
            and bool(sets)
            and _mean(reps for reps, _ in sets) < prescription.range_min
        )
        streak = streak + 1 if below else 0
    return streak >= 2


def _mean(values: Iterable[Decimal]) -> Decimal:
    decimals = list(values)
    return sum(decimals, Decimal(0)) / len(decimals)


def _average_rir(
    appearances: Sequence[ExerciseAppearance],
) -> Decimal | None:
    rirs = [
        entry.rir
        for _, _, entries, _ in appearances
        for entry in entries
        if entry.rir is not None
    ]
    if not rirs:
        return None
    return _round1(_mean(rirs))


def _first_and_last_1rm(
    appearances: Sequence[ExerciseAppearance],
) -> tuple[Decimal | None, Decimal | None]:
    """O 1RM do primeiro e do último treino em que o exercício teve série.

    Treino sem série — pulado ou de fora da versão treinada — nunca é
    extremo. Com série, vale a regra de ausência do T-071: extremo sem série
    elegível (RIR fundo demais, unidade fora de kg/reps) preserva a ausência
    (``None`` no extremo e tendência ``sem_dado``); um treino intermediário
    com dado válido nunca substitui um extremo.
    """
    with_sets = [entries for _, _, entries, _ in appearances if entries]
    if not with_sets:
        return None, None
    return _best_1rm(with_sets[0]), _best_1rm(with_sets[-1])


def _best_1rm(entries: Sequence[WorkoutLog]) -> Decimal | None:
    """O melhor 1RM estimado da sessão; séries fundas (RIR > 4) ficam fora."""
    estimates = [_epley(entry) for entry in entries]
    valid = [value for value in estimates if value is not None]
    return max(valid) if valid else None


def _epley(entry: WorkoutLog) -> Decimal | None:
    """Epley com repetições feitas + RIR; só logs em kg e repetições."""
    if (
        entry.weight is None
        or entry.weight_unit != _KG_UNIT
        or entry.repetitions is None
        or entry.repetitions_unit != _REPETITIONS_UNIT
        or entry.rir is None
        or entry.rir > _MAX_RIR_FOR_1RM
    ):
        return None
    effective = entry.repetitions + entry.rir
    return _round1(entry.weight * (1 + effective / _EPLEY_DENOMINATOR))


def _trend(first: Decimal | None, last: Decimal | None) -> Trend:
    if first is None or last is None:
        return "sem_dado"
    if last > first:
        return "subindo"
    if last < first:
        return "caindo"
    return "estavel"


def _round1(value: Decimal) -> Decimal:
    return value.quantize(_TENTH, rounding=ROUND_HALF_UP)


# --- lados e alternativas (T-123) --------------------------------------------------


def _alternatives_by_uuid(
    uses: Sequence[AlternativeUse],
    catalog: Catalog,
    wger_exercise_ids: Mapping[int, UUID],
) -> dict[UUID, tuple[AlternativeDone, ...]]:
    """Os usos de alternativa agrupados pelo exercício do plano (UUID)."""
    grouped: dict[int, list[AlternativeUse]] = {}
    order: list[int] = []
    for use in uses:
        if use.planned_exercise not in grouped:
            order.append(use.planned_exercise)
        grouped.setdefault(use.planned_exercise, []).append(use)
    by_uuid: dict[UUID, tuple[AlternativeDone, ...]] = {}
    for planned in order:
        uuid = wger_exercise_ids.get(planned)
        if uuid is not None:
            by_uuid[uuid] = _alternative_done(grouped[planned], catalog, wger_exercise_ids)
    return by_uuid


def _alternative_done(
    uses: Sequence[AlternativeUse],
    catalog: Catalog,
    wger_exercise_ids: Mapping[int, UUID],
) -> tuple[AlternativeDone, ...]:
    """Uma linha por exercício usado, na ordem da primeira troca, com quantos
    treinos distintos o usaram (as duas entradas de lado de um mesmo treino
    contam um treino só)."""
    sessions_by_used: dict[int, list[UUID]] = {}
    order: list[int] = []
    for use in uses:
        if use.used_exercise not in sessions_by_used:
            order.append(use.used_exercise)
            sessions_by_used[use.used_exercise] = []
        if use.session not in sessions_by_used[use.used_exercise]:
            sessions_by_used[use.used_exercise].append(use.session)
    return tuple(
        AlternativeDone(
            name=_used_name(used, catalog, wger_exercise_ids),
            workouts=len(sessions_by_used[used]),
        )
        for used in order
    )


def _used_name(used: int, catalog: Catalog, wger_exercise_ids: Mapping[int, UUID]) -> str:
    """O nome do exercício usado; fora do catálogo, «outro exercício»."""
    uuid = wger_exercise_ids.get(used)
    if uuid is None:
        return "outro exercício"
    try:
        return catalog.get(uuid).name
    except KeyError:
        return "outro exercício"


# --- fora do plano ---------------------------------------------------------------


def _off_plan_exercises(
    plan: MesocyclePlan,
    linked_logs: Sequence[WorkoutLog],
    catalog: Catalog,
    wger_exercise_ids: Mapping[int, UUID],
) -> tuple[OffPlanExercise, ...]:
    in_plan = {
        prescription.exercise_id
        for day_plan in plan.days
        for prescription in day_plan.exercises
    }
    sets_by_key: dict[UUID | None, int] = {}
    order: list[UUID | None] = []
    for entry in linked_logs:
        key = wger_exercise_ids.get(entry.exercise)
        if key in in_plan:
            continue
        if key not in sets_by_key:
            order.append(key)
            sets_by_key[key] = 0
        sets_by_key[key] += 1
    return tuple(
        OffPlanExercise(name=_off_plan_name(key, catalog), sets=sets_by_key[key])
        for key in order
    )


def _off_plan_name(key: UUID | None, catalog: Catalog) -> str:
    if key is None:
        return "exercício fora do catálogo"
    try:
        return catalog.get(key).name
    except KeyError:
        return "exercício fora do catálogo"
