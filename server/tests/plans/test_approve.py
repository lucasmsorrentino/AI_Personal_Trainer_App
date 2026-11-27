"""``coach plano aprovar`` (T-026): a versão proposta vira rotina nova no wger.

Gateway em memória: o teste confere a ordem do rascunho (rotina → dias → slots →
entradas → configs), o snapshot da rotina anterior antes da primeira escrita, o
nome final só depois do último nó, o encerramento da versão anterior e nenhuma
escrita sobre a rotina anterior (id 7, semeada no wger falso).
"""

from datetime import date
from typing import Any

import pytest

from coach.catalog import Catalog
from coach.domain.plan import example_plan
from coach.mapping.mapper import to_draft
from coach.plans import PlanError, approve_plan
from coach.wger import WgerClient
from tests.plans.conftest import InMemoryWger

#: Id da rotina anterior semeada no wger falso (conftest).
PREVIOUS_ROUTINE_ID = 7


def _writes(in_memory_wger: InMemoryWger) -> list[dict[str, Any]]:
    """As chamadas de escrita (POST/PATCH), na ordem em que aconteceram."""
    return [c for c in in_memory_wger.calls if c["method"] in ("POST", "PATCH")]


def test_approve_creates_the_routine_in_draft_order(
    scenario, store, client: WgerClient, in_memory_wger: InMemoryWger, catalog: Catalog
) -> None:
    start = date(2026, 11, 9)
    result = approve_plan(
        scenario.proposed_id, wger=client, store=store, catalog=catalog, start=start
    )

    assert result.routine_id in in_memory_wger.routines, "a aprovação não criou a rotina nova"
    draft = to_draft(example_plan(), in_memory_wger.exercises, start, number=2)
    routine = in_memory_wger.routines[result.routine_id]
    days = routine["days"]

    assert routine["name"] == "Mesociclo 2 · 09/11/2026"
    assert routine["start"] == "2026-11-09"
    # T-171: 6 voltas × 3 treinos a 3 por semana = 6 semanas + 2 de folga = 8 semanas
    assert routine["end"] == "2027-01-03"
    assert [d["order"] for d in days] == [d.order for d in draft.days]
    for day, draft_day in zip(days, draft.days, strict=True):
        assert day["name"] == draft_day.name
        assert day["is_rest"] is False  # T-171: só dias de treino, sem descanso

    slots = [c for c in in_memory_wger.calls if c["path"] == "/api/v2/slot/"]
    for day, draft_day in zip(days, draft.days, strict=True):
        day_slots = [c for c in slots if c["json"]["day"] == day["id"]]
        assert [c["json"]["order"] for c in day_slots] == [s.order for s in draft_day.slots]
        assert [c["json"]["comment"] for c in day_slots] == [s.comment for s in draft_day.slots]

    entries = [c for c in in_memory_wger.calls if c["path"] == "/api/v2/slot-entry/"]
    configs = [c for c in in_memory_wger.calls if c["path"].endswith("-config/")]
    expected_entries = sum(len(s.entries) for d in draft.days for s in d.slots)
    expected_configs = sum(
        len(e.configs) for d in draft.days for s in d.slots for e in s.entries
    )
    assert len(entries) == expected_entries
    assert len(configs) == expected_configs
    # T-052: o mini cresceu com as alternativas do exemplo, então os ids postados
    # são os dos exercícios do plano — não mais o catálogo inteiro.
    from_the_plan = {
        in_memory_wger.exercises[e.exercise_id]
        for d in example_plan().days
        for e in d.exercises
    }
    assert {c["json"]["exercise"] for c in entries} == from_the_plan


def test_snapshot_of_previous_routine_precedes_the_first_write(
    scenario,
    store,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots,
    events,
    catalog: Catalog,
) -> None:
    approve_plan(
        scenario.proposed_id, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
    )

    assert "snapshot" in events
    assert events.index("snapshot") < events.index("POST /api/v2/routine/")
    assert len(snapshots.records) == 1
    record = snapshots.records[0]
    assert record.wger_routine_id == PREVIOUS_ROUTINE_ID
    assert record.plan_version_id == scenario.proposed_id


def test_routine_is_created_as_rascunho_and_renamed_only_at_the_end(
    scenario, store, client: WgerClient, in_memory_wger: InMemoryWger, catalog: Catalog
) -> None:
    result = approve_plan(
        scenario.proposed_id, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
    )

    writes = _writes(in_memory_wger)
    assert writes, "a aprovação não escreveu no wger"
    creation = writes[0]
    assert creation["method"] == "POST"
    assert creation["path"] == "/api/v2/routine/"
    assert creation["json"]["name"] == "[rascunho] Mesociclo 2"
    last = writes[-1]
    assert last["method"] == "PATCH"
    assert last["path"] == f"/api/v2/routine/{result.routine_id}/"
    assert last["json"] == {"name": "Mesociclo 2 · 09/11/2026"}
    assert [c for c in writes if c["method"] == "PATCH"] == [last]


def test_new_version_becomes_ativo_and_previous_becomes_encerrado(
    scenario, store, client: WgerClient, in_memory_wger: InMemoryWger, catalog: Catalog
) -> None:
    result = approve_plan(
        scenario.proposed_id, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
    )

    new_version = store.get_version(scenario.proposed_id)
    previous_version = store.get_version(scenario.previous_id)
    assert new_version.status == "ativo"
    assert new_version.wger_routine_id == result.routine_id
    assert previous_version.status == "encerrado"
    assert previous_version.wger_routine_id == PREVIOUS_ROUTINE_ID
    assert result.number == 2
    assert result.start == date(2026, 11, 9)
    assert result.end == date(2027, 1, 3)  # 8 semanas: 6 no ritmo do perfil + 2 de folga


def test_no_write_touches_the_previous_routine(
    scenario, store, client: WgerClient, in_memory_wger: InMemoryWger, catalog: Catalog
) -> None:
    approve_plan(
        scenario.proposed_id, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
    )

    writes = _writes(in_memory_wger)
    assert writes, "a aprovação não escreveu no wger"
    assert all(c["json"].get("routine", -1) != PREVIOUS_ROUTINE_ID for c in writes)
    assert not any(
        c["method"] == "PATCH" and f"/routine/{PREVIOUS_ROUTINE_ID}/" in c["path"] for c in writes
    )


def test_missing_exercise_id_stops_before_any_write(
    scenario, store, client: WgerClient, in_memory_wger: InMemoryWger, snapshots, catalog: Catalog
) -> None:
    missing = example_plan().days[0].exercises[0].exercise_id
    del in_memory_wger.exercises[missing]

    with pytest.raises(PlanError, match="catálogo"):
        approve_plan(
            scenario.proposed_id, wger=client, store=store, catalog=catalog, start=date(2026, 11, 9)
        )

    assert _writes(in_memory_wger) == []
    assert snapshots.records == []
    assert store.get_version(scenario.proposed_id).status == "proposto"


def test_default_start_is_tomorrow(
    scenario, store, client: WgerClient, in_memory_wger: InMemoryWger, catalog: Catalog
) -> None:
    result = approve_plan(
        scenario.proposed_id, wger=client, store=store, catalog=catalog, today=date(2026, 11, 8)
    )

    assert result.start == date(2026, 11, 9)
    assert in_memory_wger.routines[result.routine_id]["start"] == "2026-11-09"
