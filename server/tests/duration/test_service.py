"""O serviço e o comando ``coach duracao medir`` (T-172).

O serviço liga as leituras do wger à medida: pega a versão ativa, busca
estrutura, sessões, séries e o mapa de exercícios, e devolve o texto que o
comando imprime. Os dublês são só da fronteira: o wger vira
:class:`FakeWger` e o banco do Coach vira um ``active_version`` de
mentira; as fixtures reais do T-008 carregam rotina e estrutura quando a
forma importa.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

import coach.cli as cli
from coach.catalog import Catalog
from coach.domain.vocab import Block, Weekday
from coach.duration import NO_ACTIVE_PLAN_TEXT, measured_duration_text
from coach.wger.models import WorkoutLog, WorkoutSession
from tests.duration.conftest import (
    BULGARIAN,
    BULGARIAN_ID,
    DAY_QUARTA,
    DAY_SEGUNDA,
    PLANK_ID,
    ROUTINE_ID,
    SQUAT,
    SQUAT_ID,
    WGER_IDS,
    at,
    check,
    day,
    plan,
    prescription,
    workout,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "wger"
D_TREINO = date(2026, 10, 26)  # segunda-feira; a rotina 7 da fixture começa aqui
#: Os cinco dias úteis da semana de calendário 1: o mesmo treino, de novo.
D_MESMA_SEMANA = [D_TREINO + timedelta(days=atraso) for atraso in range(5)]
#: Quarta da semana de calendário 5: o treino de quarta adiado até lá.
D_QUARTA_ADIADA = date(2026, 11, 25)


class FakeWger:
    """O que a medição lê no wger, na fronteira; registra as chamadas pedidas.

    Sem ``get_routine``: desde o T-180 a medição não lê a rotina, só a
    estrutura (carona de 23/11/2026).
    """

    def __init__(
        self,
        structure: dict[str, Any],
        sessions: list[WorkoutSession],
        logs: list[WorkoutLog],
        exercise_ids: dict[UUID, int],
    ) -> None:
        self._structure = structure
        self._sessions = sessions
        self._logs = logs
        self._exercise_ids = exercise_ids
        self.requested_routines: list[tuple[str, int]] = []
        self.expected_series_by_session: dict[UUID, int] = {}

    def __enter__(self) -> FakeWger:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def get_routine_structure(self, routine_id: int) -> dict[str, Any]:
        self.requested_routines.append(("structure", routine_id))
        return self._structure

    def list_sessions(self, routine_id: int) -> list[WorkoutSession]:
        self.requested_routines.append(("sessions", routine_id))
        return self._sessions

    def list_logs(
        self,
        routine_id: int,
        sessions: list[WorkoutSession],
        *,
        expected_series_by_session: dict[UUID, int],
    ) -> list[WorkoutLog]:
        self.requested_routines.append(("logs", routine_id))
        self.expected_series_by_session = expected_series_by_session
        return self._logs

    def exercise_ids_by_uuid(self) -> dict[UUID, int]:
        return self._exercise_ids


class FakeActiveStore:
    """Só o que a medição usa do PlanStore: a versão ativa, sem banco."""

    def __init__(self, active: object) -> None:
        self._active = active

    def active_version(self) -> object:
        return self._active


class ActiveVersion:
    """O mínimo de ``PlanVersionInfo`` que o serviço lê."""

    def __init__(self, plan: object, routine_id: int) -> None:
        self.plan = plan
        self.wger_routine_id = routine_id


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _fake_wger(
    structure: dict[str, Any],
    sessions: list[WorkoutSession],
    logs: list[WorkoutLog],
) -> FakeWger:
    # exercise_ids_by_uuid devolve {UUID: id local}, como o cliente de verdade.
    uuids_by_id = {uuid: local_id for local_id, uuid in WGER_IDS.items()}
    return FakeWger(structure, sessions, logs, uuids_by_id)


def _structure_with_sides() -> dict[str, Any]:
    """O dia 19 com o búlgaro por lado: duas entradas no mesmo slot, como o
    mapeador grava (SPEC-004, versão 2)."""
    def entry(entry_id: int, comment: str) -> dict[str, Any]:
        return {"id": entry_id, "slot": 30, "exercise": BULGARIAN_ID, "comment": comment}

    return {
        "days": [
            {
                "id": DAY_SEGUNDA,
                "order": 1,
                "slots": [
                    {
                        "id": 30,
                        "entries": [
                            entry(31, "Esquerda · [completa]"),
                            entry(32, "Direita · [completa]"),
                        ],
                    }
                ],
            }
        ]
    }


def _structure_with_one_entry() -> dict[str, Any]:
    """O dia 19 com uma entrada só do búlgaro, para a troca de alternativa."""
    return {
        "days": [
            {
                "id": DAY_SEGUNDA,
                "order": 1,
                "slots": [
                    {
                        "id": 30,
                        "entries": [
                            {
                                "id": 31,
                                "slot": 30,
                                "exercise": BULGARIAN_ID,
                                "comment": "[completa]",
                            }
                        ],
                    }
                ],
            }
        ]
    }


def _one_squat_day(catalog: Catalog) -> object:
    return plan(day(Weekday.MONDAY, prescription(catalog, SQUAT)))


def _one_squat_workout() -> WorkoutSession:
    return workout(DAY_SEGUNDA, at(D_TREINO), at(D_TREINO, 20))


def test_without_active_plan_the_text_is_the_single_sentence(catalog: Catalog) -> None:
    wger = _fake_wger({}, [], [])

    text = measured_duration_text(wger, FakeActiveStore(None))

    assert text == NO_ACTIVE_PLAN_TEXT
    assert wger.requested_routines == []  # sem plano aprovado, nada se lê no wger


def test_measured_duration_text_reads_only_the_active_routine(catalog: Catalog) -> None:
    """O texto traz o treino medido contra o estimado, lendo só a rotina ativa."""
    structure = _fixture("routine-structure.json")
    treino = _one_squat_workout()
    serie = check(treino, SQUAT_ID, at(D_TREINO, 19, 15))
    wger = _fake_wger(structure, [treino], [serie])

    text = measured_duration_text(
        wger, FakeActiveStore(ActiveVersion(_one_squat_day(catalog), ROUTINE_ID))
    )

    assert "Treino 26/10 (segunda)" in text
    assert "60,0 min reais · 10,9 min estimados" in text
    assert "entre séries do mesmo exercício: sem medidas" in text
    assert {routine_id for _, routine_id in wger.requested_routines} == {ROUTINE_ID}
    assert wger.expected_series_by_session == {treino.id: 3}


def test_expected_series_follow_the_turn_of_the_session_not_the_calendar_week(
    catalog: Catalog,
) -> None:
    """A série esperada sai da volta da sessão (ordem da rotina), não do
    calendário: o treino de quarta adiado até a semana de calendário 5 ainda
    é volta 1 e pede as séries cheias — pelo calendário, seria recalibração."""
    structure = _fixture("routine-structure.json")
    segunda = workout(DAY_SEGUNDA, at(D_TREINO), at(D_TREINO, 20))
    quarta_adiada = workout(DAY_QUARTA, at(D_QUARTA_ADIADA), at(D_QUARTA_ADIADA, 20))
    series = [
        check(segunda, SQUAT_ID, at(D_TREINO, 19, 15)),
        check(quarta_adiada, SQUAT_ID, at(D_QUARTA_ADIADA, 19, 15)),
    ]
    wger = _fake_wger(structure, [segunda, quarta_adiada], series)
    two_squat_days = plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, SQUAT)),
        weeks=4,
    )

    measured_duration_text(
        wger, FakeActiveStore(ActiveVersion(two_squat_days, ROUTINE_ID))
    )

    assert wger.expected_series_by_session == {segunda.id: 3, quarta_adiada.id: 3}


def test_the_same_day_made_again_opens_a_new_turn(catalog: Catalog) -> None:
    """Repetir o mesmo treino fecha uma volta e abre outra: o mesmo dia feito
    nos cinco dias úteis da semana de calendário 1 chega à volta 5, e a
    quinta passada já pede as séries da recalibração (metade, ⌈3/2⌉ = 2)."""
    structure = _fixture("routine-structure.json")
    repetidos = [
        workout(DAY_SEGUNDA, at(quando), at(quando, 20)) for quando in D_MESMA_SEMANA
    ]
    series = [
        check(treino, SQUAT_ID, at(quando, 19, 15))
        for treino, quando in zip(repetidos, D_MESMA_SEMANA, strict=True)
    ]
    wger = _fake_wger(structure, repetidos, series)
    one_day_of_squat = plan(day(Weekday.MONDAY, prescription(catalog, SQUAT)), weeks=4)

    measured_duration_text(
        wger, FakeActiveStore(ActiveVersion(one_day_of_squat, ROUTINE_ID))
    )

    assert wger.expected_series_by_session == {
        treino.id: 2 if indice == 4 else 3 for indice, treino in enumerate(repetidos)
    }


def test_the_service_pairs_the_sides_of_a_unilateral_exercise(catalog: Catalog) -> None:
    """O exercício de dois lados entra como um check por série completa, na hora do
    lado mais tardio (carona de 23/11/2026): sem o pareamento, os 40 s entre os lados
    virariam intervalo entre séries. Búlgaro 2 × 8–10 por lado, descanso de 60 s: o
    intervalo medido é 180 s (19:00:40 → 19:03:40) contra 200 s previstos (80 + 60 + 60)."""
    treino = workout(DAY_SEGUNDA, at(D_TREINO), at(D_TREINO, 19, 30))
    series = [
        check(treino, BULGARIAN_ID, at(D_TREINO, 19, 0), slot_entry=31),
        check(treino, BULGARIAN_ID, at(D_TREINO, 19, 0, 40), slot_entry=32),
        check(treino, BULGARIAN_ID, at(D_TREINO, 19, 3), slot_entry=31),
        check(treino, BULGARIAN_ID, at(D_TREINO, 19, 3, 40), slot_entry=32),
    ]
    wger = _fake_wger(_structure_with_sides(), [treino], series)
    bulgarian_day = plan(
        day(
            Weekday.MONDAY,
            prescription(
                catalog,
                BULGARIAN,
                block=Block.UNILATERAL_STABILITY,
                sets=2,
                range_min=6,
                range_max=10,
                rest_seconds=60,
            ),
        )
    )

    text = measured_duration_text(
        wger, FakeActiveStore(ActiveVersion(bulgarian_day, ROUTINE_ID))
    )

    assert (
        "entre séries do mesmo exercício: 180 s reais · 200 s previstos · 1 medida" in text
    )


def test_the_service_reattributes_the_exchanged_set_to_the_planned_exercise(
    catalog: Catalog,
) -> None:
    """A série feita no exercício trocado conta como série do planejado (carona de
    23/11/2026): sem a reatribuição, o check sumiria do dia do plano e o intervalo entre
    séries mediria 360 s (19:00 → 19:06). Búlgaro de 3 séries, a segunda na prancha —
    entrada do búlgaro, exercício trocado."""
    treino = workout(DAY_SEGUNDA, at(D_TREINO), at(D_TREINO, 19, 30))
    series = [
        check(treino, BULGARIAN_ID, at(D_TREINO, 19, 0), slot_entry=31),
        check(treino, PLANK_ID, at(D_TREINO, 19, 3), slot_entry=31),
        check(treino, BULGARIAN_ID, at(D_TREINO, 19, 6), slot_entry=31),
    ]
    wger = _fake_wger(_structure_with_one_entry(), [treino], series)
    bulgarian_day = plan(
        day(
            Weekday.MONDAY,
            prescription(
                catalog,
                BULGARIAN,
                block=Block.UNILATERAL_STABILITY,
                sets=3,
                range_min=6,
                range_max=10,
                rest_seconds=60,
            ),
        )
    )

    text = measured_duration_text(
        wger, FakeActiveStore(ActiveVersion(bulgarian_day, ROUTINE_ID))
    )

    assert (
        "entre séries do mesmo exercício: 180 s reais · 200 s previstos · 2 medidas" in text
    )


def test_coach_duracao_medir_prints_exactly_the_service_text(
    catalog: Catalog,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """O comando imprime, exatamente, o ``measured_duration_text`` do plano em vigor."""
    structure = _fixture("routine-structure.json")
    treino = _one_squat_workout()
    serie = check(treino, SQUAT_ID, at(D_TREINO, 19, 15))
    store = FakeActiveStore(ActiveVersion(_one_squat_day(catalog), ROUTINE_ID))

    def fake_dependencies() -> tuple[FakeWger, FakeActiveStore]:
        return _fake_wger(structure, [treino], [serie]), store

    monkeypatch.setattr(
        cli,
        "_duration_dependencies",
        fake_dependencies,
        raising=False,
    )

    expected = measured_duration_text(_fake_wger(structure, [treino], [serie]), store)
    cli.main(["duracao", "medir"])

    assert capsys.readouterr().out == expected + "\n"
