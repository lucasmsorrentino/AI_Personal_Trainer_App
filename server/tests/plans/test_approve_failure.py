"""``coach plano aprovar`` que falha no meio da gravação (T-026).

O gateway devolve HTTP 500 no terceiro POST de slot: a versão vira ``falhou``
com o motivo, a rotina parcial fica com ``[rascunho]`` no nome (nunca é apagada)
e nenhuma chamada de apagar acontece.
"""

from datetime import date

import pytest

from coach.catalog import Catalog
from coach.plans import ApprovalFailed, approve_plan
from coach.wger import WgerClient
from tests.plans.conftest import InMemoryWger


def test_failure_midway_marks_version_failed(
    proposed_version, store, client: WgerClient, in_memory_wger: InMemoryWger, catalog: Catalog
) -> None:
    in_memory_wger.fail_on_slot = 3

    with pytest.raises(ApprovalFailed):
        approve_plan(
            proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )

    version = store.get_version(proposed_version)
    assert version.status == "falhou"
    assert version.reason is not None
    assert "HTTP 500" in version.reason


def test_partial_routine_keeps_the_rascunho_name(
    proposed_version, store, client: WgerClient, in_memory_wger: InMemoryWger, catalog: Catalog
) -> None:
    in_memory_wger.fail_on_slot = 3

    with pytest.raises(ApprovalFailed):
        approve_plan(
            proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )

    partials = [r for r in in_memory_wger.routines.values() if r["name"].startswith("[rascunho]")]
    assert len(partials) == 1
    partial = partials[0]
    assert partial["name"] == "[rascunho] Mesociclo 1"
    assert len(partial["days"]) == 1
    assert len(partial["days"][0]["slots"]) == 2


def test_message_tells_lucas_about_the_draft_left_behind(
    proposed_version, store, client: WgerClient, in_memory_wger: InMemoryWger, catalog: Catalog
) -> None:
    in_memory_wger.fail_on_slot = 3

    with pytest.raises(ApprovalFailed) as excinfo:
        approve_plan(
            proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )

    message = str(excinfo.value)
    assert "[rascunho]" in message
    assert "não foi apagada" in message
    assert "falhou" in message


def test_no_delete_or_put_happens(
    proposed_version,
    store,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots,
    catalog: Catalog,
) -> None:
    in_memory_wger.fail_on_slot = 3

    with pytest.raises(ApprovalFailed):
        approve_plan(
            proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )

    methods = {c["method"] for c in in_memory_wger.calls}
    assert methods <= {"GET", "POST", "PATCH"}
    assert snapshots.records, "o snapshot acontece antes da escrita, mesmo com falha depois"


def test_snapshot_precedes_the_failed_writes(
    proposed_version,
    store,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots,
    events,
    catalog: Catalog,
) -> None:
    in_memory_wger.fail_on_slot = 3

    with pytest.raises(ApprovalFailed):
        approve_plan(
            proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )

    assert events.index("snapshot") < events.index("POST /api/v2/routine/")
    assert snapshots.records[0].wger_routine_id is None
    assert snapshots.records[0].plan_version_id == proposed_version


def test_activate_failure_restores_rascunho_prefix_on_created_routine(
    scenario,
    store,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    monkeypatch: pytest.MonkeyPatch, catalog: Catalog,
) -> None:
    def fail_activation(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("falha simulada ao ativar no banco")

    monkeypatch.setattr(store, "activate", fail_activation)

    with pytest.raises(ApprovalFailed) as excinfo:
        approve_plan(
            scenario.proposed_id, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )

    message = str(excinfo.value)
    assert "[rascunho]" in message
    assert "falha simulada ao ativar no banco" in message
    version = store.get_version(scenario.proposed_id)
    assert version.status == "falhou"
    assert version.reason is not None
    assert "falha simulada ao ativar no banco" in version.reason
    assert store.get_version(scenario.previous_id).status == "ativo"
    new_routines = in_memory_wger.new_routines()
    assert len(new_routines) == 1
    assert new_routines[0]["name"] == "[rascunho] Mesociclo 2"
    methods = {c["method"] for c in in_memory_wger.calls}
    assert methods <= {"GET", "POST", "PATCH"}


def test_activate_and_revert_failure_reports_final_name_actually_left_in_wger(
    proposed_version,
    store,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    monkeypatch: pytest.MonkeyPatch, catalog: Catalog,
) -> None:
    def fail_activation(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("falha simulada ao ativar no banco")

    monkeypatch.setattr(store, "activate", fail_activation)
    in_memory_wger.fail_on_patch = 2

    with pytest.raises(ApprovalFailed) as excinfo:
        approve_plan(
            proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )

    message = str(excinfo.value)
    assert "Mesociclo 1 · 09/11/2026" in message
    assert "repor" in message.lower() or "reversão" in message.lower()
    version = store.get_version(proposed_version)
    assert version.status == "falhou"
    assert version.reason is not None
    assert "falha simulada ao ativar no banco" in version.reason
    assert "HTTP 500" in version.reason
    new_routines = in_memory_wger.new_routines()
    assert len(new_routines) == 1
    assert new_routines[0]["name"] == "Mesociclo 1 · 09/11/2026"
