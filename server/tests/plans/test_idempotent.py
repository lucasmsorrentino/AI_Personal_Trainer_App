"""Aprovar/rejeitar é uma vez só (T-026): nunca duas rotinas, nunca de novo.

Aprovar de novo a mesma versão é erro e não cria a segunda rotina; aprovar uma
versão rejeitada é erro; rejeitar grava o motivo e só aceita versão proposta.
"""

import threading
from collections.abc import Sequence
from datetime import date
from uuid import UUID

import pytest

from coach.catalog import Catalog
from coach.plans import ApproveResult, PlanError, approve_plan, reject_plan
from coach.wger import RoutineSnapshotRecord, WgerClient, WgerCredentials
from tests.plans.conftest import BASE_URL, FakeSnapshotRepository, InMemoryWger


def test_approving_twice_creates_a_single_routine(
    proposed_version: UUID,
    store,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    first = approve_plan(
        proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
    )

    with pytest.raises(PlanError, match="ativo"):
        approve_plan(
            proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 16)
        )

    assert len(in_memory_wger.new_routines()) == 1
    assert in_memory_wger.new_routines()[0]["id"] == first.routine_id


def test_second_approve_writes_nothing(
    proposed_version: UUID,
    store,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    approve_plan(
        proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
    )
    writes_before = len([c for c in in_memory_wger.calls if c["method"] in ("POST", "PATCH")])

    with pytest.raises(PlanError):
        approve_plan(
            proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 16)
        )

    writes_after = len([c for c in in_memory_wger.calls if c["method"] in ("POST", "PATCH")])
    assert writes_before == writes_after


def test_approving_a_rejected_version_is_an_error(
    proposed_version: UUID,
    store,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    catalog: Catalog,
) -> None:
    reject_plan(proposed_version, "volume alto demais para agora", store=store)

    with pytest.raises(PlanError, match="rejeitado"):
        approve_plan(
            proposed_version, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )

    assert in_memory_wger.new_routines() == []
    assert store.get_version(proposed_version).status == "rejeitado"


def test_reject_records_the_reason(proposed_version: UUID, store) -> None:
    reject_plan(proposed_version, "puxada demais para o ombro direito", store=store)

    version = store.get_version(proposed_version)
    assert version.status == "rejeitado"
    assert version.reason == "puxada demais para o ombro direito"


def test_reject_only_accepts_proposto(
    proposed_version: UUID, store, client: WgerClient
) -> None:
    reject_plan(proposed_version, "sem tempo nesta semana", store=store)

    with pytest.raises(PlanError, match="proposto"):
        reject_plan(proposed_version, "de novo", store=store)


def test_approving_an_unknown_version_is_an_error(
    store, client: WgerClient, catalog: Catalog
) -> None:
    from uuid import uuid4

    with pytest.raises(PlanError, match="não existe"):
        approve_plan(uuid4(), wger=client, store=store, catalog=catalog, start=date(2026, 11, 9))


def test_concurrent_approvals_create_a_single_routine_and_refuse_the_second(
    proposed_version: UUID, store, in_memory_wger: InMemoryWger, events: list[str], catalog: Catalog
) -> None:
    first_writing = threading.Event()
    second_finished = threading.Event()
    snapshot_calls = 0

    class SynchronizedSnapshot(FakeSnapshotRepository):
        def save(self, records: Sequence[RoutineSnapshotRecord]) -> list[UUID]:
            nonlocal snapshot_calls
            snapshot_calls += 1
            ids = super().save(records)
            if snapshot_calls == 1:
                first_writing.set()
                assert second_finished.wait(timeout=5.0)
            return ids

    snapshots = SynchronizedSnapshot(events)
    successes: list[ApproveResult] = []
    errors: list[PlanError] = []

    def first() -> None:
        with WgerClient(
            BASE_URL,
            WgerCredentials("atleta", "senha-de-teste-nao-vaza"),
            snapshots=snapshots,
            transport=in_memory_wger.transport,
        ) as wger:
            successes.append(
                approve_plan(
                    proposed_version,
                    wger=wger,
                    store=store,
                    catalog=catalog,
                    start=date(2026, 11, 9),
                )
            )

    def second() -> None:
        assert first_writing.wait(timeout=5.0)
        try:
            with WgerClient(
                BASE_URL,
                WgerCredentials("atleta", "senha-de-teste-nao-vaza"),
                snapshots=snapshots,
                transport=in_memory_wger.transport,
            ) as wger:
                try:
                    successes.append(
                        approve_plan(
                            proposed_version,
                            wger=wger,
                            store=store,
                            catalog=catalog,
                            start=date(2026, 11, 9),
                        )
                    )
                except PlanError as exc:
                    errors.append(exc)
        finally:
            second_finished.set()

    t1 = threading.Thread(target=first)
    t2 = threading.Thread(target=second)
    t1.start()
    t2.start()
    t1.join(timeout=10.0)
    t2.join(timeout=10.0)

    assert len(successes) == 1
    assert len(errors) == 1
    assert len(in_memory_wger.new_routines()) == 1
    assert len(snapshots.records) == 1
    version = store.get_version(proposed_version)
    assert version.status == "ativo"
    assert version.wger_routine_id == successes[0].routine_id


def test_reject_during_ongoing_approval_is_refused(
    proposed_version: UUID, store, in_memory_wger: InMemoryWger, events: list[str], catalog: Catalog
) -> None:
    first_writing = threading.Event()
    rejection_attempted = threading.Event()

    class SynchronizedSnapshot(FakeSnapshotRepository):
        def save(self, records: Sequence[RoutineSnapshotRecord]) -> list[UUID]:
            ids = super().save(records)
            first_writing.set()
            assert rejection_attempted.wait(timeout=5.0)
            return ids

    snapshots = SynchronizedSnapshot(events)
    rejection_errors: list[PlanError] = []

    def approve() -> None:
        with WgerClient(
            BASE_URL,
            WgerCredentials("atleta", "senha-de-teste-nao-vaza"),
            snapshots=snapshots,
            transport=in_memory_wger.transport,
        ) as wger:
            approve_plan(
                proposed_version, wger=wger, store=store, catalog=catalog, start=date(2026, 11, 9)
            )

    def reject() -> None:
        assert first_writing.wait(timeout=5.0)
        try:
            try:
                reject_plan(proposed_version, "tarde demais", store=store)
            except PlanError as exc:
                rejection_errors.append(exc)
        finally:
            rejection_attempted.set()

    t1 = threading.Thread(target=approve)
    t2 = threading.Thread(target=reject)
    t1.start()
    t2.start()
    t1.join(timeout=10.0)
    t2.join(timeout=10.0)

    assert len(rejection_errors) == 1
    version = store.get_version(proposed_version)
    assert version.status == "ativo"
    assert version.reason is None
