"""Infra dos testes do gateway do wger.

Unitários: respx no lugar da rede, com as respostas reais gravadas pelo T-008 em
``tests/fixtures/wger/``; login e refresh são sintéticos (as fixtures nunca
guardam token). O repositório de snapshot é um falso que anota a ordem dos
eventos. Os testes ``docker`` usam um Postgres igual ao da stack, migrado.
"""

import json
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
import respx
import yaml

from coach.wger import RoutineSnapshotRecord, WgerClient, WgerCredentials

_REPO_ROOT = Path(__file__).resolve().parents[2]
_FIXTURES = _REPO_ROOT / "tests" / "fixtures" / "wger"

BASE_URL = "http://wger.test"
LOGIN = "/allauth/app/v1/auth/login"
REFRESH = "/allauth/app/v1/tokens/refresh"
USERNAME = "atleta"
PASSWORD = "senha-de-teste-nao-vaza"


def login_body(access: str = "access-1", refresh: str = "refresh-1") -> dict[str, Any]:
    """Corpo do login allauth headless (modo app): tokens em ``meta``."""
    return {
        "status": 200,
        "data": {"user": {"id": 1, "display": "x"}},
        "meta": {
            "is_authenticated": True,
            "session_token": "sessao",
            "access_token": access,
            "refresh_token": refresh,
        },
    }


def refresh_body(access: str, refresh: str) -> dict[str, Any]:
    """Corpo do refresh allauth: tokens novos em ``data`` (o refresh rotaciona)."""
    return {"status": 200, "data": {"access_token": access, "refresh_token": refresh}}


class FakeSnapshotRepository:
    """Repositório de snapshot em memória; ``fail`` simula o banco fora do ar."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.records: list[RoutineSnapshotRecord] = []
        self.fail = False

    def save(self, records: Sequence[RoutineSnapshotRecord]) -> list[UUID]:
        if self.fail:
            self.events.append("snapshot-failed")
            raise RuntimeError("banco do Coach fora do ar")
        self.events.append("snapshot")
        self.records.extend(records)
        return [uuid4() for _ in records]


@pytest.fixture
def fixture() -> Callable[[str], Any]:
    """Carrega uma resposta gravada do wger 2.7 pelo nome do arquivo."""

    def load(name: str) -> Any:
        return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))

    return load


@pytest.fixture
def events() -> list[str]:
    """Linha do tempo compartilhada entre o repositório falso e a rede falsa."""
    return []


@pytest.fixture
def snapshots(events: list[str]) -> FakeSnapshotRepository:
    return FakeSnapshotRepository(events)


@pytest.fixture
def wger() -> Iterator[respx.MockRouter]:
    """Rede falsa do wger com login pronto; qualquer rota não mapeada falha."""
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        router.post(LOGIN, name="login").mock(return_value=httpx.Response(200, json=login_body()))
        yield router


@pytest.fixture
def credentials() -> WgerCredentials:
    return WgerCredentials(username=USERNAME, password=PASSWORD)


@pytest.fixture
def client(
    wger: respx.MockRouter,
    credentials: WgerCredentials,
    snapshots: FakeSnapshotRepository,
) -> Iterator[WgerClient]:
    with WgerClient(BASE_URL, credentials, snapshots=snapshots) as gateway:
        yield gateway


def _postgres_image_from_compose() -> str:
    compose = yaml.safe_load((_REPO_ROOT / "compose.yaml").read_text(encoding="utf-8"))
    image = compose["services"]["db"]["image"]
    assert isinstance(image, str) and image, "services.db.image ausente no compose.yaml"
    return image


@pytest.fixture(scope="session")
def coach_database_url() -> Iterator[str]:
    """Postgres igual ao da stack, com o schema ``coach`` migrado até o head."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from testcontainers.community.postgres import PostgresContainer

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
        yield url
    finally:
        container.stop()
