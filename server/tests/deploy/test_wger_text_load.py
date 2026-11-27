"""A série do wger guarda a carga em texto (T-128, RF-20).

Costura: a API HTTP do wger na stack local construída pelo ``compose.yaml`` do
repositório, com a coluna e a unidade aplicadas pelos scripts de
``deploy/wger/`` (infra em ``conftest.py``). Os testes ``docker`` precisam do
Docker; sem ele, pulam com motivo. Os outros leem os arquivos do deploy e rodam
sempre.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any
from uuid import uuid4

import pytest
import yaml

from tests.deploy.conftest import REPO_ROOT, WgerApi, WgerStack

ORIGINAL_WGER_IMAGE = "docker.io/wger/server:2.7.0"
WGER_SERVICES = ("web", "celery_worker", "celery_beat")
SIXTY = "x" * 60
SIXTY_ONE = "x" * 61


def test_the_stack_env_ignores_a_stray_key_dir_in_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BACKUP_AGE_KEY_DIR", str(tmp_path / "unexpected-volume"))
    monkeypatch.setenv("BACKUP_RCLONE_CONFIG", "machine-rclone.conf")
    monkeypatch.setenv("BACKUP_HORA", "machine-backup-time")
    monkeypatch.setenv("COACH_HTTP_PORT", "machine-coach-port")
    monkeypatch.setenv("POWERSYNC_HTTP_PORT", "machine-powersync-port")
    monkeypatch.setenv("TIME_ZONE", "machine-time-zone")
    monkeypatch.setenv("WGER_HTTP_PORT", "machine-wger-port")
    monkeypatch.setattr("shutil.which", lambda _: "docker")

    stack = WgerStack(tmp_path)

    assert stack.process_env["BACKUP_AGE_KEY_DIR"] == "./backup/keys"
    assert stack.process_env["BACKUP_RCLONE_CONFIG"] == "/dev/null"
    assert "BACKUP_HORA" not in stack.process_env
    assert "COACH_HTTP_PORT" not in stack.process_env
    assert "POWERSYNC_HTTP_PORT" not in stack.process_env
    assert "TIME_ZONE" not in stack.process_env
    assert "WGER_HTTP_PORT" not in stack.process_env


def _patch_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("patch", REPO_ROOT / "deploy/wger/patch.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _put_set(api: WgerApi, base: dict[str, Any], **load: Any) -> tuple[str, dict[str, Any]]:
    """Grava uma série nova pelo ``upload-powersync-data``; devolve o id e a resposta."""
    ident = str(uuid4())
    answer = api.upload("PUT", {**base, "id": ident, **load})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return ident, body


def _read_set(api: WgerApi, ident: str) -> dict[str, Any]:
    response = api.get(f"/api/v2/workoutlog/{ident}/")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _patch_set(api: WgerApi, ident: str, **fields: Any) -> dict[str, Any]:
    answer = api.upload("PATCH", {"id": ident, **fields})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


# --- sem Docker: os arquivos do deploy ----------------------------------------


def test_the_compose_builds_the_patched_image_for_every_wger_service() -> None:
    compose = yaml.safe_load((REPO_ROOT / "compose.yaml").read_text(encoding="utf-8"))
    services = compose["services"]

    original = [name for name, svc in services.items() if "wger/server" in svc.get("image", "")]
    assert original == []
    for name in WGER_SERVICES:
        assert services[name].get("build") == "./deploy/wger", name
    assert len({services[name]["image"] for name in WGER_SERVICES}) == 1
    dockerfile = (REPO_ROOT / "deploy/wger/Dockerfile").read_text(encoding="utf-8")
    assert f"FROM {ORIGINAL_WGER_IMAGE}" in dockerfile.splitlines()


def test_the_patch_file_touches_only_the_files_named_in_the_spike_report() -> None:
    changes = _patch_module().CHANGES

    assert sorted(changes) == [
        "wger/manager/api/serializers.py",
        "wger/manager/models/log.py",
    ]
    for _before, after in changes.values():
        assert "# PERSONAL:" in after
        assert "weight_text" in after


_MODEL = (
    "class WorkoutLog(m.Model):\n"
    "    weight = models.DecimalField(\n"
    "    )\n"
    "\n"
    "    weight_target = models.DecimalField(\n"
    "    )\n"
)
_SERIALIZER = "        fields = (\n            'weight',\n            'weight_target',\n        )\n"


def _fake_upstream(root: Path, model: str, serializer: str) -> None:
    (root / "wger/manager/models").mkdir(parents=True)
    (root / "wger/manager/api").mkdir(parents=True)
    (root / "wger/manager/models/log.py").write_text(model, encoding="utf-8")
    (root / "wger/manager/api/serializers.py").write_text(serializer, encoding="utf-8")


def test_the_patch_adds_the_text_field_to_the_model_and_the_serializer(tmp_path: Path) -> None:
    _fake_upstream(tmp_path, _MODEL, _SERIALIZER)

    _patch_module().apply(tmp_path)

    model = (tmp_path / "wger/manager/models/log.py").read_text(encoding="utf-8")
    serializer = (tmp_path / "wger/manager/api/serializers.py").read_text(encoding="utf-8")
    assert "    weight_text = models.CharField(max_length=60, null=True, blank=True)\n" in model
    assert model.index("weight_text =") < model.index("weight_target =")
    assert serializer.index("'weight',") < serializer.index("'weight_text',")
    assert serializer.index("'weight_text',") < serializer.index("'weight_target',")


def test_the_patch_refuses_an_upstream_that_changed(tmp_path: Path) -> None:
    changed_model = _MODEL.replace("weight_target = models.DecimalField", "weight_goal = Decimal")
    _fake_upstream(tmp_path, changed_model, _SERIALIZER)

    with pytest.raises(RuntimeError, match="wger/manager/models/log.py"):
        _patch_module().apply(tmp_path)

    serializer = (tmp_path / "wger/manager/api/serializers.py").read_text(encoding="utf-8")
    assert serializer == _SERIALIZER


def test_the_patch_refuses_to_run_twice(tmp_path: Path) -> None:
    _fake_upstream(tmp_path, _MODEL, _SERIALIZER)
    patch = _patch_module()
    patch.apply(tmp_path)

    with pytest.raises(RuntimeError):
        patch.apply(tmp_path)


# --- com Docker: os scripts na stack de teste ---------------------------------


@pytest.mark.docker
def test_the_column_script_can_run_twice(wger_stack: WgerStack) -> None:
    first = wger_stack.script("add-weight-text-column.sh")
    second = wger_stack.script("add-weight-text-column.sh")

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert first.stdout.strip() == "weight_text character varying(60) NULL"
    assert second.stdout.strip() == "weight_text character varying(60) NULL"


@pytest.mark.docker
def test_the_unit_script_can_run_twice_and_prints_the_same_id(wger_stack: WgerStack) -> None:
    first = wger_stack.script("add-weight-unit.sh", "texto")
    second = wger_stack.script("add-weight-unit.sh", "texto")

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert first.stdout.strip().isdigit(), first.stdout
    assert second.stdout.strip() == first.stdout.strip()
    units = wger_stack.public_get("/api/v2/setting-weightunit/?limit=1000")
    named_text_unit = [unit["id"] for unit in units["results"] if unit["name"] == "texto"]
    assert named_text_unit == [int(first.stdout)]


@pytest.mark.docker
def test_the_unit_script_writes_nothing_when_the_snapshot_cannot_be_saved(
    wger_stack: WgerStack,
) -> None:
    unit_name = f"teste-{uuid4().hex[:8]}"

    with wger_stack.snapshot_store_unavailable():
        refused = wger_stack.script("add-weight-unit.sh", unit_name)
    units = wger_stack.public_get("/api/v2/setting-weightunit/?limit=1000")
    created = wger_stack.script("add-weight-unit.sh", unit_name)

    assert refused.returncode != 0, refused.stdout
    assert refused.stdout.strip() == ""
    assert "coach.routine_snapshot" in refused.stderr
    assert unit_name not in [unit["name"] for unit in units["results"]]
    assert created.returncode == 0, created.stderr
    after = wger_stack.public_get("/api/v2/setting-weightunit/?limit=1000")
    assert [unit["id"] for unit in after["results"] if unit["name"] == unit_name] == [
        int(created.stdout)
    ]


@pytest.mark.docker
def test_the_column_script_stops_when_the_snapshot_cannot_be_saved(
    wger_stack: WgerStack,
) -> None:
    with wger_stack.snapshot_store_unavailable():
        refused = wger_stack.script("add-weight-text-column.sh")
    accepted = wger_stack.script("add-weight-text-column.sh")

    assert refused.returncode != 0, refused.stdout
    assert refused.stdout.strip() == ""
    assert "coach.routine_snapshot" in refused.stderr
    assert accepted.returncode == 0, accepted.stderr
    assert accepted.stdout.strip() == "weight_text character varying(60) NULL"


# --- com Docker: o snapshot e a coluna que os scripts escrevem ----------------

# Leitura dos snapshots de uma rotina, como em docs/DEPLOY.md («Ordem numa stack em uso»).
_ROUTINE_SNAPSHOTS_SQL = """
SELECT created_at, reason, content FROM coach.routine_snapshot
WHERE wger_routine_id = {routine} AND reason LIKE 'deploy/wger/%'
ORDER BY created_at;
"""


def _deploy_snapshots(stack: WgerStack, routine: int) -> list[tuple[str, dict[str, Any]]]:
    """Os snapshots que os scripts de ``deploy/wger/`` gravaram da rotina: motivo e conteúdo."""
    found: list[tuple[str, dict[str, Any]]] = []
    for row in stack.psql(_ROUTINE_SNAPSHOTS_SQL.format(routine=int(routine))).splitlines():
        _created_at, reason, content = row.split("|", 2)
        found.append((reason, json.loads(content)))
    return found


def _prepare_known_routine(api: WgerApi) -> dict[str, int]:
    """Rotina com valores conhecidos, criada pela API (cada escrita grava o snapshot antes)."""
    previous = api.routine
    try:
        routine = api.created(
            "/api/v2/routine/",
            {
                "name": "Rotina do snapshot",
                "description": "Supino com pausa de dois segundos.",
                "start": "2026-03-02",
                "end": "2026-03-29",
                "fit_in_week": True,
                "is_template": False,
                "is_public": False,
            },
        )
        api.routine = routine["id"]
        day = api.created(
            "/api/v2/day/",
            {
                "routine": routine["id"],
                "order": 1,
                "name": "Peito e tríceps",
                "description": "Dia A",
                "is_rest": False,
                "need_logs_to_advance": False,
                "type": "custom",
                "config": {},
            },
        )
        slot = api.created(
            "/api/v2/slot/",
            {"day": day["id"], "order": 1, "comment": "Bloco principal", "config": {}},
        )
        exercise = api.get("/api/v2/exercise/?limit=1").json()["results"][0]["id"]
        entry = api.created(
            "/api/v2/slot-entry/",
            {
                "slot": slot["id"],
                "exercise": exercise,
                "type": "normal",
                "repetition_unit": 1,
                "repetition_rounding": "0",
                "order": 1,
                "comment": "Pegada fechada",
                "config": {},
            },
        )
        for path, value in (("weight-config", "42.50"), ("repetitions-config", "8")):
            api.created(
                f"/api/v2/{path}/",
                {
                    "slot_entry": entry["id"],
                    "iteration": 1,
                    "value": value,
                    "operation": "r",
                    "step": "abs",
                },
            )
    finally:
        api.routine = previous
    return {
        "routine": routine["id"],
        "day": day["id"],
        "slot": slot["id"],
        "entry": entry["id"],
        "exercise": exercise,
    }


def _known_values(content: dict[str, Any]) -> dict[str, Any]:
    """Do snapshot, só os campos que a rotina conhecida definiu (ausente vira ``None``)."""
    routine = content.get("routine") or {}
    days = content.get("days") or []
    day = days[0] if days else {}
    slots = day.get("slots") or []
    slot = slots[0] if slots else {}
    entries = slot.get("entries") or []
    entry = entries[0] if entries else {}
    configs = entry.get("configs") or {}
    weight = (configs.get("weight") or [{}])[0]
    repetitions = (configs.get("repetitions") or [{}])[0]
    return {
        "routine": {key: routine.get(key) for key in ("name", "description", "start", "end")},
        "days": len(days),
        "day": {key: day.get(key) for key in ("id", "name", "description")},
        "slots": len(slots),
        "slot": {key: slot.get(key) for key in ("id", "comment")},
        "entries": len(entries),
        "entry": {key: entry.get(key) for key in ("id", "exercise_id", "comment")},
        "weight": {key: weight.get(key) for key in ("iteration", "value")},
        "repetitions": {key: repetitions.get(key) for key in ("iteration", "value")},
    }


@pytest.mark.docker
@pytest.mark.parametrize(
    ("script", "reason"),
    [
        (
            ("add-weight-text-column.sh",),
            "deploy/wger/add-weight-text-column.sh: coluna manager_workoutlog.weight_text",
        ),
        (
            ("add-weight-unit.sh", "texto"),
            "deploy/wger/add-weight-unit.sh: unidade de carga 'texto'",
        ),
    ],
    ids=["column", "unit"],
)
def test_each_script_saves_the_whole_routine_in_its_snapshot(
    wger_stack: WgerStack, wger_api: WgerApi, script: tuple[str, ...], reason: str
) -> None:
    known = _prepare_known_routine(wger_api)

    run = wger_stack.script(*script)

    assert run.returncode == 0, run.stderr
    snapshots = _deploy_snapshots(wger_stack, known["routine"])
    assert [saved_reason for saved_reason, _ in snapshots] == [reason]
    assert _known_values(snapshots[0][1]) == {
        "routine": {
            "name": "Rotina do snapshot",
            "description": "Supino com pausa de dois segundos.",
            "start": "2026-03-02",
            "end": "2026-03-29",
        },
        "days": 1,
        "day": {"id": known["day"], "name": "Peito e tríceps", "description": "Dia A"},
        "slots": 1,
        "slot": {"id": known["slot"], "comment": "Bloco principal"},
        "entries": 1,
        "entry": {
            "id": known["entry"],
            "exercise_id": known["exercise"],
            "comment": "Pegada fechada",
        },
        "weight": {"iteration": 1, "value": 42.5},
        "repetitions": {"iteration": 1, "value": 8},
    }


# Definição da coluna, lida do catálogo do Postgres: tipo, tamanho e se aceita nulo.
_COLUMN_SQL = """
SELECT data_type, character_maximum_length, is_nullable FROM information_schema.columns
WHERE table_schema = 'public' AND table_name = 'manager_workoutlog'
  AND column_name = 'weight_text';
"""


@pytest.mark.docker
def test_the_column_script_creates_the_column_on_a_database_without_it(
    fresh_wger_database: WgerStack,
) -> None:
    before = fresh_wger_database.psql(_COLUMN_SQL).strip()

    first = fresh_wger_database.script("add-weight-text-column.sh")
    created = fresh_wger_database.psql(_COLUMN_SQL).strip()
    second = fresh_wger_database.script("add-weight-text-column.sh")
    kept = fresh_wger_database.psql(_COLUMN_SQL).strip()

    assert before == "", "o banco novo já nasceu com weight_text: a prova não vale"
    assert first.returncode == 0, first.stderr
    assert first.stdout.strip() == "weight_text character varying(60) NULL"
    assert created == "character varying|60|YES"
    assert second.returncode == 0, second.stderr
    assert second.stdout.strip() == "weight_text character varying(60) NULL"
    assert kept == "character varying|60|YES"


# --- com Docker: o contrato pela API do wger ----------------------------------


@pytest.mark.docker
def test_a_text_load_set_is_stored_and_read_back(
    wger_api: WgerApi, set_base: dict[str, Any], text_unit: int
) -> None:
    ident, answer = _put_set(
        wger_api, set_base, weight=None, weight_unit=text_unit, weight_text="elástico verde"
    )

    assert answer == {"status": "ok!"}
    stored = _read_set(wger_api, ident)
    assert stored.get("weight_text") == "elástico verde"
    assert stored["weight"] is None
    assert stored["weight_unit"] == text_unit
    assert stored["repetitions"] == "10.00"


@pytest.mark.docker
def test_the_text_can_be_changed_and_cleared(
    wger_api: WgerApi, set_base: dict[str, Any], text_unit: int
) -> None:
    ident, _ = _put_set(
        wger_api, set_base, weight=None, weight_unit=text_unit, weight_text="elástico verde"
    )

    assert _patch_set(wger_api, ident, weight_text="polia no furo 7") == {"status": "ok!"}
    assert _read_set(wger_api, ident).get("weight_text") == "polia no furo 7"
    assert _patch_set(wger_api, ident, weight_text=None) == {"status": "ok!"}
    cleared = _read_set(wger_api, ident)
    assert "weight_text" in cleared
    assert cleared["weight_text"] is None


@pytest.mark.docker
def test_a_plain_kilo_set_still_works(wger_api: WgerApi, set_base: dict[str, Any]) -> None:
    units = wger_api.get("/api/v2/setting-weightunit/?limit=1000").json()["results"]
    kilo = next(unit["id"] for unit in units if unit["name"] == "kg")

    ident, answer = _put_set(wger_api, set_base, weight="62.5", weight_unit=kilo)

    assert answer == {"status": "ok!"}
    stored = _read_set(wger_api, ident)
    assert stored["weight"] == "62.50"
    assert stored["weight_unit"] == kilo
    assert stored["repetitions"] == "10.00"
    assert stored.get("weight_text") is None


@pytest.mark.docker
def test_a_text_longer_than_sixty_is_refused(
    wger_api: WgerApi, set_base: dict[str, Any], text_unit: int
) -> None:
    ident, _ = _put_set(
        wger_api, set_base, weight=None, weight_unit=text_unit, weight_text="elástico verde"
    )

    refusal = _patch_set(wger_api, ident, weight_text=SIXTY_ONE)

    # O upload recusa com HTTP 200 e «error» no corpo: é a recusa que o app trata.
    assert refusal.get("error") == "Validation failed"
    assert "weight_text" in refusal.get("details", {})
    assert _read_set(wger_api, ident).get("weight_text") == "elástico verde"
    assert _patch_set(wger_api, ident, weight_text=SIXTY) == {"status": "ok!"}
    assert _read_set(wger_api, ident).get("weight_text") == SIXTY
    new_ident, new_refusal = _put_set(
        wger_api, set_base, weight=None, weight_unit=text_unit, weight_text=SIXTY_ONE
    )
    assert new_refusal.get("error") == "Validation failed"
    assert wger_api.get(f"/api/v2/workoutlog/{new_ident}/").status_code == 404


@pytest.mark.docker
def test_the_rest_api_returns_the_text_field(
    wger_api: WgerApi, set_base: dict[str, Any], text_unit: int
) -> None:
    ident, _ = _put_set(
        wger_api, set_base, weight=None, weight_unit=text_unit, weight_text="polia no furo 7"
    )

    listing = wger_api.get(f"/api/v2/workoutlog/?routine={set_base['routine']}&limit=1000")

    assert listing.status_code == 200
    by_id = {row["id"]: row for row in listing.json()["results"]}
    assert by_id[ident].get("weight_text") == "polia no furo 7"
    assert all("weight_text" in row for row in by_id.values())
