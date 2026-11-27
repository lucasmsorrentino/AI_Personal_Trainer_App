"""``coach plano aprovar`` com o início novo dentro da rotina vigente (T-026, T-190).

Spec › «Modelo de dados» (rev. 50): o mesociclo novo começa quando o dono aprovar. Se o
início cai dentro da rotina vigente, o ``aprovar`` antecipa o fim dela para a véspera do
início, com o snapshot gravado antes, e cria a rotina nova; nada é apagado. O início no
dia do começo da vigente, ou antes dele, continua recusado antes de qualquer escrita.

Oráculo: datas escritas à mão. Rotina vigente de 16/11/2026 a 27/12/2026 e início em
26/11/2026 resultam em fim 25/11/2026, num PATCH só com ``{"end": "2026-11-25"}``.
"""

from datetime import date
from uuid import UUID

import pytest

from coach.catalog import Catalog
from coach.plans import ApprovalFailed, PlanError, approve_plan
from coach.wger import WgerClient
from tests.plans.conftest import (
    PREVIOUS_ROUTINE_ID,
    FakePlanStore,
    FakeSnapshotRepository,
    InMemoryWger,
    Scenario,
    create_version,
)

CURRENT_NAME = "Mesociclo 1 · 16/11/2026"
NEW_START = date(2026, 11, 26)


@pytest.fixture
def scenario_current(store: FakePlanStore, in_memory_wger: InMemoryWger) -> Scenario:
    """Versão ativa na rotina 7, que vai de segunda 16/11/2026 a domingo 27/12/2026."""
    in_memory_wger.seed_routine(
        PREVIOUS_ROUTINE_ID, name=CURRENT_NAME, start="2026-11-16", end="2026-12-27"
    )
    return Scenario(
        previous_id=create_version(store, "ativo", wger_routine_id=PREVIOUS_ROUTINE_ID),
        proposed_id=create_version(store, "proposto"),
    )


def _writes_to_previous(in_memory_wger: InMemoryWger) -> list[dict[str, object]]:
    return [
        call
        for call in in_memory_wger.calls
        if call["method"] in ("POST", "PATCH", "PUT", "DELETE")
        and (
            call["path"] == f"/api/v2/routine/{PREVIOUS_ROUTINE_ID}/"
            or call["json"].get("routine") == PREVIOUS_ROUTINE_ID
        )
    ]


def _writes(in_memory_wger: InMemoryWger) -> list[dict[str, object]]:
    return [c for c in in_memory_wger.calls if c["method"] in ("POST", "PATCH", "PUT", "DELETE")]


# --- antecipação ------------------------------------------------------------------------


def test_approving_inside_the_current_routine_ends_it_the_day_before_the_new_start(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    result = approve_plan(
        scenario_current.proposed_id, wger=client, store=store, catalog=catalog, start=NEW_START
    )

    previous = in_memory_wger.routines[PREVIOUS_ROUTINE_ID]
    assert previous["end"] == "2026-11-25"
    assert previous["start"] == "2026-11-16"
    assert previous["name"] == CURRENT_NAME
    assert _writes_to_previous(in_memory_wger) == [
        {"method": "PATCH", "path": "/api/v2/routine/7/", "json": {"end": "2026-11-25"}}
    ]
    assert in_memory_wger.routines[result.routine_id]["start"] == "2026-11-26"
    assert result.start == NEW_START
    assert store.get_version(scenario_current.proposed_id).status == "ativo"
    assert store.get_version(scenario_current.previous_id).status == "encerrado"


def test_the_default_start_tomorrow_ends_the_current_routine_today(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    result = approve_plan(
        scenario_current.proposed_id,
        wger=client,
        store=store,
        catalog=catalog,
        today=date(2026, 11, 25),
    )

    assert result.start == date(2026, 11, 26)
    assert in_memory_wger.routines[PREVIOUS_ROUTINE_ID]["end"] == "2026-11-25"


def test_starting_on_the_last_day_of_the_current_routine_moves_its_end_one_day(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    approve_plan(
        scenario_current.proposed_id,
        wger=client,
        store=store,
        catalog=catalog,
        start=date(2026, 12, 27),
    )

    assert in_memory_wger.routines[PREVIOUS_ROUTINE_ID]["end"] == "2026-12-26"


def test_a_wger_routine_without_coach_version_also_ends_the_day_before(
    proposed_version: UUID,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
    catalog: Catalog,
) -> None:
    in_memory_wger.seed_routine(
        PREVIOUS_ROUTINE_ID, name="Treino anterior no wger", start="2026-11-16", end="2026-12-27"
    )

    approve_plan(proposed_version, wger=client, store=store, catalog=catalog, start=NEW_START)

    assert in_memory_wger.routines[PREVIOUS_ROUTINE_ID]["end"] == "2026-11-25"
    assert [r.wger_routine_id for r in snapshots.records] == [PREVIOUS_ROUTINE_ID]
    assert store.get_version(proposed_version).status == "ativo"


def test_the_current_routine_snapshot_is_saved_before_its_end_date_changes(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    snapshots: FakeSnapshotRepository,
    events: list[str],
    catalog: Catalog,
) -> None:
    approve_plan(
        scenario_current.proposed_id, wger=client, store=store, catalog=catalog, start=NEW_START
    )

    snapshot = events.index("snapshot")
    end_moved = events.index("PATCH /api/v2/routine/7/")
    new_routine = events.index("POST /api/v2/routine/")
    assert snapshot < end_moved < new_routine
    assert [r.wger_routine_id for r in snapshots.records] == [PREVIOUS_ROUTINE_ID]
    assert snapshots.records[0].content["end"] == "2026-12-27"
    assert snapshots.records[0].plan_version_id == scenario_current.proposed_id


# --- recusas ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "start", [date(2026, 11, 15), date(2026, 11, 16)], ids=["day-before", "same-day"]
)
def test_a_start_before_the_current_routine_start_is_still_refused(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
    catalog: Catalog,
    start: date,
) -> None:
    with pytest.raises(PlanError) as refused:
        approve_plan(
            scenario_current.proposed_id, wger=client, store=store, catalog=catalog, start=start
        )

    message = str(refused.value)
    assert "antes da rotina vigente começar" in message
    assert CURRENT_NAME in message
    assert "16/11/2026" in message
    assert "17/11/2026" in message
    assert _writes(in_memory_wger) == []
    assert snapshots.records == []
    assert in_memory_wger.routines[PREVIOUS_ROUTINE_ID]["end"] == "2026-12-27"
    assert store.get_version(scenario_current.proposed_id).status == "proposto"
    assert store.get_version(scenario_current.previous_id).status == "ativo"


# --- sem antecipação --------------------------------------------------------------------


def test_start_after_the_current_routine_leaves_it_untouched(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    result = approve_plan(
        scenario_current.proposed_id,
        wger=client,
        store=store,
        catalog=catalog,
        start=date(2026, 12, 28),
    )

    assert _writes_to_previous(in_memory_wger) == []
    assert in_memory_wger.routines[PREVIOUS_ROUTINE_ID]["end"] == "2026-12-27"
    assert in_memory_wger.routines[result.routine_id]["start"] == "2026-12-28"
    assert store.get_version(scenario_current.previous_id).status == "encerrado"


def test_existing_wger_routine_without_coach_version_is_snapshotted_when_not_overlapping(
    proposed_version: UUID,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
    catalog: Catalog,
) -> None:
    in_memory_wger.seed_routine(
        PREVIOUS_ROUTINE_ID,
        name="Treino anterior no wger",
        start="2026-11-02",
        end="2026-11-13",
    )

    result = approve_plan(
        proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 14)
    )

    assert len(snapshots.records) == 1
    assert snapshots.records[0].wger_routine_id == PREVIOUS_ROUTINE_ID
    assert snapshots.records[0].plan_version_id == proposed_version
    assert store.get_version(proposed_version).status == "ativo"
    assert len(store.versions) == 1
    assert result.start == date(2026, 11, 14)
    assert _writes_to_previous(in_memory_wger) == []


# --- falha no meio ----------------------------------------------------------------------


def test_a_failure_after_the_end_moved_tells_the_new_end_and_how_to_revert(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    in_memory_wger.fail_on_slot = 3

    with pytest.raises(ApprovalFailed) as failed:
        approve_plan(
            scenario_current.proposed_id,
            wger=client,
            store=store,
            catalog=catalog,
            start=NEW_START,
        )

    message = str(failed.value)
    assert f"«{CURRENT_NAME}»" in message
    assert "antecipado para 25/11/2026" in message
    assert "volte o fim dela para 27/12/2026" in message
    assert in_memory_wger.routines[PREVIOUS_ROUTINE_ID]["end"] == "2026-11-25"
    assert store.get_version(scenario_current.proposed_id).status == "falhou"
    assert store.get_version(scenario_current.previous_id).status == "ativo"


def test_a_failure_recording_the_failed_version_still_tells_the_moved_end_and_the_way_back(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    in_memory_wger.fail_on_slot = 3
    store.fail_mark_failed = RuntimeError("banco fora do ar")

    with pytest.raises(ApprovalFailed) as failed:
        approve_plan(
            scenario_current.proposed_id,
            wger=client,
            store=store,
            catalog=catalog,
            start=NEW_START,
        )

    message = str(failed.value)
    assert f"«{CURRENT_NAME}»" in message
    assert "antecipado para 25/11/2026" in message
    assert "volte o fim dela para 27/12/2026" in message
    assert "foi marcada como «falhou»" not in message
    assert f"não consegui marcar a versão {scenario_current.proposed_id} como «falhou»" in message
    assert "banco fora do ar" in message
    assert "o estado dela ficou sem confirmação" in message
    assert client.get_routine(PREVIOUS_ROUTINE_ID).end == date(2026, 11, 25)


def test_a_failure_moving_the_end_does_not_claim_it_moved(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    in_memory_wger.fail_on_patch = 1

    with pytest.raises(ApprovalFailed) as failed:
        approve_plan(
            scenario_current.proposed_id,
            wger=client,
            store=store,
            catalog=catalog,
            start=NEW_START,
        )

    message = str(failed.value)
    assert "antecipado" not in message
    assert "rascunho" not in message
    assert "nenhuma rotina nova foi criada" in message
    assert in_memory_wger.routines[PREVIOUS_ROUTINE_ID]["end"] == "2026-12-27"
    assert in_memory_wger.new_routines() == []
    assert store.get_version(scenario_current.proposed_id).status == "falhou"


def test_an_end_move_applied_without_answer_is_told_after_reading_the_routine(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    in_memory_wger.lose_patch_response = 1

    with pytest.raises(ApprovalFailed) as failed:
        approve_plan(
            scenario_current.proposed_id,
            wger=client,
            store=store,
            catalog=catalog,
            start=NEW_START,
        )

    message = str(failed.value)
    assert f"«{CURRENT_NAME}»" in message
    assert "antecipado para 25/11/2026" in message
    assert "volte o fim dela para 27/12/2026" in message
    assert "nenhuma rotina nova foi criada" in message
    assert "rascunho" not in message
    assert in_memory_wger.routines[PREVIOUS_ROUTINE_ID]["end"] == "2026-11-25"
    assert in_memory_wger.new_routines() == []
    assert [c["method"] for c in _writes_to_previous(in_memory_wger)] == ["PATCH"]
    assert store.get_version(scenario_current.proposed_id).status == "falhou"


def test_an_end_move_without_answer_nor_reading_tells_how_to_check_and_revert(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    in_memory_wger.lose_patch_response = 1
    in_memory_wger.fail_reads_after_patch = True

    with pytest.raises(ApprovalFailed) as failed:
        approve_plan(
            scenario_current.proposed_id,
            wger=client,
            store=store,
            catalog=catalog,
            start=NEW_START,
        )

    message = str(failed.value)
    assert "Não deu para confirmar" in message
    assert f"«{CURRENT_NAME}»" in message
    assert "se estiver em 25/11/2026, volte-o para 27/12/2026" in message
    assert "snapshot" in message
    assert "nenhuma rotina nova foi criada" in message
    assert [c["method"] for c in _writes_to_previous(in_memory_wger)] == ["PATCH"]
    assert store.get_version(scenario_current.proposed_id).status == "falhou"


def test_the_way_back_uses_the_end_saved_in_the_snapshot(
    scenario_current: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
    catalog: Catalog,
) -> None:
    in_memory_wger.edit_before_snapshot[PREVIOUS_ROUTINE_ID] = {"end": "2026-12-20"}
    in_memory_wger.fail_on_slot = 3

    with pytest.raises(ApprovalFailed) as failed:
        approve_plan(
            scenario_current.proposed_id,
            wger=client,
            store=store,
            catalog=catalog,
            start=NEW_START,
        )

    message = str(failed.value)
    assert snapshots.records[0].content["end"] == "2026-12-20"
    assert "antecipado para 25/11/2026" in message
    assert "volte o fim dela para 20/12/2026" in message
    assert "27/12/2026" not in message


# --- o comando --------------------------------------------------------------------------


@pytest.fixture
def coach_command(
    monkeypatch: pytest.MonkeyPatch,
    store: FakePlanStore,
    client: WgerClient,
    snapshots: FakeSnapshotRepository,
) -> None:
    """Liga ``coach plano aprovar`` ao banco e ao wger falsos; o resto roda de verdade."""
    monkeypatch.setattr("coach.db.session.build_engine", lambda: object())
    monkeypatch.setattr("coach.db.session.build_session_factory", lambda engine: object())
    monkeypatch.setattr("coach.plans.store.SqlPlanStore", lambda session_factory: store)
    monkeypatch.setattr("coach.wger.SqlSnapshotRepository", lambda session_factory: snapshots)
    monkeypatch.setattr(
        WgerClient, "from_settings", classmethod(lambda cls, settings=None, snapshots=None: client)
    )


def _approve_command(version_id: UUID, start: date) -> None:
    from coach import cli
    from tests.plans.conftest import CATALOG_MINI

    cli.main(
        [
            "plano",
            "aprovar",
            str(version_id),
            "--inicio",
            start.isoformat(),
            "--catalogo",
            str(CATALOG_MINI),
        ]
    )


def test_the_cli_tells_the_new_end_of_the_previous_routine(
    scenario_current: Scenario,
    coach_command: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _approve_command(scenario_current.proposed_id, NEW_START)

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"A rotina «{CURRENT_NAME}» passou a terminar em 25/11/2026."
    assert lines[1].startswith("Mesociclo 2 aprovado: rotina ")


def test_the_cli_says_nothing_about_the_previous_routine_when_its_end_stays(
    scenario_current: Scenario,
    coach_command: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _approve_command(scenario_current.proposed_id, date(2026, 12, 28))

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("Mesociclo 2 aprovado: rotina ")
