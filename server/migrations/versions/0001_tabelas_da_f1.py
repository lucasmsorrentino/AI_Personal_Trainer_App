"""Tabelas da F1 do Coach no schema coach

Revision ID: 0001_tabelas_f1
Revises:
Create Date: 2026-11-08

Cria ``athlete_profile``, ``plan_version``, ``routine_snapshot`` e ``llm_call``
(só cria; sem DELETE e sem ON DELETE CASCADE — histórico não se apaga). O
schema ``coach`` em si vem da inicialização do Postgres da stack (T-004);
sem ele, o ``env.py`` já recusou com mensagem clara antes de chegar aqui.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_tabelas_f1"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATUS_CHECK = "status IN ('proposto', 'ativo', 'encerrado', 'rejeitado', 'falhou')"


def upgrade() -> None:
    op.create_table(
        "athlete_profile",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("yaml_sha256", sa.String(length=64), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_athlete_profile"),
        schema="coach",
    )
    op.create_table(
        "plan_version",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("plan", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column("wger_routine_id", sa.Integer(), nullable=True),
        sa.Column("llm_alias", sa.String(length=100), nullable=False),
        sa.Column("llm_model", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=50), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("athlete_profile_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(_STATUS_CHECK, name="ck_plan_version_status"),
        sa.ForeignKeyConstraint(
            ["athlete_profile_id"],
            ["coach.athlete_profile.id"],
            name="fk_plan_version_athlete_profile",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_plan_version"),
        schema="coach",
    )
    op.create_index(
        "ix_plan_version_athlete_profile_id",
        "plan_version",
        ["athlete_profile_id"],
        unique=False,
        schema="coach",
    )
    op.create_table(
        "routine_snapshot",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("wger_routine_id", sa.Integer(), nullable=True),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("plan_version_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["plan_version_id"],
            ["coach.plan_version.id"],
            name="fk_routine_snapshot_plan_version",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_routine_snapshot"),
        schema="coach",
    )
    op.create_index(
        "ix_routine_snapshot_plan_version_id",
        "routine_snapshot",
        ["plan_version_id"],
        unique=False,
        schema="coach",
    )
    op.create_table(
        "llm_call",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("task_alias", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("plan_version_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["plan_version_id"],
            ["coach.plan_version.id"],
            name="fk_llm_call_plan_version",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_llm_call"),
        schema="coach",
    )
    op.create_index(
        "ix_llm_call_plan_version_id",
        "llm_call",
        ["plan_version_id"],
        unique=False,
        schema="coach",
    )


def downgrade() -> None:
    op.drop_table("llm_call", schema="coach")
    op.drop_table("routine_snapshot", schema="coach")
    op.drop_table("plan_version", schema="coach")
    op.drop_table("athlete_profile", schema="coach")
