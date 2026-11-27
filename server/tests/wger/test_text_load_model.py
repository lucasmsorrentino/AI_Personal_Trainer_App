"""O modelo da série lê a carga em texto (T-106, RF-20).

A carga pode ser um texto curto («elástico verde», «polia no furo 7»), no
campo ``weight_text`` da própria série do wger; nessas séries o ``weight``
vem nulo. Servidor ainda sem a coluna: a resposta sem o campo continua
válida, com ``None``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from coach.wger.models import WorkoutLog


def test_workout_log_reads_the_text_load(fixture: Callable[[str], Any]) -> None:
    """Resposta com a coluna: o texto vem no campo e o peso fica nulo."""
    payload = {
        **fixture("workoutlog-vinculado.json"),
        "weight": None,
        "weight_text": "elástico verde",
    }

    log = WorkoutLog.model_validate(payload)

    assert log.weight_text == "elástico verde"
    assert log.weight is None


def test_workout_log_without_the_field_reads_none(fixture: Callable[[str], Any]) -> None:
    """Servidor sem a coluna: resposta sem ``weight_text`` continua aceita."""
    payload = fixture("workoutlog-vinculado.json")
    assert "weight_text" not in payload

    log = WorkoutLog.model_validate(payload)

    assert log.weight_text is None
