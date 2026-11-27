"""``SqlPlanStore.get_profile`` contra o Postgres de verdade (T-090, ``@pytest.mark.docker``).

O vizinho ``test_db_flow.py`` prova o fluxo gerar → aprovar inteiro; aqui é só a
leitura do snapshot do perfil que o «mostrar» usa (T-087), no caminho de produção
da tabela ``athlete_profile`` — nos demais testes ela só aparece pelo dublê.
Sem Docker, pula com motivo, como os vizinhos.
"""

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from coach.db.session import build_session_factory
from coach.plans.store import SqlPlanStore

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _postgres_image_from_compose() -> str:
    compose = yaml.safe_load((_REPO_ROOT / "compose.yaml").read_text(encoding="utf-8"))
    image = compose["services"]["db"]["image"]
    assert isinstance(image, str) and image, "services.db.image ausente no compose.yaml"
    return image


@pytest.fixture(scope="module")
def session_factory() -> Iterator[sessionmaker[Session]]:
    """Postgres igual ao da stack, com o schema ``coach`` migrado até o head."""
    container = PostgresContainer(_postgres_image_from_compose(), driver="psycopg")
    container.start()
    try:
        url = container.get_connection_url()
        engine = create_engine(url)
        with engine.begin() as connection:
            connection.execute(text("CREATE SCHEMA IF NOT EXISTS coach"))
        engine.dispose()
        config = Config(str(_REPO_ROOT / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", url)
        command.upgrade(config, "head")
        yield build_session_factory(create_engine(url))
    finally:
        container.stop()


@pytest.mark.docker
def test_sql_store_reads_back_the_saved_profile(
    session_factory: sessionmaker[Session],
) -> None:
    """T-090: o perfil salvo volta igual pelo ``get_profile``; id sem linha volta ``None``."""
    store = SqlPlanStore(session_factory)
    snapshot = {"idade": 41, "altura_cm": 183, "experiencia": "intermediario"}

    profile_id = store.save_profile("hash-de-teste", snapshot)

    assert store.get_profile(profile_id) == snapshot
    assert store.get_profile(uuid4()) is None
