"""``coach plano aprovar`` (T-026): a versão proposta vira rotina nova no wger.

Máquina de estados da versão: só ``proposto`` é aprovado. A aprovação, nesta
ordem: resolve UUID → id local de cada exercício e de cada alternativa (falta um,
para antes de escrever); confere o período da rotina vigente (T-190, spec › «Modelo de
dados», rev. 50: o início novo dentro dela antecipa o fim dela para a véspera; o início
no dia em que ela começa, ou antes, para antes de escrever); monta o rascunho do
mapeamento (T-024) com o catálogo, e o mapeador recusar o rascunho também para antes de
escrever; ``begin_write`` grava o snapshot da rotina vigente; dentro dessa sessão, o fim
dela é antecipado (se preciso), única edição permitida na rotina anterior; o rascunho é
criado todo pelo gateway (T-025) com a rotina nomeada ``[rascunho] Mesociclo <n>``; só depois do
último nó a rotina é renomeada para o nome final, a versão vira ``ativo`` e a
anterior, ``encerrado``. Falha no meio: versão ``falhou`` com o motivo, a
rotina parcial fica com ``[rascunho]`` no nome — nunca é apagada. A falha antes do
POST da rotina nova relata que nenhuma rotina nova foi criada. A antecipação que falha
sem resposta conclusiva não é repetida: a rotina anterior é lida para relatar se o fim
mudou, ou que não deu para confirmar; a data para voltar é o fim gravado no snapshot.
"""

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Literal, cast
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from coach.catalog import Catalog
from coach.mapping.draft import RoutineDraft
from coach.mapping.mapper import to_draft
from coach.plans.store import PlanError as PlanError
from coach.plans.store import PlanStore, PlanVersionInfo, VersionNotFound
from coach.profile.model import AthleteProfile
from coach.wger.client import WgerClient, WriteSession
from coach.wger.errors import WgerWriteRefused
from coach.wger.models import (
    ConfigKind,
    DayCreate,
    IterationConfigCreate,
    Routine,
    RoutineCreate,
    RoutineUpdate,
    SlotCreate,
    SlotEntryCreate,
)
from coach.wger.models import (
    EntryType as WgerEntryType,
)

_TIMEZONE = ZoneInfo("America/Sao_Paulo")

_DRAFT_PREFIX = "[rascunho]"
_DRAFT_PREFIXES = (_DRAFT_PREFIX, "[descartado]")

_EndState = Literal["unchanged", "moved", "unknown"]


class ApprovalFailed(Exception):
    """A aprovação falhou no meio; a versão virou ``falhou``.

    A rotina parcial, se chegou a ser criada, fica no wger com ``[rascunho]`` no nome;
    nada é apagado. Se o fim da rotina anterior foi (ou pode ter sido) antecipado, a
    mensagem diz para quando e para qual data voltar, a do snapshot. Se o banco também
    falhou ao gravar ``falhou``, a mensagem mantém esse relato e diz que o estado da
    versão ficou sem confirmação.
    """


@dataclass(frozen=True)
class EndedEarly:
    """A rotina vigente que passou a terminar na véspera do início do mesociclo novo."""

    routine_id: int
    name: str
    end: date
    previous_end: date


@dataclass(frozen=True)
class ApproveResult:
    """O desfecho de uma aprovação que deu certo."""

    routine_id: int
    number: int
    start: date
    end: date
    ended_early: EndedEarly | None = None


def approve_plan(
    version_id: UUID,
    *,
    wger: WgerClient,
    store: PlanStore,
    catalog: Catalog,
    start: date | None = None,
    today: date | None = None,
) -> ApproveResult:
    """Aprova a versão ``proposto`` e cria a rotina nova no wger.

    ``catalog`` é obrigatório e só por nome: o mapeador o usa para marcar os exercícios
    alternados e para nomear as alternativas. ``start`` é a data de início (padrão: amanhã
    em ``America/Sao_Paulo``); ``today`` é injetável para os testes.
    """
    with store.lock():
        return _approve_locked(
            version_id, wger=wger, store=store, catalog=catalog, start=start, today=today
        )


def _approve_locked(
    version_id: UUID,
    *,
    wger: WgerClient,
    store: PlanStore,
    catalog: Catalog,
    start: date | None,
    today: date | None,
) -> ApproveResult:
    version = _proposed_version(version_id, store)
    assert version.plan is not None, "versão proposta sem plano: bug do gerar"
    start_date = start if start is not None else ((today or _today()) + timedelta(days=1))

    exercise_ids = wger.exercise_ids_by_uuid()
    missing = sorted(
        {
            str(exercise.exercise_id)
            for day in version.plan.days
            for exercise in day.exercises
            if exercise.exercise_id not in exercise_ids
        }
    )
    if missing:
        raise PlanError(
            "exercício sem id local no catálogo deste wger: "
            + ", ".join(missing)
            + ". Confira o catálogo do wger antes de aprovar."
        )
    missing_alternatives = sorted(
        {
            str(alternative)
            for day in version.plan.days
            for exercise in day.exercises
            for alternative in exercise.alternatives
            if alternative not in exercise_ids
        }
    )
    if missing_alternatives:
        raise PlanError(
            "alternativa sem id local no catálogo deste wger: "
            + ", ".join(missing_alternatives)
            + ". Confira o catálogo do wger antes de aprovar."
        )

    active = store.active_version()
    previous = _previous_routine(wger, active)
    ended_early: EndedEarly | None = None
    if previous is not None and start_date <= previous.end:
        if start_date <= previous.start:
            available_from = previous.start + timedelta(days=1)
            raise PlanError(
                f"O início {start_date:%d/%m/%Y} cairia antes da rotina vigente começar "
                f"(ou no dia em que ela começa), e ela ficaria sem nenhum dia: "
                f"«{previous.name}» começa em {previous.start:%d/%m/%Y}. Comece o "
                f"mesociclo novo a partir de {available_from:%d/%m/%Y} "
                "(use --inicio AAAA-MM-DD)."
            )
        ended_early = EndedEarly(
            routine_id=previous.id,
            name=previous.name,
            end=start_date - timedelta(days=1),
            previous_end=previous.end,
        )
    previous_id = previous.id if previous is not None else None

    number = store.count_versions_with_routine() + 1
    try:
        draft = to_draft(
            version.plan,
            exercise_ids,
            start_date,
            number=number,
            catalog=catalog,
            workouts_per_week=_workouts_per_week(store, version),
        )
    except ValueError as error:
        raise PlanError(f"não consegui montar a rotina: {error}") from error
    draft_name = f"{_DRAFT_PREFIX} Mesociclo {number}"
    session = wger.begin_write(
        f"mesociclo {number} aprovado (versão {version_id})",
        [] if previous_id is None else [previous_id],
        plan_version_id=version_id,
    )
    if (
        ended_early is not None
        and (saved := session.snapshot_period(ended_early.routine_id)) is not None
    ):
        ended_early = replace(ended_early, previous_end=saved[1])
    routine_id: int | None = None
    renamed = False
    end_state: _EndState = "unchanged"
    draft_started = False
    try:
        if ended_early is not None:
            try:
                session.end_routine_early(ended_early.routine_id, ended_early.end)
            except WgerWriteRefused:
                raise
            except Exception:
                end_state = _end_after_failure(wger, ended_early)
                raise
            end_state = "moved"
        draft_started = True
        routine_id = _create_draft(session, draft, draft_name)
        session.update_routine(routine_id, RoutineUpdate(name=draft.name))
        renamed = True
        store.activate(
            version_id,
            wger_routine_id=routine_id,
            close_version_id=active.id if active is not None else None,
        )
    except Exception as error:
        revert_error: Exception | None = None
        if renamed and routine_id is not None:
            try:
                session.update_routine(routine_id, RoutineUpdate(name=draft_name))
                renamed = False
            except Exception as revert_exc:
                revert_error = revert_exc
        session.close()
        reason = _failure_reason(error, routine_id, revert_error)
        status = _mark_failed(store, version_id, reason)
        if draft_started:
            message = _failure_message(reason, draft.name, routine_id, renamed, status)
        else:
            message = (
                f"A aprovação falhou antes de criar a rotina nova ({reason}); nenhuma rotina "
                f"nova foi criada no wger. {status}"
            )
        if ended_early is not None and end_state == "moved":
            message += " " + _ended_early_note(ended_early)
        elif ended_early is not None and end_state == "unknown":
            message += " " + _unconfirmed_end_note(ended_early)
        raise ApprovalFailed(message) from error
    session.close()
    return ApproveResult(
        routine_id=routine_id,
        number=number,
        start=draft.start,
        end=draft.end,
        ended_early=ended_early,
    )


def _previous_routine(
    wger: WgerClient, active: PlanVersionInfo | None
) -> Routine | None:
    """A rotina vigente no wger, mesmo que ainda não tenha vínculo no Coach."""
    routines = [
        routine
        for routine in wger.list_routines()
        if not routine.is_template and not routine.name.startswith(_DRAFT_PREFIXES)
    ]
    active_id = active.wger_routine_id if active is not None else None
    if active_id is not None and all(routine.id != active_id for routine in routines):
        routines.append(wger.get_routine(active_id))
    if not routines:
        return None
    return max(routines, key=lambda r: (r.end, r.start, r.id))


def _end_after_failure(wger: WgerClient, ended_early: EndedEarly) -> _EndState:
    """Lê a rotina anterior depois de uma antecipação que falhou, sem repetir o PATCH.

    A resposta pode ter se perdido com a mudança já aplicada no wger: o fim lido diz se
    ela valeu. Se a leitura também falha, o estado fica desconhecido.
    """
    try:
        routine = wger.get_routine(ended_early.routine_id)
    except Exception:
        return "unknown"
    return "moved" if routine.end == ended_early.end else "unchanged"


def _failure_reason(
    error: Exception, routine_id: int | None, revert_error: Exception | None
) -> str:
    reason = f"{type(error).__name__}: {error}"
    if revert_error is not None:
        reason += (
            f" (repor {_DRAFT_PREFIX} na rotina {routine_id} também falhou: "
            f"{type(revert_error).__name__}: {revert_error})"
        )
    return reason


def _mark_failed(store: PlanStore, version_id: UUID, reason: str) -> str:
    """Grava a versão como ``falhou`` e diz o estado dela no relato.

    Se o banco também falha, o relato não se perde: o estado da versão é que fica
    sem confirmação, e a frase diz isso em vez de afirmar a marcação.
    """
    try:
        store.mark_failed(version_id, reason)
    except Exception as error:
        return (
            f"Também não consegui marcar a versão {version_id} como «falhou» no banco "
            f"({error}): o estado dela ficou sem confirmação; confira-o antes de aprovar "
            "de novo."
        )
    return f"A versão {version_id} foi marcada como «falhou»."


def _failure_message(
    reason: str,
    final_name: str,
    routine_id: int | None,
    renamed: bool,
    status: str,
) -> str:
    if renamed:
        return (
            f"A aprovação falhou ao ativar no banco ({reason}) e não foi possível "
            f"repor o prefixo «{_DRAFT_PREFIX}» no wger: a rotina {routine_id} ficou "
            f"com o nome «{final_name}» e não foi apagada — renomeie-a manualmente "
            f"conforme docs/OPERACAO.md. {status}"
        )
    return (
        f"A aprovação falhou no meio ({reason}). A rotina parcial ficou no wger "
        f"com o nome começando por «{_DRAFT_PREFIX}» e não foi apagada — veja o que "
        f"fazer em docs/OPERACAO.md. {status}"
    )


def _ended_early_note(ended_early: EndedEarly) -> str:
    """O que a falha deixou na rotina anterior, e como voltar."""
    return (
        f"O fim da rotina anterior «{ended_early.name}» já tinha sido antecipado para "
        f"{ended_early.end:%d/%m/%Y}; para desfazer, volte o fim dela para "
        f"{ended_early.previous_end:%d/%m/%Y} na tela do wger (o snapshot gravado antes da "
        "aprovação guarda a rotina como era)."
    )


def _unconfirmed_end_note(ended_early: EndedEarly) -> str:
    """A antecipação ficou sem resposta e sem leitura: como conferir, e como voltar."""
    return (
        f"Não deu para confirmar se o fim da rotina anterior «{ended_early.name}» foi "
        f"antecipado para {ended_early.end:%d/%m/%Y}: o wger não respondeu nem à antecipação "
        "nem à leitura que a conferiria. Confira o fim dela na tela do wger; se estiver em "
        f"{ended_early.end:%d/%m/%Y}, volte-o para {ended_early.previous_end:%d/%m/%Y} (o "
        "snapshot gravado antes da aprovação guarda a rotina como era)."
    )


def _proposed_version(version_id: UUID, store: PlanStore) -> PlanVersionInfo:
    """A versão pedida, se existe e ainda está «proposto»."""
    try:
        version = store.get_version(version_id)
    except VersionNotFound as error:
        raise PlanError(
            f"A versão {version_id} não existe; veja o id impresso por «coach plano gerar»."
        ) from error
    if version.status == "ativo":
        raise PlanError(
            f"A versão {version_id} já está «ativo»: cada versão é aprovada uma vez "
            "só. Gere uma proposta nova com «coach plano gerar»."
        )
    if version.status != "proposto":
        raise PlanError(
            f"A versão {version_id} está «{version.status}»; só versão «proposto» "
            "é aprovada."
        )
    return version


def _create_draft(session: WriteSession, draft: RoutineDraft, draft_name: str) -> int:
    """Percorre o rascunho criando tudo; devolve o id da rotina nova.

    A rotina nasce com o nome provisório ``[rascunho] Mesociclo <n>`` — o nome
    final (com a data) só entra depois do último nó.
    """
    routine = session.create_routine(
        RoutineCreate.model_validate(draft.payload() | {"name": draft_name})
    )
    for day in draft.days:
        created_day = session.create_day(
            DayCreate(
                routine=routine.id,
                order=day.order,
                name=day.name,
                description=day.description,
            )
        )
        for slot in day.slots:
            created_slot = session.create_slot(
                SlotCreate(day=created_day.id, order=slot.order, comment=slot.comment)
            )
            for entry in slot.entries:
                created_entry = session.create_slot_entry(
                    SlotEntryCreate(
                        slot=created_slot.id,
                        exercise=entry.exercise,
                        order=entry.order,
                        type=cast(WgerEntryType, str(entry.type)),
                        repetition_unit=int(entry.repetition_unit),
                        comment=entry.comment,
                    )
                )
                for config in entry.configs:
                    session.create_config(
                        ConfigKind(config.kind.value),
                        IterationConfigCreate.model_validate(config.payload(created_entry.id)),
                    )
    return routine.id


def _workouts_per_week(store: PlanStore, version: PlanVersionInfo) -> int | None:
    """Os treinos por semana do perfil guardado da versão: estimam o fim da rotina (T-171).

    Perfil que não existe mais ou não valida: ``None``, e o mapeador usa uma volta por semana.
    """
    data = store.get_profile(version.athlete_profile_id)
    if data is None:
        return None
    try:
        return AthleteProfile.model_validate(data).treinos_por_semana
    except ValidationError:
        return None


def _today() -> date:
    return datetime.now(_TIMEZONE).date()
