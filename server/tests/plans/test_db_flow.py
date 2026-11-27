"""Fluxo gerar → aprovar com Postgres de verdade (T-026, ``@pytest.mark.docker``).

O banco é um container igual ao da stack com o schema ``coach`` migrado; o wger
continua em memória. O que se prova aqui é o caminho de produção das tabelas do
Coach: ``athlete_profile``, ``plan_version``, ``llm_call`` e
``routine_snapshot`` pelo ``SqlSnapshotRepository``.
"""

import threading
from collections.abc import Iterator, Sequence
from datetime import date
from pathlib import Path
from uuid import UUID

import pytest
import yaml
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from coach.catalog import Catalog
from coach.db.models import AthleteProfile, LlmCall, PlanVersion, RoutineSnapshot
from coach.db.session import build_session_factory
from coach.planner.planner import PROMPT_VERSION
from coach.plans import ApproveResult, PlanError, approve_plan, generate_plan, reject_plan
from coach.plans.store import SqlPlanStore
from coach.profile.model import AthleteProfile as DomainAthleteProfile
from coach.wger import RoutineSnapshotRecord, SqlSnapshotRepository, WgerClient, WgerCredentials
from tests.plans.conftest import InMemoryWger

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
def test_generate_then_approve_persists_the_whole_flow(
    session_factory: sessionmaker[Session],
    profile: DomainAthleteProfile,
    catalog: Catalog,
    llm,
    in_memory_wger: InMemoryWger,
) -> None:
    store = SqlPlanStore(session_factory)
    result = generate_plan(
        profile, catalog, store=store, llm=llm("valido"), yaml_text="idade: 41\n"
    )
    assert result.ok is True

    with WgerClient(
        "http://wger.test",
        WgerCredentials("atleta", "senha-de-teste-nao-vaza"),
        snapshots=SqlSnapshotRepository(session_factory),
        transport=in_memory_wger.transport,
    ) as client:
        approved = approve_plan(
            result.version_id, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )
    assert approved.number == 1

    with session_factory.begin() as session:
        version = session.get(PlanVersion, result.version_id)
        assert version is not None
        assert version.status == "ativo"
        assert version.wger_routine_id == approved.routine_id
        assert version.llm_model == "zai/glm-5.3"
        assert version.prompt_version == PROMPT_VERSION
        assert version.attempts == 1
        assert version.plan is not None
        assert version.justification

        profile_row = session.get(AthleteProfile, version.athlete_profile_id)
        assert profile_row is not None
        assert len(profile_row.yaml_sha256) == 64
        assert profile_row.data["idade"] == 41

        calls = (
            session.query(LlmCall)
            .filter(LlmCall.plan_version_id == result.version_id)
            .all()
        )
        assert len(calls) == 1
        assert calls[0].task_alias == "planner"
        assert calls[0].ok is True
        assert (calls[0].input_tokens, calls[0].output_tokens) == (8803, 5356)

        snapshot = (
            session.query(RoutineSnapshot)
            .filter(RoutineSnapshot.plan_version_id == result.version_id)
            .one()
        )
        assert snapshot.wger_routine_id is None
        assert snapshot.reason


@pytest.mark.docker
def test_concurrent_approvals_with_postgres_advisory_lock_create_single_routine(
    session_factory: sessionmaker[Session],
    profile: DomainAthleteProfile,
    catalog: Catalog,
    llm,
    in_memory_wger: InMemoryWger,
) -> None:
    store = SqlPlanStore(session_factory)
    active = store.active_version()
    previous_wger_id = active.wger_routine_id if active is not None else None
    if previous_wger_id is not None:
        in_memory_wger.seed_routine(
            previous_wger_id,
            name="Mesociclo 1 · 09/11/2026",
            start="2026-11-09",
            end="2026-12-20",
        )
    proposed = generate_plan(
        profile, catalog, store=store, llm=llm("valido"), yaml_text="idade: 41\n"
    )
    assert proposed.ok is True

    first_writing = threading.Event()
    second_finished = threading.Event()
    snapshot_calls = 0
    real_repo = SqlSnapshotRepository(session_factory)

    class SynchronizedSqlSnapshot:
        def save(self, records: Sequence[RoutineSnapshotRecord]) -> list[UUID]:
            nonlocal snapshot_calls
            snapshot_calls += 1
            ids = real_repo.save(records)
            if snapshot_calls == 1:
                first_writing.set()
                assert second_finished.wait(timeout=5.0)
            return ids

    snapshots = SynchronizedSqlSnapshot()
    successes: list[ApproveResult] = []
    errors: list[PlanError] = []

    def first() -> None:
        with WgerClient(
            "http://wger.test",
            WgerCredentials("atleta", "senha-de-teste-nao-vaza"),
            snapshots=snapshots,
            transport=in_memory_wger.transport,
        ) as client:
            successes.append(
                approve_plan(
                    proposed.version_id,
                    wger=client,
                    store=store,
                    catalog=catalog,
                    start=date(2026, 12, 21),
                )
            )

    def second() -> None:
        assert first_writing.wait(timeout=5.0)
        try:
            with WgerClient(
                "http://wger.test",
                WgerCredentials("atleta", "senha-de-teste-nao-vaza"),
                snapshots=snapshots,
                transport=in_memory_wger.transport,
            ) as client:
                try:
                    successes.append(
                        approve_plan(
                            proposed.version_id,
                            wger=client,
                            store=store,
                            catalog=catalog,
                            start=date(2026, 12, 21),
                        )
                    )
                except PlanError as exc:
                    errors.append(exc)
                try:
                    reject_plan(proposed.version_id, "concorrente", store=store)
                except PlanError as exc:
                    errors.append(exc)
        finally:
            second_finished.set()

    t1 = threading.Thread(target=first)
    t2 = threading.Thread(target=second)
    t1.start()
    t2.start()
    t1.join(timeout=15.0)
    t2.join(timeout=15.0)

    assert len(successes) == 1
    assert len(errors) == 2
    assert len(in_memory_wger.new_routines()) == 1
    with session_factory.begin() as session:
        version = session.get(PlanVersion, proposed.version_id)
        assert version is not None
        assert version.status == "ativo"
        assert version.wger_routine_id == successes[0].routine_id
