"""Ambiente Alembic do Coach: URL de ``COACH_DATABASE_URL``, versões no schema ``coach``.

O schema ``coach`` nasce na inicialização do Postgres da stack (T-004) e
nenhuma migração o cria. Sem ele, o comando falha com mensagem clara, antes de
escrever qualquer coisa — inclusive a tabela de versões, que também mora no
schema ``coach`` porque o usuário do Coach não usa nenhum outro.

Detalhe que custou um debug: a checagem do schema roda DENTRO da transação do
Alembic. Qualquer ``SELECT`` antes do ``context.configure`` abre a transação
implícita da conexão, o Alembic passa a tratá-la como externa (de quem chamou),
não comita, e o rollback no ``close`` apaga a migração inteira em silêncio.
"""

from alembic import context
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from coach.db.models import Base
from coach.settings import Settings

config = context.config

target_metadata = Base.metadata

_SCHEMA_MISSING = (
    "O schema 'coach' não existe neste banco. Ele é criado na primeira "
    "inicialização do Postgres da stack (deploy/postgres/01-init-schemas.sh, "
    "T-004); suba a stack ou crie o schema antes de rodar as migrações."
)


def _database_url() -> str:
    """URL do banco: ``sqlalchemy.url`` do config ganha; senão, ``COACH_DATABASE_URL``."""
    url = (config.get_main_option("sqlalchemy.url") or "").strip()
    if url:
        return url
    from_settings = Settings().database_url
    if not from_settings:
        raise RuntimeError(
            "Sem URL do banco: defina COACH_DATABASE_URL (ou sqlalchemy.url no alembic.ini)."
        )
    return from_settings


def _require_coach_schema(connection: Connection) -> None:
    """Recusa migrar quando o schema ``coach`` não existe, com mensagem clara."""
    exists = connection.execute(
        text("SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'coach')")
    ).scalar()
    if not exists:
        raise RuntimeError(_SCHEMA_MISSING)


def run_migrations_offline() -> None:
    """Emite SQL sem conectar; a checagem do schema não se aplica aqui."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        include_schemas=True,
        version_table_schema="coach",
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Conecta e roda as migrações, conferindo o schema na própria transação."""
    engine = create_engine(_database_url())
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            version_table_schema="coach",
            compare_type=True,
        )

        with context.begin_transaction():
            _require_coach_schema(connection)
            context.run_migrations()

    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
