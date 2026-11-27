"""``coach plano gerar`` com o v5 (T-073): o progresso entra, e ler o progresso nunca impede gerar.

O wger é a fronteira (um leitor falso, em memória) e o banco do Coach é o
``FakePlanStore`` da suíte do plano; o planejador, o resumo de progresso e o
prompt rodam de verdade, com a resposta gravada do LLM.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from coach.catalog import Catalog
from coach.plans import generate_plan
from coach.profile.model import AthleteProfile
from coach.wger.errors import WgerError
from coach.wger.models import Routine, WorkoutLog, WorkoutSession
from tests.plans.conftest import FakePlanStore

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "wger"
ROUTINE_ID = 7
SQUAT = UUID("ba481fe3-f2f7-4165-979f-c7d6bddd3c61")  # Agachamento livre com barra (catálogo mini)
SQUAT_WGER_ID = 615

UNAVAILABLE = "Progresso indisponível nesta geração."
NO_HISTORY = "Sem histórico de treino neste plano."


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeWger:
    """O que o resumo de progresso lê do wger; ``fail`` faz a leitura levantar erro."""

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.reads = 0

    def __enter__(self) -> FakeWger:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def _read(self) -> None:
        self.reads += 1
        if self.fail:
            raise WgerError("wger fora do ar", status_code=503)

    def get_routine(self, routine_id: int) -> Routine:
        self._read()
        return Routine.model_validate(_fixture("routine.json"))

    def get_routine_structure(self, routine_id: int) -> dict[str, Any]:
        self._read()
        structure: dict[str, Any] = _fixture("routine-structure.json")
        return structure

    def list_sessions(self, routine_id: int) -> list[WorkoutSession]:
        self._read()
        return [WorkoutSession.model_validate(_fixture("workoutsession.json"))]

    def list_logs(
        self,
        routine_id: int,
        sessions: Sequence[WorkoutSession],
        *,
        expected_series_by_session: Mapping[UUID, int],
    ) -> list[WorkoutLog]:
        self._read()
        return [WorkoutLog.model_validate(_fixture("workoutlog-vinculado.json"))]

    def exercise_ids_by_uuid(self) -> dict[UUID, int]:
        self._read()
        return {SQUAT: SQUAT_WGER_ID}


def _store_with_active_plan(plan: Any) -> FakePlanStore:
    store = FakePlanStore()
    version_id = store.create_version(
        status="aprovado",
        plan=plan,
        justification=None,
        llm_alias="planner",
        llm_model="zai/glm-5.3",
        prompt_version="v4",
        attempts=1,
        reason=None,
        athlete_profile_id=store.save_profile("x", {}),
    )
    store.activate(version_id, wger_routine_id=ROUTINE_ID)
    return store


def _active_plan() -> Any:
    from coach.domain.plan import example_plan

    return example_plan()


def _system(spy: Any) -> str:
    return str(spy.calls[0]["messages"][0]["content"])


def test_with_an_approved_plan_the_progress_text_goes_into_the_prompt(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    wger = FakeWger()
    generate_plan(
        perfil,
        catalogo,
        store=_store_with_active_plan(_active_plan()),
        llm=spy,
        wger=wger,
        prompt_version="v5",
    )
    assert "Progresso no plano iniciado em 26/10/2026" in _system(spy)
    assert UNAVAILABLE not in _system(spy)
    assert wger.reads > 0


def test_without_an_approved_plan_the_prompt_says_there_is_no_history_and_wger_is_not_read(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    wger = FakeWger()
    generate_plan(
        perfil, catalogo, store=FakePlanStore(), llm=spy, wger=wger, prompt_version="v5"
    )
    assert NO_HISTORY in _system(spy)
    assert wger.reads == 0


def test_when_reading_wger_fails_the_generation_goes_on_with_a_warning(
    perfil: AthleteProfile,
    catalogo: Catalog,
    llm: Callable[..., Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    spy = llm("valido")
    store = _store_with_active_plan(_active_plan())
    result = generate_plan(
        perfil,
        catalogo,
        store=store,
        llm=spy,
        wger=FakeWger(fail=True),
        prompt_version="v5",
    )
    assert result.ok is True  # ler o progresso nunca impede gerar
    assert UNAVAILABLE in _system(spy)
    assert "Progresso" in caplog.text  # o aviso vai para o log do projeto


def test_the_generated_version_records_the_prompt_version_it_used(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    store = FakePlanStore()
    result = generate_plan(
        perfil, catalogo, store=store, llm=llm("valido"), wger=FakeWger(), prompt_version="v5"
    )
    assert store.get_version(result.version_id).prompt_version == "v5"
    assert "prompt v5" in result.summary


def test_with_the_v4_the_progress_is_not_read_and_nothing_warns(
    perfil: AthleteProfile,
    catalogo: Catalog,
    llm: Callable[..., Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    wger = FakeWger(fail=True)
    result = generate_plan(
        perfil,
        catalogo,
        store=_store_with_active_plan(_active_plan()),
        llm=llm("valido"),
        wger=wger,
        prompt_version="v4",
    )
    assert result.ok is True
    assert wger.reads == 0
    assert capsys.readouterr().err == ""
