"""Modelos da F1: grava e lê uma linha de cada tabela; status fora do catálogo recusado."""

from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from coach.db.models import (
    PLAN_STATUSES,
    AthleteProfile,
    LlmCall,
    PlanVersion,
    RoutineSnapshot,
)
from coach.db.session import build_engine, build_session_factory


@pytest.fixture
def session_factory(database):
    """Fábrica de sessões sobre o banco já migrado, via ``coach.db.session``."""
    database.upgrade_head()
    engine = build_engine(database.url)
    yield build_session_factory(engine)
    engine.dispose()


def _new_version(profile_id, status: str = "proposto") -> PlanVersion:
    return PlanVersion(
        status=status,
        llm_alias="planner",
        llm_model="alias-resolvido-em-runtime",
        prompt_version="2026-11-08",
        attempts=1,
        athlete_profile_id=profile_id,
    )


@pytest.mark.docker
def test_save_and_load_one_row_of_each_table(session_factory) -> None:
    """Uma linha de cada tabela atravessa o banco e volta com todos os campos."""
    with session_factory() as session:
        profile = AthleteProfile(yaml_sha256="ab" * 32, data={"objetivos": {"forca": 0.6}})
        version = PlanVersion(
            status="proposto",
            plan={"semanas": 4},
            justification="Plano inicial da F1",
            llm_alias="planner",
            llm_model="alias-resolvido-em-runtime",
            prompt_version="2026-11-08",
            attempts=1,
            athlete_profile=profile,
        )
        snapshot = RoutineSnapshot(
            reason="antes de criar a primeira rotina no wger",
            content={"rotina": None},
            plan_version=version,
        )
        call = LlmCall(
            task_alias="planner",
            model="alias-resolvido-em-runtime",
            input_tokens=1234,
            output_tokens=567,
            latency_ms=8200,
            estimated_cost_usd=Decimal("0.012345"),
            ok=True,
            plan_version=version,
        )
        session.add_all([profile, version, snapshot, call])
        session.commit()

        profile_id, version_id, snapshot_id, call_id = (
            profile.id,
            version.id,
            snapshot.id,
            call.id,
        )

    with session_factory() as session:
        saved_profile = session.get(AthleteProfile, profile_id)
        saved_version = session.get(PlanVersion, version_id)
        saved_snapshot = session.get(RoutineSnapshot, snapshot_id)
        saved_call = session.get(LlmCall, call_id)

        assert saved_profile is not None
        assert saved_profile.yaml_sha256 == "ab" * 32
        assert saved_profile.data == {"objetivos": {"forca": 0.6}}
        assert saved_profile.created_at.tzinfo is not None

        assert saved_version is not None
        assert saved_version.status == "proposto"
        assert saved_version.plan == {"semanas": 4}
        assert saved_version.justification == "Plano inicial da F1"
        assert saved_version.wger_routine_id is None
        assert saved_version.llm_alias == "planner"
        assert saved_version.llm_model == "alias-resolvido-em-runtime"
        assert saved_version.prompt_version == "2026-11-08"
        assert saved_version.attempts == 1
        assert saved_version.reason is None
        assert saved_version.athlete_profile_id == profile_id

        assert saved_snapshot is not None
        assert saved_snapshot.reason == "antes de criar a primeira rotina no wger"
        assert saved_snapshot.wger_routine_id is None
        assert saved_snapshot.content == {"rotina": None}
        assert saved_snapshot.plan_version_id == version_id

        assert saved_call is not None
        assert saved_call.task_alias == "planner"
        assert saved_call.model == "alias-resolvido-em-runtime"
        assert saved_call.input_tokens == 1234
        assert saved_call.output_tokens == 567
        assert saved_call.latency_ms == 8200
        assert saved_call.estimated_cost_usd == Decimal("0.012345")
        assert saved_call.ok is True
        assert saved_call.error is None
        assert saved_call.plan_version_id == version_id
        assert saved_call.created_at.tzinfo is not None


@pytest.mark.docker
def test_status_outside_catalog_is_rejected_by_database(session_factory) -> None:
    """O CHECK do banco recusa status fora do catálogo, pela constraint nomeada."""
    with session_factory() as session:
        profile = AthleteProfile(yaml_sha256="cd" * 32, data={})
        session.add(profile)
        session.flush()

        session.add(_new_version(profile.id, status="cancelado"))
        with pytest.raises(IntegrityError, match="ck_plan_version_status"):
            session.flush()
        session.rollback()


@pytest.mark.docker
def test_every_catalog_status_is_accepted(session_factory) -> None:
    """Cada status do catálogo passa pelo CHECK do banco migrado."""
    for status in PLAN_STATUSES:
        with session_factory() as session:
            profile = AthleteProfile(yaml_sha256="ef" * 32, data={"status": status})
            session.add(profile)
            session.flush()
            session.add(_new_version(profile.id, status=status))
            session.commit()
