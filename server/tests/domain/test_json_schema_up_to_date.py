"""O schema JSON comitado é o gerado do modelo, no formato do modo estrito (SPEC-001 § Schema)."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from coach.domain import schema

COMMITTED = Path(__file__).resolve().parents[2] / "schemas" / "mesocycle_plan.schema.json"


def _objects(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if node.get("type") == "object":
            yield node
        for value in node.values():
            yield from _objects(value)
    elif isinstance(node, list):
        for value in node:
            yield from _objects(value)


def _committed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(COMMITTED.read_text(encoding="utf-8"))
    return data


def test_committed_schema_equals_generated() -> None:
    assert COMMITTED.exists(), "rode: uv run python -m coach.domain.schema"
    assert COMMITTED.read_text(encoding="utf-8") == schema.render(), (
        "schema desatualizado; rode: uv run python -m coach.domain.schema"
    )


def test_schema_path_points_to_the_committed_file() -> None:
    assert schema.SCHEMA_PATH.resolve() == COMMITTED


def test_check_mode_reports_divergence(tmp_path: Path) -> None:
    stale = tmp_path / "plan.schema.json"
    stale.write_text("{}\n", encoding="utf-8")
    assert schema.main(["--check", "--path", str(stale)]) == 1
    assert schema.main(["--path", str(stale)]) == 0
    assert schema.main(["--check", "--path", str(stale)]) == 0


def test_every_object_is_closed_and_fully_required() -> None:
    objects = list(_objects(_committed()))
    assert len(objects) >= 3
    for obj in objects:
        assert obj["additionalProperties"] is False, obj.get("title")
        assert set(obj["required"]) == set(obj["properties"]), obj.get("title")


def test_schema_has_no_load_in_kg() -> None:
    text = json.dumps(_committed()).lower()
    for word in ('"load', '"weight', "_kg", '"kg'):
        assert word not in text


def test_ranges_are_flat_bounded_integers() -> None:
    props = _committed()["$defs"]["ExercisePrescription"]["properties"]
    for name in ("sets", "range_min", "range_max", "target_rir", "rest_seconds"):
        assert props[name]["type"] == "integer", name
        assert "minimum" in props[name] and "maximum" in props[name], name


def test_exercise_id_is_a_uuid_string() -> None:
    exercise_id = _committed()["$defs"]["ExercisePrescription"]["properties"]["exercise_id"]
    assert exercise_id["type"] == "string"
    assert exercise_id["format"] == "uuid"


def test_progression_weeks_bounds_are_4_to_6() -> None:
    weeks = _committed()["properties"]["progression_weeks"]
    assert (weeks["minimum"], weeks["maximum"]) == (4, 6)


def test_exercise_has_required_version_and_alternatives_for_the_ai() -> None:
    exercise = _committed()["$defs"]["ExercisePrescription"]
    assert {"version", "alternatives"} <= set(exercise["required"])
    props = exercise["properties"]
    assert "default" not in props["version"]
    assert "default" not in props["alternatives"]


def test_version_is_the_workout_version_enum() -> None:
    schema = _committed()
    version = schema["$defs"]["ExercisePrescription"]["properties"]["version"]
    assert version["$ref"] == "#/$defs/WorkoutVersion"
    assert schema["$defs"]["WorkoutVersion"]["enum"] == ["curta", "media", "completa"]
    assert "curta" in version["description"] and "completa" in version["description"]


def test_alternatives_are_up_to_two_uuids_described_in_portuguese() -> None:
    alternatives = _committed()["$defs"]["ExercisePrescription"]["properties"]["alternatives"]
    assert alternatives["type"] == "array"
    assert alternatives["items"] == {"format": "uuid", "type": "string"}
    assert alternatives["maxItems"] == 2
    assert "padrão de movimento" in alternatives["description"]
    assert "equipamento" in alternatives["description"]


def test_notes_description_tells_the_ai_to_omit_numbers() -> None:
    notes = _committed()["$defs"]["ExercisePrescription"]["properties"]["notes"]
    assert notes["description"] == (
        "Observação curta em PT-BR para o atleta, sem nenhum número: séries, "
        "repetições, lados e descanso já saem da prescrição; vazio quando não houver."
    )
