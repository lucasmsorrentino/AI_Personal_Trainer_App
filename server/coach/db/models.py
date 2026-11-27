"""Tabelas do Coach no schema ``coach`` do Postgres (F1).

Especificação: ``docs/spec.md`` › «Schema próprio do Coach» — só o que o wger
não modela. Nada aqui se apaga: nenhuma FK com ``ondelete`` e nenhum ``DELETE``
(guarda em ``tests/db/test_no_cascade.py``); snapshot e registro de chamadas
são histórico.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

#: Status possíveis de uma versão de plano; o banco recusa qualquer outro.
PLAN_STATUSES: tuple[str, ...] = ("proposto", "ativo", "encerrado", "rejeitado", "falhou")

_STATUS_LIST = ", ".join(f"'{status}'" for status in PLAN_STATUSES)


class Base(DeclarativeBase):
    """Base declarativa com tudo no schema ``coach``."""

    metadata = MetaData(schema="coach")


class AthleteProfile(Base):
    """Perfil do atleta no momento do upload do YAML.

    ``yaml_sha256`` amarra a linha ao YAML que a gerou; ``data`` é o YAML
    interpretado, guardado como JSONB.
    """

    __tablename__ = "athlete_profile"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    yaml_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class PlanVersion(Base):
    """Uma versão do mesociclo, com status e auditoria da geração.

    ``wger_routine_id`` fica nulo até o plano aprovado virar rotina no wger;
    ``reason`` carrega o motivo da rejeição ou da falha; ``attempts`` conta
    quantas tentativas do LLM esta versão consumiu.
    """

    __tablename__ = "plan_version"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUS_LIST})", name="ck_plan_version_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    justification: Mapped[str | None] = mapped_column(Text)
    wger_routine_id: Mapped[int | None] = mapped_column(Integer)
    llm_alias: Mapped[str] = mapped_column(String(100), nullable=False)
    llm_model: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    athlete_profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("coach.athlete_profile.id", name="fk_plan_version_athlete_profile"),
        nullable=False,
        index=True,
    )
    athlete_profile: Mapped[AthleteProfile] = relationship()


class RoutineSnapshot(Base):
    """Cópia JSON da rotina do wger antes de qualquer escrita (o wger não desfaz).

    ``wger_routine_id`` é nulo quando ainda não havia rotina anterior;
    ``plan_version_id`` liga o snapshot à versão que motivou a escrita.
    """

    __tablename__ = "routine_snapshot"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    wger_routine_id: Mapped[int | None] = mapped_column(Integer)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    plan_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("coach.plan_version.id", name="fk_routine_snapshot_plan_version"),
        index=True,
    )
    plan_version: Mapped[PlanVersion | None] = relationship()


class LlmCall(Base):
    """Registro de cada chamada ao LLM: tokens, latência, custo estimado e erros.

    RNF Observabilidade da spec: é daqui que saem custo e erro de cada chamada.
    """

    __tablename__ = "llm_call"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    task_alias: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False)
    output_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    plan_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("coach.plan_version.id", name="fk_llm_call_plan_version"),
        index=True,
    )
    plan_version: Mapped[PlanVersion | None] = relationship()
