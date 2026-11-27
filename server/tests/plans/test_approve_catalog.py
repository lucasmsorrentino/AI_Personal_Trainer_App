"""T-134: a aprovação passa o catálogo ao mapeador e explica a recusa do rascunho.

Costura: ``approve_plan`` e o comando ``coach plano aprovar``, com o wger falso em memória e o
banco falso de ``tests/plans``. O oráculo são os prefixos literais da SPEC-004 e as mensagens
literais do ticket; o texto completo do comentário é do mapeador e tem teste próprio.
"""

from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
import yaml

from coach.catalog import Catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.vocab import Block, Side
from coach.plans import PlanError, approve_plan
from coach.wger import WgerClient
from tests.plans.conftest import (
    CATALOG_MINI,
    FakePlanStore,
    FakeSnapshotRepository,
    InMemoryWger,
    Scenario,
    create_version,
)

START = date(2026, 11, 9)

#: Terra unilateral com halter (marcado como alternado nos testes) e a alternativa dele.
ALTERNATING = UUID("bbccff1d-d6e2-4615-9990-f85116a917f2")
ALTERNATING_ALTERNATIVE = UUID("957ca37c-b6d7-4c30-8ba9-9512b0fa2659")
#: Pallof press com elástico (unilateral, não alternado) e a alternativa dela.
PLAIN_UNILATERAL = UUID("c7f55ab9-915d-4edc-afb1-d09dbe5e5a2c")
PLAIN_ALTERNATIVE = UUID("6349365e-e901-4280-a1b7-65734986f47d")

#: «Terra romeno unilateral com peso corporal», a alternativa do alternado, com « ou » no nome.
REFUSED_NAME = "Terra romeno ou unilateral com peso corporal"


def _strength_plan(starting_side: Side) -> MesocyclePlan:
    """Uma segunda só, com os dois unilaterais acima no bloco «Força»."""
    day = example_plan().days[0]
    exercises = tuple(
        day.exercises[index].model_copy(
            update={"block": Block.STRENGTH, "starting_side": starting_side}
        )
        for index in (4, 5)
    )
    assert [e.exercise_id for e in exercises] == [ALTERNATING, PLAIN_UNILATERAL]
    one_day = day.model_copy(update={"exercises": exercises})
    return example_plan().model_copy(update={"days": (one_day,)})


def _catalog_with(catalog: Catalog, **changes: dict[str, Any]) -> Catalog:
    """O mesmo catálogo, com os campos dados trocados nas entradas pela UUID."""
    entries = [
        CatalogEntry.model_validate(entry.model_dump() | changes.get(str(entry.uuid), {}))
        for entry in catalog
    ]
    return Catalog(entries)


@pytest.fixture
def alternating_catalog(catalog: Catalog) -> Catalog:
    return _catalog_with(catalog, **{str(ALTERNATING): {"alternating": True}})


def _propose(store: FakePlanStore, plan: MesocyclePlan) -> UUID:
    return create_version(store, "proposto", plan=plan)


def _entries_posted(in_memory_wger: InMemoryWger, exercise_uuid: UUID) -> list[str]:
    """Os comentários das entradas criadas no wger para o exercício, na ordem."""
    local_id = in_memory_wger.exercises[exercise_uuid]
    return [
        call["json"]["comment"]
        for call in in_memory_wger.calls
        if call["path"] == "/api/v2/slot-entry/" and call["json"]["exercise"] == local_id
    ]


def _write_calls(in_memory_wger: InMemoryWger) -> list[dict[str, Any]]:
    return [
        call
        for call in in_memory_wger.calls
        if call["method"] in ("POST", "PUT", "PATCH", "DELETE")
    ]


def _assert_nothing_was_written(
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
    store: FakePlanStore,
    version_id: UUID,
) -> None:
    assert _write_calls(in_memory_wger) == []
    assert snapshots.records == []
    assert "snapshot" not in snapshots.events
    assert store.get_version(version_id).status == "proposto"


@pytest.mark.parametrize(
    ("side", "prefix"),
    [
        (Side.LEFT, "Alternado, esquerda antes · "),
        (Side.RIGHT, "Alternado, direita antes · "),
    ],
)
def test_alternating_exercise_becomes_one_entry_with_the_alternating_prefix(
    scenario: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    alternating_catalog: Catalog,
    side: Side,
    prefix: str,
) -> None:
    version_id = _propose(store, _strength_plan(side))

    approve_plan(
        version_id, wger=client, store=store, catalog=alternating_catalog, start=START
    )

    comments = _entries_posted(in_memory_wger, ALTERNATING)
    assert len(comments) == 1
    assert comments[0].startswith(prefix)


def test_unilateral_strength_exercise_still_becomes_two_entries(
    scenario: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    alternating_catalog: Catalog,
) -> None:
    version_id = _propose(store, _strength_plan(Side.LEFT))

    approve_plan(
        version_id, wger=client, store=store, catalog=alternating_catalog, start=START
    )

    comments = _entries_posted(in_memory_wger, PLAIN_UNILATERAL)
    assert len(comments) == 2
    assert comments[0].startswith("Esquerda · ")
    assert comments[1].startswith("Direita · ")


def test_alternative_without_local_id_is_a_plan_error_before_any_write(
    scenario: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
    alternating_catalog: Catalog,
) -> None:
    version_id = _propose(store, _strength_plan(Side.LEFT))
    # Na ordem do plano a UUID 957ca37c… vem antes da 6349365e…: a mensagem as ordena.
    del in_memory_wger.exercises[ALTERNATING_ALTERNATIVE]
    del in_memory_wger.exercises[PLAIN_ALTERNATIVE]

    with pytest.raises(PlanError) as refused:
        approve_plan(
            version_id, wger=client, store=store, catalog=alternating_catalog, start=START
        )

    assert str(refused.value) == (
        "alternativa sem id local no catálogo deste wger: "
        "6349365e-e901-4280-a1b7-65734986f47d, 957ca37c-b6d7-4c30-8ba9-9512b0fa2659. "
        "Confira o catálogo do wger antes de aprovar."
    )
    _assert_nothing_was_written(in_memory_wger, snapshots, store, version_id)


def test_draft_refused_by_the_mapper_is_a_plan_error_before_any_write(
    scenario: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
    catalog: Catalog,
) -> None:
    version_id = _propose(store, _strength_plan(Side.LEFT))
    with_ou = _catalog_with(catalog, **{str(ALTERNATING_ALTERNATIVE): {"name": REFUSED_NAME}})

    with pytest.raises(PlanError) as refused:
        approve_plan(version_id, wger=client, store=store, catalog=with_ou, start=START)

    message = str(refused.value)
    assert message.startswith("não consegui montar a rotina: ")
    assert REFUSED_NAME in message
    _assert_nothing_was_written(in_memory_wger, snapshots, store, version_id)


# --- o comando -----------------------------------------------------------------------------------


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


def _approve_command(version_id: UUID, catalog_path: Path | None) -> None:
    """Roda ``coach plano aprovar``; sem ``catalog_path`` não passa ``--catalogo``."""
    from coach import cli

    argv = ["plano", "aprovar", str(version_id), "--inicio", START.isoformat()]
    if catalog_path is not None:
        argv += ["--catalogo", str(catalog_path)]
    cli.main(argv)


def test_cli_approve_fails_with_a_sentence_when_the_catalog_does_not_load(
    scenario: Scenario,
    coach_command: None,
    store: FakePlanStore,
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        _approve_command(scenario.proposed_id, tmp_path / "nao-existe.yaml")

    assert exit_info.value.code not in (0, None)
    assert "não consegui carregar o catálogo: " in capsys.readouterr().err
    assert in_memory_wger.calls == []
    _assert_nothing_was_written(in_memory_wger, snapshots, store, scenario.proposed_id)


def test_cli_approve_prints_the_refusal_without_traceback(
    scenario: Scenario,
    coach_command: None,
    store: FakePlanStore,
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
    capsys: pytest.CaptureFixture[str],
) -> None:
    version_id = _propose(store, _strength_plan(Side.LEFT))
    del in_memory_wger.exercises[ALTERNATING_ALTERNATIVE]

    with pytest.raises(SystemExit) as exit_info:
        _approve_command(version_id, CATALOG_MINI)

    assert exit_info.value.code not in (0, None)
    err = capsys.readouterr().err
    assert err == (
        "alternativa sem id local no catálogo deste wger: "
        "957ca37c-b6d7-4c30-8ba9-9512b0fa2659. "
        "Confira o catálogo do wger antes de aprovar.\n"
    )
    assert "Traceback" not in err
    _assert_nothing_was_written(in_memory_wger, snapshots, store, version_id)


@pytest.fixture
def alternating_catalog_file(tmp_path: Path) -> Path:
    """O catálogo mini com o terra unilateral marcado como alternado, num YAML temporário.

    Difere do catálogo padrão do Coach (``catalog/exercises.yaml``), onde esse exercício não é
    alternado: só quem lê *este* arquivo faz o exercício sair como uma entrada alternada.
    """
    data = yaml.safe_load(CATALOG_MINI.read_text(encoding="utf-8"))
    for entry in data["exercises"]:
        if entry["uuid"] == str(ALTERNATING):
            entry["alternating"] = True
    path = tmp_path / "alternado.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


@pytest.mark.parametrize("configured", [False, True], ids=["opcao-catalogo", "caminho-configurado"])
def test_cli_approve_uses_the_loaded_catalog_to_mark_the_alternating_exercise(
    scenario: Scenario,
    coach_command: None,
    store: FakePlanStore,
    in_memory_wger: InMemoryWger,
    alternating_catalog_file: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    configured: bool,
) -> None:
    version_id = _propose(store, _strength_plan(Side.LEFT))
    if configured:
        monkeypatch.setenv("COACH_CATALOG_PATH", str(alternating_catalog_file))
        _approve_command(version_id, None)
    else:
        _approve_command(version_id, alternating_catalog_file)

    assert capsys.readouterr().err == ""
    comments = _entries_posted(in_memory_wger, ALTERNATING)
    assert len(comments) == 1
    assert comments[0].startswith("Alternado, esquerda antes · ")
    assert store.get_version(version_id).status != "proposto"


def test_approve_plan_requires_the_catalog_argument(
    scenario: Scenario,
    store: FakePlanStore,
    client: WgerClient,
    in_memory_wger: InMemoryWger,
    snapshots: FakeSnapshotRepository,
) -> None:
    version_id = _propose(store, _strength_plan(Side.LEFT))

    with pytest.raises(TypeError, match="catalog"):
        approve_plan(version_id, wger=client, store=store, start=START)  # type: ignore[call-arg]

    _assert_nothing_was_written(in_memory_wger, snapshots, store, version_id)
