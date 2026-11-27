"""Infra dos testes de banco: Postgres de verdade em container, igual ao da stack.

A imagem vem do ``compose.yaml`` — mesma versão da stack do T-004 — e o schema
``coach`` é criado no banco como o init do Postgres cria na stack
(``deploy/postgres/01-init-schemas.sh``).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from testcontainers.community.postgres import PostgresContainer

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ALEMBIC_INI = _REPO_ROOT / "alembic.ini"


def _postgres_image_from_compose() -> str:
    """Lê ``services.db.image`` do compose: o teste sempre segue a versão da stack."""
    compose = yaml.safe_load((_REPO_ROOT / "compose.yaml").read_text(encoding="utf-8"))
    image = compose["services"]["db"]["image"]
    assert isinstance(image, str) and image, "services.db.image ausente no compose.yaml"
    return image


class CoachTestDatabase:
    """Fachada para o banco do teste: roda o Alembic e inspeciona o catálogo."""

    def __init__(self, url: str) -> None:
        self.url = url

    def _alembic_config(self) -> Config:
        config = Config(str(_ALEMBIC_INI))
        config.set_main_option("sqlalchemy.url", self.url)
        return config

    def upgrade_head(self) -> None:
        """Aplica ``alembic upgrade head``."""
        command.upgrade(self._alembic_config(), "head")

    def downgrade_base(self) -> None:
        """Volta a ``alembic downgrade base``."""
        command.downgrade(self._alembic_config(), "base")

    def tables_in_schema(self, schema: str = "coach") -> set[str]:
        """Nomes de tabela que existem no schema, pelo ``information_schema``."""
        engine = create_engine(self.url)
        try:
            with engine.begin() as connection:
                rows = connection.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = :schema"
                    ),
                    {"schema": schema},
                ).scalars()
                return set(rows)
        finally:
            engine.dispose()


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """URL de um Postgres igual ao da stack, com o schema ``coach`` criado."""
    container = PostgresContainer(_postgres_image_from_compose(), driver="psycopg")
    container.start()
    try:
        url = container.get_connection_url()
        engine = create_engine(url)
        with engine.begin() as connection:
            connection.execute(text("CREATE SCHEMA IF NOT EXISTS coach"))
        engine.dispose()
        yield url
    finally:
        container.stop()


@pytest.fixture(scope="session")
def bare_database_url() -> Iterator[str]:
    """URL de um Postgres igual ao da stack, SEM o schema ``coach``."""
    container = PostgresContainer(_postgres_image_from_compose(), driver="psycopg")
    container.start()
    try:
        yield container.get_connection_url()
    finally:
        container.stop()


@pytest.fixture
def database(database_url: str) -> CoachTestDatabase:
    """Banco de teste com o schema ``coach``, pronto para migrar."""
    return CoachTestDatabase(database_url)


@pytest.fixture
def bare_database(bare_database_url: str) -> CoachTestDatabase:
    """Banco de teste sem o schema ``coach``: a migração tem que recusar."""
    return CoachTestDatabase(bare_database_url)
