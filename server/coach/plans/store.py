"""Persistência do caso de uso do plano nas tabelas do Coach (T-020).

:class:`PlanStore` é o protocolo: os testes usam um falso em memória e a
produção usa :class:`SqlPlanStore`, que grava em ``coach.athlete_profile``,
``coach.plan_version`` e ``coach.llm_call``. O snapshot da rotina segue pelo
repositório do gateway (:mod:`coach.wger.snapshots`), que é dono da tabela
``coach.routine_snapshot``.

Nada aqui apaga linha nenhuma: status muda por UPDATE e o histórico de versões,
chamadas e perfis é só acrecentar (spec › «Schema próprio do Coach»).
"""

from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from coach.db.models import AthleteProfile as AthleteProfileRow
from coach.db.models import LlmCall, PlanVersion
from coach.db.models import PlanVersion as PlanVersionRow
from coach.domain.plan import MesocyclePlan
from coach.llm.records import LlmCallRecord

#: Chave fixa do lock consultivo do Postgres que serializa aprovar e rejeitar.
_ADVISORY_LOCK_KEY = 0x434F4143485F504C


class PlanError(Exception):
    """A operação do plano foi recusada antes de qualquer escrita."""


class VersionNotFound(LookupError):
    """A versão de plano pedida não existe no banco."""


@dataclass(frozen=True)
class PlanVersionInfo:
    """O que o caso de uso precisa de uma linha de ``plan_version``."""

    id: UUID
    status: str
    plan: MesocyclePlan | None
    justification: str | None
    wger_routine_id: int | None
    llm_alias: str
    llm_model: str
    prompt_version: str
    attempts: int
    reason: str | None
    athlete_profile_id: UUID
    """O snapshot de perfil com que a versão foi gerada (lido pelo «mostrar», T-087)."""


class PlanStore(Protocol):
    """Contrato de persistência do caso de uso do plano."""

    def lock(self) -> AbstractContextManager[None]: ...

    def save_profile(self, yaml_sha256: str, data: dict[str, Any]) -> UUID: ...

    def create_version(
        self,
        *,
        status: str,
        plan: MesocyclePlan | None,
        justification: str | None,
        llm_alias: str,
        llm_model: str,
        prompt_version: str,
        attempts: int,
        reason: str | None,
        athlete_profile_id: UUID,
    ) -> UUID: ...

    def save_calls(
        self, plan_version_id: UUID, records: Sequence[LlmCallRecord]
    ) -> None: ...

    def get_version(self, version_id: UUID) -> PlanVersionInfo: ...

    def get_profile(self, profile_id: UUID) -> dict[str, Any] | None: ...

    def active_version(self) -> PlanVersionInfo | None: ...

    def count_versions_with_routine(self) -> int: ...

    def activate(
        self,
        version_id: UUID,
        *,
        wger_routine_id: int,
        close_version_id: UUID | None = None,
    ) -> None: ...

    def mark_failed(self, version_id: UUID, reason: str) -> None: ...

    def reject(self, version_id: UUID, reason: str) -> None: ...


class SqlPlanStore:
    """PlanStore sobre o Postgres do Coach (schema ``coach``, migrações do T-020).

    Cada método abre a própria transação; ``activate`` muda a versão nova e a
    anterior numa só, para não ficar duas versões ativas.
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    @contextmanager
    def lock(self) -> Iterator[None]:
        """Serializa aprovar e rejeitar com ``pg_try_advisory_lock`` no Postgres.

        O lock é da conexão física. Se a liberação (``pg_advisory_unlock`` ou o commit)
        falha, a conexão é invalidada para não voltar ao pool ainda com o lock; o Postgres
        o solta quando ela fecha. Erro de limpeza (liberação, invalidação, fechamento)
        nunca substitui o erro que sobe de dentro, que é o ``ApprovalFailed`` com o relato
        e o caminho de volta. Sem erro de dentro, a falha da liberação sobe.
        """
        session = self._session_factory()
        try:
            acquired = bool(
                session.execute(
                    text("SELECT pg_try_advisory_lock(:key)"),
                    {"key": _ADVISORY_LOCK_KEY},
                ).scalar_one()
            )
        except BaseException:
            _close_quietly(session)
            raise
        if not acquired:
            _close_quietly(session)
            raise PlanError(
                "Já existe uma aprovação ou rejeição de plano em andamento; "
                "aguarde ela terminar antes de tentar de novo."
            )
        inside_error: BaseException | None = None
        try:
            yield
        except BaseException as error:
            inside_error = error
            raise
        finally:
            cleanup_error = _release(session)
            if cleanup_error is not None and inside_error is None:
                raise cleanup_error

    def save_profile(self, yaml_sha256: str, data: dict[str, Any]) -> UUID:
        row = AthleteProfileRow(yaml_sha256=yaml_sha256, data=data)
        with self._session_factory.begin() as session:
            session.add(row)
            session.flush()
            return row.id

    def create_version(
        self,
        *,
        status: str,
        plan: MesocyclePlan | None,
        justification: str | None,
        llm_alias: str,
        llm_model: str,
        prompt_version: str,
        attempts: int,
        reason: str | None,
        athlete_profile_id: UUID,
    ) -> UUID:
        row = PlanVersionRow(
            status=status,
            plan=plan.model_dump(mode="json") if plan is not None else None,
            justification=justification,
            llm_alias=llm_alias,
            llm_model=llm_model,
            prompt_version=prompt_version,
            attempts=attempts,
            reason=reason,
            athlete_profile_id=athlete_profile_id,
        )
        with self._session_factory.begin() as session:
            session.add(row)
            session.flush()
            return row.id

    def save_calls(
        self, plan_version_id: UUID, records: Sequence[LlmCallRecord]
    ) -> None:
        rows = [_call_row(record, plan_version_id) for record in records]
        with self._session_factory.begin() as session:
            session.add_all(rows)

    def get_version(self, version_id: UUID) -> PlanVersionInfo:
        with self._session_factory() as session:
            row = session.get(PlanVersionRow, version_id)
            if row is None:
                raise VersionNotFound(f"versão {version_id} não existe")
            return _info(row)

    def get_profile(self, profile_id: UUID) -> dict[str, Any] | None:
        """O snapshot do perfil guardado em ``athlete_profile``; ``None`` sem linha."""
        with self._session_factory() as session:
            row = session.get(AthleteProfileRow, profile_id)
            return None if row is None else dict(row.data)

    def active_version(self) -> PlanVersionInfo | None:
        with self._session_factory() as session:
            row = session.execute(
                select(PlanVersionRow)
                .where(PlanVersionRow.status == "ativo")
                .order_by(PlanVersionRow.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            return None if row is None else _info(row)

    def count_versions_with_routine(self) -> int:
        with self._session_factory() as session:
            return int(
                session.execute(
                    select(func.count())
                    .select_from(PlanVersionRow)
                    .where(PlanVersionRow.wger_routine_id.is_not(None))
                ).scalar_one()
            )

    def activate(
        self,
        version_id: UUID,
        *,
        wger_routine_id: int,
        close_version_id: UUID | None = None,
    ) -> None:
        with self._session_factory.begin() as session:
            activated_id = session.execute(
                update(PlanVersionRow)
                .where(
                    PlanVersionRow.id == version_id,
                    PlanVersionRow.status == "proposto",
                )
                .values(status="ativo", wger_routine_id=wger_routine_id)
                .returning(PlanVersionRow.id)
            ).scalar_one_or_none()
            if activated_id is None:
                raise PlanError(
                    f"A versão {version_id} não está mais «proposto» para ativar."
                )
            if close_version_id is not None:
                session.execute(
                    update(PlanVersionRow)
                    .where(PlanVersionRow.id == close_version_id)
                    .values(status="encerrado")
                )

    def mark_failed(self, version_id: UUID, reason: str) -> None:
        with self._session_factory.begin() as session:
            session.execute(
                update(PlanVersionRow)
                .where(PlanVersionRow.id == version_id)
                .values(status="falhou", reason=reason)
            )

    def reject(self, version_id: UUID, reason: str) -> None:
        with self._session_factory.begin() as session:
            rejected_id = session.execute(
                update(PlanVersionRow)
                .where(
                    PlanVersionRow.id == version_id,
                    PlanVersionRow.status == "proposto",
                )
                .values(status="rejeitado", reason=reason)
                .returning(PlanVersionRow.id)
            ).scalar_one_or_none()
            if rejected_id is None:
                raise PlanError(
                    f"A versão {version_id} não está mais «proposto» para rejeitar."
                )


def _info(row: PlanVersion) -> PlanVersionInfo:
    plan = MesocyclePlan.model_validate(row.plan) if row.plan is not None else None
    return PlanVersionInfo(
        id=row.id,
        status=row.status,
        plan=plan,
        justification=row.justification,
        wger_routine_id=row.wger_routine_id,
        llm_alias=row.llm_alias,
        llm_model=row.llm_model,
        prompt_version=row.prompt_version,
        attempts=row.attempts,
        reason=row.reason,
        athlete_profile_id=row.athlete_profile_id,
    )


def _call_row(record: LlmCallRecord, plan_version_id: UUID) -> LlmCall:
    return LlmCall(
        task_alias=record.alias,
        model=record.model or "",
        input_tokens=record.tokens_input,
        output_tokens=record.tokens_output,
        latency_ms=round(record.latency_s * 1000),
        estimated_cost_usd=(
            Decimal(str(record.cost_usd)) if record.cost_usd is not None else Decimal("0")
        ),
        ok=record.ok,
        error=record.error,
        plan_version_id=plan_version_id,
    )


def _release(session: Session) -> Exception | None:
    """Solta o advisory lock e fecha a sessão; devolve o primeiro erro, sem levantar.

    Com a liberação falhando, a conexão ainda pode deter o lock: ``invalidate`` a descarta
    em vez de devolvê-la ao pool.
    """
    first_error: Exception | None = None
    try:
        session.execute(
            text("SELECT pg_advisory_unlock(:key)"),
            {"key": _ADVISORY_LOCK_KEY},
        )
        session.commit()
    except Exception as error:
        first_error = error
        # O erro da liberação é o que conta; se nem invalidar dá, a conexão já está perdida.
        with suppress(Exception):
            session.invalidate()
    try:
        session.close()
    except Exception as error:
        if first_error is None:
            first_error = error
    return first_error


def _close_quietly(session: Session) -> None:
    """Fecha a sessão sem trocar o erro que já está subindo pelo do fechamento."""
    with suppress(Exception):
        session.close()
