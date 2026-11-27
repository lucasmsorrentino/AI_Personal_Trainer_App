"""O serviço e o comando ``coach progresso mostrar`` (T-071).

O serviço liga as leituras do wger ao ``build_progress``: pega a versão ativa,
busca rotina, estrutura, sessões, logs e mapa de exercícios, e devolve o
texto que a IA receberia. Os dublês são só da fronteira: o wger vira
:class:`FakeWger` e o banco do Coach vira um ``active_version`` de mentira.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

import coach.cli as cli
from coach.catalog import Catalog
from coach.domain.vocab import Weekday
from coach.log import JsonFormatter
from coach.progress import active_progress_text
from coach.progress.service import day_plan_by_wger_id
from coach.wger.models import (
    Measurement,
    MeasurementCategory,
    Routine,
    WorkoutLog,
    WorkoutSession,
)
from tests.progress.conftest import (
    DEADBUG_ID,
    ROUTINE_ID,
    SQUAT,
    SQUAT_ID,
    TZ,
    WGER_IDS,
    at,
    day,
    log,
    plan,
    prescription,
    session,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "wger"
START = date(2026, 10, 26)  # segunda-feira; a rotina 7 da fixture começa aqui

LUNGE = UUID("8a3e08ab-4e97-4aee-897a-60d8693b9b43")  # Agachamento em passada com halteres
LUNGE_ID = 305


class FakeWger:
    """O que o serviço lê no wger, na fronteira; registra as rotinas pedidas.

    Com ``measurement_categories``/``measurements``, responde também as
    medições do contrato (SPEC-005); com ``wellness_error``, a leitura delas
    falha, como uma rede fora do ar.
    """

    def __init__(
        self,
        routine: Routine,
        structure: dict[str, Any],
        sessions: list[WorkoutSession],
        logs: list[WorkoutLog],
        exercise_ids: dict[UUID, int],
        *,
        measurement_categories: tuple[MeasurementCategory, ...] = (),
        measurements: dict[UUID, list[Measurement]] | None = None,
        wellness_error: Exception | None = None,
    ) -> None:
        self._routine = routine
        self._structure = structure
        self._sessions = sessions
        self._logs = logs
        self._exercise_ids = exercise_ids
        self._measurement_categories = measurement_categories
        self._measurements = measurements or {}
        self._wellness_error = wellness_error
        self.requested_routines: list[tuple[str, int]] = []
        self.sessions_received_by_logs: list[WorkoutSession] = []
        self.expected_series_by_session: dict[UUID, int] = {}

    def __enter__(self) -> FakeWger:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def get_routine(self, routine_id: int) -> Routine:
        self.requested_routines.append(("get_routine", routine_id))
        return self._routine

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
        self.sessions_received_by_logs = sessions
        self.expected_series_by_session = expected_series_by_session
        return self._logs

    def exercise_ids_by_uuid(self) -> dict[UUID, int]:
        return self._exercise_ids

    def list_measurement_categories(self) -> list[MeasurementCategory]:
        if self._wellness_error is not None:
            raise self._wellness_error
        return list(self._measurement_categories)

    def list_measurements(self, category_id: UUID) -> list[Measurement]:
        if self._wellness_error is not None:
            raise self._wellness_error
        return list(self._measurements.get(category_id, []))


class FakeActiveStore:
    """Só o que o serviço usa do PlanStore: a versão ativa, sem banco."""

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


def _three_day_plan(catalog: Catalog) -> object:
    return plan(
        day(Weekday.MONDAY, prescription(catalog, SQUAT)),
        day(Weekday.WEDNESDAY, prescription(catalog, SQUAT)),
        day(Weekday.FRIDAY, prescription(catalog, SQUAT)),
    )


def _fake_wger(
    routine: Routine,
    structure: dict[str, Any],
    sessions: list[WorkoutSession],
    logs: list[WorkoutLog],
    *,
    measurement_categories: tuple[MeasurementCategory, ...] = (),
    measurements: dict[UUID, list[Measurement]] | None = None,
    wellness_error: Exception | None = None,
) -> FakeWger:
    # exercise_ids_by_uuid devolve {UUID: id local}, como o cliente de verdade.
    uuids_by_id = {uuid: local_id for local_id, uuid in WGER_IDS.items()}
    return FakeWger(
        routine,
        structure,
        sessions,
        logs,
        uuids_by_id,
        measurement_categories=measurement_categories,
        measurements=measurements,
        wellness_error=wellness_error,
    )


def test_day_map_links_structure_days_to_plan_days_by_order(catalog: Catalog) -> None:
    """A fixture da rotina 7 tem dia 19 (ordem 1) e 21 (ordem 3, descanso no meio)."""
    plan_obj = _three_day_plan(catalog)

    mapping = day_plan_by_wger_id(plan_obj, _fixture("routine-structure.json"))

    assert sorted(mapping) == [19, 21]
    assert mapping[19].weekday == Weekday.MONDAY
    assert mapping[21].weekday == Weekday.WEDNESDAY


def test_without_active_version_the_text_is_the_single_sentence(
    catalog: Catalog,
) -> None:
    wger = _fake_wger(Routine.model_validate(_fixture("routine.json")), {}, [], [])

    text = active_progress_text(wger, FakeActiveStore(None), catalog)

    assert text == "Sem histórico de treino neste plano."
    assert wger.requested_routines == []  # sem plano aprovado, nada se lê no wger


def test_active_progress_text_reads_only_the_active_routine(catalog: Catalog) -> None:
    """O texto vem inteiro — período, adesão, treino, balanço — com o feedback
    da sessão na linha do feedback, sem ids."""
    routine = Routine.model_validate(_fixture("routine.json"))
    structure = _fixture("routine-structure.json")
    treino = WorkoutSession.model_validate(_fixture("workoutsession.json"))
    sessao_log = WorkoutLog.model_validate(_fixture("workoutlog-vinculado.json"))
    wger = _fake_wger(routine, structure, [treino], [sessao_log])

    text = active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_three_day_plan(catalog), ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 4),
    )

    assert "iniciado em 26/10/2026" in text
    assert "volta 1 decorrida, 10 dias de calendário" in text
    assert "Adesão por volta: volta 1: em andamento" in text
    assert "26/10 (segunda)" in text
    assert "80,0" in text  # Epley de 60 kg × 8 reps com RIR 2
    assert "  Feedback do aluno: «Sessao do T-008»" in text  # a anotação vai para a IA
    assert {routine_id for _, routine_id in wger.requested_routines} == {ROUTINE_ID}


def test_progress_reads_sessions_once(catalog: Catalog) -> None:
    routine = Routine.model_validate(_fixture("routine.json"))
    structure = _fixture("routine-structure.json")
    session = WorkoutSession.model_validate(_fixture("workoutsession.json"))
    wger = _fake_wger(routine, structure, [session], [])

    active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_three_day_plan(catalog), ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 4),
    )

    assert wger.requested_routines.count(("sessions", ROUTINE_ID)) == 1
    assert wger.sessions_received_by_logs == [session]
    assert wger.expected_series_by_session == {session.id: 3}


def test_progress_expects_the_sets_of_the_turn_the_workout_falls_in(
    catalog: Catalog,
) -> None:
    """As séries esperadas seguem a volta, não o calendário: o mesmo dia
    feito de 5 em 5 dias abre volta nova a cada treino — cinco voltas de
    progressão cheias (3 séries) e a 6ª, de recalibração, pela metade (2),
    ainda que 20/11 caia na 4ª semana do calendário (que esperaria 3)."""
    routine = Routine.model_validate(_fixture("routine.json"))  # começa em 26/10/2026
    structure = _fixture("routine-structure.json")
    base = WorkoutSession.model_validate(_fixture("workoutsession.json"))
    sessions = [
        base.model_copy(update={"datetime_start": at(date(2026, 10, 26) + timedelta(days=5 * n))})
        for n in range(6)
    ]
    wger = _fake_wger(routine, structure, sessions, [])

    active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_three_day_plan(catalog), ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 20),
    )

    assert wger.expected_series_by_session == {
        session.id: expected for session, expected in zip(sessions, [3, 3, 3, 3, 3, 2], strict=True)
    }


def test_coach_progresso_mostrar_prints_exactly_the_llm_text(
    catalog: Catalog, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """O comando imprime, exatamente, o ``to_llm_text`` do plano aprovado em vigor."""
    routine = Routine.model_validate(_fixture("routine.json"))
    structure = _fixture("routine-structure.json")
    treino = WorkoutSession.model_validate(_fixture("workoutsession.json"))
    sessao_log = WorkoutLog.model_validate(_fixture("workoutlog-vinculado.json"))
    store = FakeActiveStore(ActiveVersion(_three_day_plan(catalog), ROUTINE_ID))

    def fake_dependencies(catalog_arg: str | None) -> tuple[FakeWger, FakeActiveStore, Catalog]:
        return (_fake_wger(routine, structure, [treino], [sessao_log]), store, catalog)

    monkeypatch.setattr(
        cli,
        "_progress_dependencies",
        fake_dependencies,
        raising=False,
    )

    expected = active_progress_text(
        _fake_wger(routine, structure, [treino], [sessao_log]), store, catalog
    )
    cli.main(["progresso", "mostrar"])

    assert capsys.readouterr().out == expected + "\n"


# --- T-123: a ligação de lados e alternativas ---------------------------------------


def _side_and_swap_structure() -> dict[str, Any]:
    """Um dia de treino (ordem 1) com um par de entradas de lado do afundo
    (31 esquerda, 32 direita) e o agachamento bilateral na entrada 25."""
    return {
        "days": [
            {
                "id": 19,
                "is_rest": False,
                "order": 1,
                "slots": [
                    {
                        "id": 7,
                        "entries": [
                            {"id": 31, "exercise": LUNGE_ID, "comment": "Esquerda · [completa]"},
                            {"id": 32, "exercise": LUNGE_ID, "comment": "Direita · [completa]"},
                        ],
                    },
                    {
                        "id": 8,
                        "entries": [{"id": 25, "exercise": 615, "comment": "[completa]"}],
                    },
                ],
            }
        ]
    }


def test_service_pairs_sides_and_reattributes_alternatives_from_the_structure(
    catalog: Catalog,
) -> None:
    """A ligação: os mapas vêm da estrutura da rotina; a série trocada volta ao
    exercício do plano e os lados se juntam, nesta ordem, antes do resumo — o
    texto traz as duas linhas novas, a conta certa e o troco no lugar do plano."""
    routine = Routine.model_validate(_fixture("routine.json"))
    plan_obj = plan(
        day(
            Weekday.MONDAY,
            prescription(catalog, LUNGE, sets=1),
            prescription(catalog, SQUAT, sets=1),
        )
    )
    treino = session(19, at(START))
    logs = [
        # afundo: uma série de cada lado (8 contra 10 repetições)
        log(treino.id, LUNGE_ID, when=at(START).replace(minute=0), slot_entry=31, reps=8),
        log(treino.id, LUNGE_ID, when=at(START).replace(minute=1), slot_entry=32, reps=10),
        # agachamento feito com o Dead bug na entrada dele
        log(treino.id, DEADBUG_ID, when=at(START).replace(minute=2), slot_entry=25, reps=10),
    ]
    uuids_by_id = {LUNGE: LUNGE_ID, **{uuid: local for local, uuid in WGER_IDS.items()}}
    wger = FakeWger(routine, _side_and_swap_structure(), [treino], logs, uuids_by_id)

    text = active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(plan_obj, ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 1),
    )

    assert "- 26/10 (segunda): 2/2 exercícios" in text
    assert "- Agachamento em passada com halteres: 1 treino, 1/1 série" in text
    assert (
        "  Lados: esquerda 8,0 · direita 10,0 rep por série (esquerda 20% abaixo)" in text
    )
    assert "- Agachamento livre com barra: 1 treino, 1/1 série" in text
    assert "  Feito com alternativa: Dead bug (1 treino)" in text
    assert "Fora do plano: Dead bug" not in text


GOBLET = UUID("b7c6a444-90ea-4f5b-9fea-748311606eaa")  # Agachamento taça com halter
GOBLET_ID = 424


def _lunge_and_goblet_ids() -> dict[UUID, int]:
    """O mapa do cliente com o afundo e a taça, que o catálogo mini não traz
    em ``WGER_IDS``."""
    return {
        LUNGE: LUNGE_ID,
        GOBLET: GOBLET_ID,
        **{uuid: local_id for local_id, uuid in WGER_IDS.items()},
    }


def _lunge_only_plan(catalog: Catalog) -> object:
    return plan(day(Weekday.MONDAY, prescription(catalog, LUNGE, sets=1)))


def test_the_swap_on_the_right_side_entry_is_not_lost_to_pairing(
    catalog: Catalog,
) -> None:
    """A ordem da ligação, no caso em que ela aparece: a entrada da direita foi
    feita com a taça e a da esquerda com o exercício do plano. Parear antes de
    reatribuir perderia a troca — a série juntada conserva o exercício da
    esquerda — e a linha de alternativa sumia; na ordem certa, o exercício
    planejado traz as linhas de lados e de alternativa juntas."""
    routine = Routine.model_validate(_fixture("routine.json"))
    treino = session(19, at(START))
    logs = [
        log(treino.id, LUNGE_ID, when=at(START).replace(minute=0), slot_entry=31, reps=8),
        log(treino.id, GOBLET_ID, when=at(START).replace(minute=1), slot_entry=32, reps=10),
    ]
    wger = FakeWger(routine, _side_and_swap_structure(), [treino], logs, _lunge_and_goblet_ids())

    text = active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_lunge_only_plan(catalog), ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 1),
    )

    assert "- 26/10 (segunda): 1/1 exercício" in text
    assert (
        "- Agachamento em passada com halteres: 1 treino, 1/1 série\n"
        "  Lados: esquerda 8,0 · direita 10,0 rep por série (esquerda 20% abaixo)\n"
        "  Feito com alternativa: Agachamento taça com halter (1 treino)"
    ) in text
    assert "Fora do plano" not in text  # a taça voltou ao exercício do plano


def test_swaps_on_both_side_entries_of_one_session_count_one_workout(
    catalog: Catalog,
) -> None:
    """As duas entradas de lado trocadas na mesma sessão: a alternativa foi
    usada em um treino, não dois — a conta da linha é de treinos."""
    routine = Routine.model_validate(_fixture("routine.json"))
    treino = session(19, at(START))
    logs = [
        log(treino.id, GOBLET_ID, when=at(START).replace(minute=0), slot_entry=31, reps=8),
        log(treino.id, GOBLET_ID, when=at(START).replace(minute=1), slot_entry=32, reps=10),
    ]
    wger = FakeWger(routine, _side_and_swap_structure(), [treino], logs, _lunge_and_goblet_ids())

    text = active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_lunge_only_plan(catalog), ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 1),
    )

    assert "- Agachamento em passada com halteres: 1 treino, 1/1 série" in text
    assert "  Feito com alternativa: Agachamento taça com halter (1 treino)" in text
    assert "(2 treinos)" not in text


# ids únicos para a guarda de privacidade: nenhum aparece em data, série,
# média ou medida que o texto legítimo carrega
UNIQUE_LUNGE_ID = 990305
UNIQUE_GOBLET_ID = 990424
UNIQUE_LEFT, UNIQUE_RIGHT = 55531, 55532
UNIQUE_SLOT = 44407
UNIQUE_ROUTINE_ID = 990007


def _unique_ids_structure() -> dict[str, Any]:
    """O par de entradas de lado do afundo com ids distinguíveis de qualquer
    número do texto (datas, séries, médias, percentuais)."""
    return {
        "days": [
            {
                "id": 19,
                "is_rest": False,
                "order": 1,
                "slots": [
                    {
                        "id": UNIQUE_SLOT,
                        "entries": [
                            {
                                "id": UNIQUE_LEFT,
                                "exercise": UNIQUE_LUNGE_ID,
                                "comment": "Esquerda · [completa]",
                            },
                            {
                                "id": UNIQUE_RIGHT,
                                "exercise": UNIQUE_LUNGE_ID,
                                "comment": "Direita · [completa]",
                            },
                        ],
                    }
                ],
            }
        ]
    }


def test_the_side_and_alternative_lines_carry_no_ids(catalog: Catalog) -> None:
    """Privacidade nas linhas novas (P3 do parecer): com lados e alternativa
    no mesmo exercício, as linhas completas — do recuo ao fim — saem sem id de
    exercício, de entrada, de slot, de rotina, de sessão ou de registro."""
    routine = Routine.model_validate(_fixture("routine.json"))
    treino = session(19, at(START))
    left = log(
        treino.id,
        UNIQUE_LUNGE_ID,
        when=at(START).replace(minute=0),
        slot_entry=UNIQUE_LEFT,
        reps=8,
    )
    right = log(
        treino.id,
        UNIQUE_GOBLET_ID,
        when=at(START).replace(minute=1),
        slot_entry=UNIQUE_RIGHT,
        reps=10,
    )
    wger = FakeWger(
        routine,
        _unique_ids_structure(),
        [treino],
        [left, right],
        {
            LUNGE: UNIQUE_LUNGE_ID,
            GOBLET: UNIQUE_GOBLET_ID,
            **{uuid: local_id for local_id, uuid in WGER_IDS.items()},
        },
    )

    text = active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_lunge_only_plan(catalog), UNIQUE_ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 1),
    )

    # as linhas novas completas, do dois espaços ao fim, sem nada colado
    assert text.endswith(
        "- Agachamento em passada com halteres: 1 treino, 1/1 série\n"
        "  Lados: esquerda 8,0 · direita 10,0 rep por série (esquerda 20% abaixo)\n"
        "  Feito com alternativa: Agachamento taça com halter (1 treino)"
    )
    for leaked in (
        str(UNIQUE_LUNGE_ID),
        str(UNIQUE_GOBLET_ID),
        str(UNIQUE_LEFT),
        str(UNIQUE_RIGHT),
        str(UNIQUE_SLOT),
        str(UNIQUE_ROUTINE_ID),
        str(treino.id),
        str(left.id),
        str(right.id),
    ):
        assert leaked not in text


# --- T-125: o serviço lê o wellness e as cargas em texto -----------------------------


SONO_CAT = UUID("11111111-1111-4111-8111-111111111111")
ENERGIA_CAT = UUID("22222222-2222-4222-8222-222222222222")
DOR_CAT = UUID("33333333-3333-4333-8333-333333333333")
ESFORCO_CAT = UUID("44444444-4444-4444-8444-444444444444")


def _wellness_categories() -> tuple[MeasurementCategory, ...]:
    """As quatro categorias do contrato (SPEC-005), como o app cria."""
    return (
        MeasurementCategory(id=SONO_CAT, name="Check-in: sono"),
        MeasurementCategory(id=ENERGIA_CAT, name="Check-in: energia"),
        MeasurementCategory(id=DOR_CAT, name="Dor"),
        MeasurementCategory(id=ESFORCO_CAT, name="Esforço da sessão"),
    )


def _wellness_measurement(
    category: UUID,
    hour: int,
    minute: int,
    day: date,
    value: int,
    moment: str,
    *,
    region: str | None = None,
    side: str | None = None,
) -> Measurement:
    """Medição no contrato do app (SPEC-005): ``extra_data`` com ``personal``,
    momento, rotina e dia do treino; a dor pode trazer região e lado."""
    extra: dict[str, Any] = {
        "personal": 1,
        "moment": moment,
        "routine": ROUTINE_ID,
        "day": 19,
    }
    if region is not None:
        extra["region"] = region
    if side is not None:
        extra["side"] = side
    return Measurement(
        id=uuid4(),
        category=category,
        date=datetime.combine(day, time(hour, minute), tzinfo=TZ),
        value=Decimal(value),
        extra_data=extra,
    )


def test_service_reads_wellness_and_puts_it_in_the_text(catalog: Catalog) -> None:
    """O bloco do aceite, ponta a ponta: as medições do contrato viram as
    linhas de check-in e de fechamento do treino delas, entre a linha do
    treino e a do feedback."""
    routine = Routine.model_validate(_fixture("routine.json"))
    structure = _fixture("routine-structure.json")
    treino = session(
        19,
        at(date(2026, 11, 16)),
        impression="2",
        notes="não achei o bosu, por isso não fiz o equilíbrio.",
    )
    logs = [log(treino.id, SQUAT_ID, when=treino.datetime_start, reps=10, rir=2, weight=60)]
    day = treino.datetime_start.date()
    measurements = {
        SONO_CAT: [_wellness_measurement(SONO_CAT, 6, 50, day, 4, "pre")],
        ENERGIA_CAT: [_wellness_measurement(ENERGIA_CAT, 6, 50, day, 3, "pre")],
        DOR_CAT: [
            _wellness_measurement(
                DOR_CAT, 6, 50, day, 2, "pre", region="ombro", side="direito"
            ),
            _wellness_measurement(DOR_CAT, 8, 5, day, 0, "post"),
        ],
        ESFORCO_CAT: [_wellness_measurement(ESFORCO_CAT, 8, 5, day, 7, "post")],
    }
    wger = _fake_wger(
        routine,
        structure,
        [treino],
        logs,
        measurement_categories=_wellness_categories(),
        measurements=measurements,
    )

    text = active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_three_day_plan(catalog), ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 16),
    )

    assert (
        "- 16/11 (segunda): 1/1 exercício, versão completa, impressão 2\n"
        "  Check-in: sono 4/5, energia 3/5, dor 2/10 (ombro, direito)\n"
        "  Fechamento: esforço 7/10, sem dor\n"
        "  Feedback do aluno: «não achei o bosu, por isso não fiz o equilíbrio.»"
    ) in text


def test_wellness_links_to_the_session_by_the_local_day(catalog: Catalog) -> None:
    """A ligação das medições à sessão é pelo dia local do fuso do projeto:
    treino às 23:30 e check-in às 20:00 do mesmo dia são o mesmo treino em
    ``America/Sao_Paulo`` — em UTC seriam dias diferentes e a linha sumiria."""
    routine = Routine.model_validate(_fixture("routine.json"))
    treino = session(
        19, datetime.combine(date(2026, 10, 26), time(23, 30), tzinfo=TZ)
    )
    logs = [log(treino.id, SQUAT_ID, when=treino.datetime_start, reps=10, rir=2, weight=60)]
    wger = _fake_wger(
        routine,
        _fixture("routine-structure.json"),
        [treino],
        logs,
        measurement_categories=_wellness_categories(),
        measurements={
            SONO_CAT: [_wellness_measurement(SONO_CAT, 20, 0, date(2026, 10, 26), 4, "pre")]
        },
    )

    text = active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_three_day_plan(catalog), ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 1),
    )

    assert "  Check-in: sono 4/5" in text


def test_service_puts_the_text_loads_of_the_logs_in_the_text(catalog: Catalog) -> None:
    """A carga em texto das séries que o serviço já lê entra no resumo: a
    frase de ``describe_text_loads`` sob a linha do exercício, com a inicial
    maiúscula."""
    routine = Routine.model_validate(_fixture("routine.json"))
    treino = session(19, at(START))
    logs = [
        log(treino.id, SQUAT_ID, when=treino.datetime_start, reps=10, weight_text="elástico verde")
    ]

    text = active_progress_text(
        _fake_wger(routine, _fixture("routine-structure.json"), [treino], logs),
        FakeActiveStore(ActiveVersion(_three_day_plan(catalog), ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 1),
    )

    assert (
        "- Agachamento livre com barra: 1 treino, 1/3 séries\n"
        "  Carga em texto: «elástico verde»"
    ) in text


def _lunge_side_wger(
    catalog: Catalog, treino: WorkoutSession, logs: list[WorkoutLog]
) -> tuple[FakeWger, FakeActiveStore]:
    """O leitor de mentira com a rotina de lados do afundo (31 esquerda,
    32 direita) e o banco com o plano só dele, como nos casos de pareamento."""
    routine = Routine.model_validate(_fixture("routine.json"))
    uuids_by_id = {LUNGE: LUNGE_ID, **{uuid: local for local, uuid in WGER_IDS.items()}}
    wger = FakeWger(routine, _side_and_swap_structure(), [treino], logs, uuids_by_id)
    return wger, FakeActiveStore(ActiveVersion(_lunge_only_plan(catalog), ROUTINE_ID))


def test_the_text_load_of_the_right_side_entry_survives_the_pairing(
    catalog: Catalog,
) -> None:
    """A carga em texto vem das séries lidas, não das juntadas: a anotação
    está na entrada da direita e o pareamento conserva os campos da
    esquerda — a linha do exercício não pode perder a anotação por isso."""
    treino = session(19, at(START))
    wger, store = _lunge_side_wger(
        catalog,
        treino,
        [
            log(treino.id, LUNGE_ID, when=at(START).replace(minute=0), slot_entry=31, reps=8),
            log(
                treino.id,
                LUNGE_ID,
                when=at(START).replace(minute=1),
                slot_entry=32,
                reps=10,
                weight_text="faixa azul",
            ),
        ],
    )

    text = active_progress_text(wger, store, catalog, today=date(2026, 11, 1))

    assert (
        "- Agachamento em passada com halteres: 1 treino, 1/1 série\n"
        "  Lados: esquerda 8,0 · direita 10,0 rep por série (esquerda 20% abaixo)\n"
        "  Carga em texto: «faixa azul»"
    ) in text


def test_the_text_load_of_an_unpaired_side_log_stays_in_the_balance(
    catalog: Catalog,
) -> None:
    """A série de lado sem par sai da contagem de séries, mas a anotação de
    carga que ela carrega continua no balanço do exercício: a pessoa
    escreveu, a IA lê."""
    treino = session(19, at(START))
    wger, store = _lunge_side_wger(
        catalog,
        treino,
        [
            log(
                treino.id,
                LUNGE_ID,
                when=at(START).replace(minute=1),
                slot_entry=32,
                reps=10,
                weight_text="faixa azul",
            )
        ],
    )

    text = active_progress_text(wger, store, catalog, today=date(2026, 11, 1))

    assert (
        "- Agachamento em passada com halteres: 0 treinos, 0/1 séries\n"
        "  Lados: esquerda — · direita 10,0 rep por série (sem comparação); 1 série sem par\n"
        "  Carga em texto: «faixa azul»"
    ) in text


def test_both_sides_with_text_loads_keep_the_last_of_the_session(
    catalog: Catalog,
) -> None:
    """Os dois lados com textos diferentes na mesma sessão: vale o último
    texto da sessão, como o README promete — a frase é por exercício e
    sessão, sem carga por lado (decisão do arquiteto de 18/11/2026)."""
    treino = session(19, at(START))
    wger, store = _lunge_side_wger(
        catalog,
        treino,
        [
            log(
                treino.id,
                LUNGE_ID,
                when=at(START).replace(minute=0),
                slot_entry=31,
                reps=8,
                weight_text="faixa verde",
            ),
            log(
                treino.id,
                LUNGE_ID,
                when=at(START).replace(minute=1),
                slot_entry=32,
                reps=10,
                weight_text="faixa azul",
            ),
        ],
    )

    text = active_progress_text(wger, store, catalog, today=date(2026, 11, 1))

    assert (
        "- Agachamento em passada com halteres: 1 treino, 1/1 série\n"
        "  Lados: esquerda 8,0 · direita 10,0 rep por série (esquerda 20% abaixo)\n"
        "  Carga em texto: «faixa azul»"
    ) in text
    assert "faixa verde" not in text


def test_a_failing_wellness_read_leaves_the_summary_without_those_lines(
    catalog: Catalog, caplog: pytest.LogCaptureFixture
) -> None:
    """A leitura das medições caiu (rede fora): o resumo sai inteiro, sem as
    linhas de check-in e de fechamento, e a falha vira um evento de aviso no
    logging do projeto — spec › Observabilidade, «logs em JSON» — e não um
    print em stderr: gerar o plano não para por causa dela."""
    routine = Routine.model_validate(_fixture("routine.json"))
    treino = session(19, at(START), notes="treino feito mesmo com a rede fora")
    logs = [log(treino.id, SQUAT_ID, when=treino.datetime_start, reps=10, rir=2, weight=60)]
    wger = _fake_wger(
        routine,
        _fixture("routine-structure.json"),
        [treino],
        logs,
        wellness_error=RuntimeError("wger fora do ar"),
    )

    with caplog.at_level(logging.WARNING):
        text = active_progress_text(
            wger,
            FakeActiveStore(ActiveVersion(_three_day_plan(catalog), ROUTINE_ID)),
            catalog,
            today=date(2026, 11, 1),
        )

    assert "- 26/10 (segunda): 1/1 exercício" in text
    assert "  Feedback do aluno: «treino feito mesmo com a rede fora»" in text
    assert "  Check-in:" not in text
    assert "  Fechamento:" not in text
    warnings = [
        record for record in caplog.records if record.levelno >= logging.WARNING
    ]
    assert len(warnings) == 1
    (record,) = warnings
    assert "não consegui ler o check-in e o fechamento" in record.getMessage()
    assert "wger fora do ar" in record.getMessage()
    # o evento se encaixa no mecanismo do projeto (coach.log): uma linha de
    # JSON com o nível de aviso e a mensagem como evento
    payload = json.loads(JsonFormatter().format(record))
    assert payload["level"] == "WARNING"
    assert "não consegui ler o check-in e o fechamento" in payload["event"]


UNIQUE_WELLNESS_DAY = 990019
UNIQUE_WELLNESS_SLOT = 44425
UNIQUE_WELLNESS_ENTRY = 55525
UNIQUE_WELLNESS_EXERCISE = 990615


def _unique_ids_structure_with_text_load() -> dict[str, Any]:
    """Um dia de treino (ordem 1) com o agachamento numa entrada de ids
    distinguíveis de qualquer número que o texto legítimo carrega."""
    return {
        "days": [
            {
                "id": UNIQUE_WELLNESS_DAY,
                "is_rest": False,
                "order": 1,
                "slots": [
                    {
                        "id": UNIQUE_WELLNESS_SLOT,
                        "entries": [
                            {
                                "id": UNIQUE_WELLNESS_ENTRY,
                                "exercise": UNIQUE_WELLNESS_EXERCISE,
                                "comment": "[completa]",
                            }
                        ],
                    }
                ],
            }
        ]
    }


def test_the_text_still_carries_no_ids(catalog: Catalog) -> None:
    """Privacidade com as linhas novas: wellness e carga em texto no mesmo
    resumo, e nenhum id — de rotina, dia, slot, entrada, sessão, série,
    exercício, categoria ou medição — aparece no texto."""
    routine = Routine.model_validate(_fixture("routine.json"))
    treino = session(UNIQUE_WELLNESS_DAY, at(START))
    logs = [
        log(
            treino.id,
            UNIQUE_WELLNESS_EXERCISE,
            when=treino.datetime_start,
            reps=10,
            slot_entry=UNIQUE_WELLNESS_ENTRY,
            weight_text="elástico verde",
        )
    ]
    sono = [_wellness_measurement(SONO_CAT, 6, 50, START, 4, "pre")]
    uuids_by_id = {
        **{uuid: local_id for local_id, uuid in WGER_IDS.items()},
        SQUAT: UNIQUE_WELLNESS_EXERCISE,
    }
    wger = FakeWger(
        routine,
        _unique_ids_structure_with_text_load(),
        [treino],
        logs,
        uuids_by_id,
        measurement_categories=_wellness_categories(),
        measurements={SONO_CAT: sono},
    )

    text = active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_three_day_plan(catalog), UNIQUE_ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 1),
    )

    assert "  Check-in: sono 4/5" in text
    assert "  Carga em texto: «elástico verde»" in text
    for leaked in (
        str(UNIQUE_ROUTINE_ID),
        str(UNIQUE_WELLNESS_DAY),
        str(UNIQUE_WELLNESS_SLOT),
        str(UNIQUE_WELLNESS_ENTRY),
        str(UNIQUE_WELLNESS_EXERCISE),
        str(treino.id),
        str(logs[0].id),
        str(SONO_CAT),
        str(sono[0].id),
    ):
        assert leaked not in text


def test_a_side_balance_in_seconds_is_written_in_seconds(catalog: Catalog) -> None:
    """O unilateral em segundos (caminhada com halter) sai em «s por série»,
    desde os logs até a frase: esquerda 20 s, direita 30 s."""
    treino = session(19, at(START))
    wger, store = _lunge_side_wger(
        catalog,
        treino,
        [
            log(
                treino.id, LUNGE_ID, when=at(START).replace(minute=0),
                slot_entry=31, reps=20, unit=3,
            ),
            log(
                treino.id, LUNGE_ID, when=at(START).replace(minute=1),
                slot_entry=32, reps=30, unit=3,
            ),
        ],
    )

    text = active_progress_text(wger, store, catalog, today=date(2026, 11, 1))

    assert "  Lados: esquerda 20,0 · direita 30,0 s por série (esquerda 33% abaixo)" in text
    assert "rep por série" not in text


def test_mixed_units_on_the_sides_give_no_comparison(catalog: Catalog) -> None:
    """Esquerda em repetições e direita em segundos, no mesmo exercício: a
    linha diz que não há comparação, sem médias nem lado mais fraco."""
    treino = session(19, at(START))
    wger, store = _lunge_side_wger(
        catalog,
        treino,
        [
            log(
                treino.id, LUNGE_ID, when=at(START).replace(minute=0),
                slot_entry=31, reps=8, unit=1,
            ),
            log(
                treino.id, LUNGE_ID, when=at(START).replace(minute=1),
                slot_entry=32, reps=30, unit=3,
            ),
        ],
    )

    text = active_progress_text(wger, store, catalog, today=date(2026, 11, 1))

    assert "  Lados: unidades diferentes entre as séries (sem comparação)" in text
    assert "abaixo" not in text


def test_a_closing_saved_after_midnight_stays_with_the_workout_that_crossed_it(
    catalog: Catalog,
) -> None:
    """T-154, ponta a ponta: treino de 26/10 23:30 a 27/10 00:30; o esforço
    salvo às 00:20 do dia 27 aparece na linha do treino de 26/10."""
    routine = Routine.model_validate(_fixture("routine.json"))
    treino = session(
        19, datetime.combine(date(2026, 10, 26), time(23, 30), tzinfo=TZ)
    )
    logs = [log(treino.id, SQUAT_ID, when=treino.datetime_start, reps=10, rir=2, weight=60)]
    wger = _fake_wger(
        routine,
        _fixture("routine-structure.json"),
        [treino],
        logs,
        measurement_categories=_wellness_categories(),
        measurements={
            ESFORCO_CAT: [
                _wellness_measurement(ESFORCO_CAT, 0, 20, date(2026, 10, 27), 7, "post")
            ]
        },
    )

    text = active_progress_text(
        wger,
        FakeActiveStore(ActiveVersion(_three_day_plan(catalog), ROUTINE_ID)),
        catalog,
        today=date(2026, 11, 1),
    )

    assert "  Fechamento: esforço 7/10" in text
