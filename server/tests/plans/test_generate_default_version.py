"""A geração padrão usa o prompt ``v10`` (T-189): o caminho sem ``prompt_version`` tem prova.

O T-088 trocou o padrão do planejador para o ``v6``, o T-171 para o ``v8``, porque o plano novo
tem de sair em sequência de treinos, o T-173 para o ``v9``, que ensina a conta medida, e o
T-189 para o ``v10``, que acrescenta a ênfase do corpo do perfil
(``PROMPT_VERSION`` em ``coach/planner/planner.py``), mas ``test_generate.py`` compara a
versão gravada com a própria constante: se a constante mudar por engano, o teste segue verde.
Aqui o esperado é o **literal** de fonte independente (a spec §Camada de IA ›
Prompts e os arquivos ``prompts/planner_v*.md``), não a constante.

O que se exige do caminho padrão:
- a ``plan_version`` gravada registra ``v10``;
- o prompt de sistema enviado ao LLM é o do ``v10`` (traz o plano em sequência de treinos, sem
  dia da semana, e, como o ``v6``, tem «Quando o plano volta
  com erros» e não tem «Erros da tentativa anterior», que era do ``v5``);
- com plano aprovado em vigor, o texto do progresso lido do wger entra no prompt;
- sem plano aprovado, o prompt traz a frase de sem histórico e o wger não é aberto.

O wger é a fronteira (leitor falso, em memória, copiado de
``tests/planner/test_v5_generate.py``); o banco do Coach é o ``FakePlanStore`` e
o LLM é o de respostas gravadas de ``tests/plans/conftest.py``. Tudo sem rede.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any
from uuid import UUID

from coach.catalog import Catalog
from coach.plans import generate_plan
from coach.profile.model import AthleteProfile
from coach.wger.models import Routine, WorkoutLog, WorkoutSession
from tests.plans.conftest import FakePlanStore

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "wger"
ROUTINE_ID = 7
SQUAT = UUID("ba481fe3-f2f7-4165-979f-c7d6bddd3c61")  # Agachamento livre com barra (catálogo mini)
SQUAT_WGER_ID = 615

#: Seções que distinguem o ``v6`` do ``v5`` (prompts/planner_v6.md:345 e planner_v5.md:302).
V6_SECTION = "Quando o plano volta com erros"
V5_SECTION = "Erros da tentativa anterior"
#: A regra que só o ``v8`` tem: o plano em sequência (prompts/planner_v8.md:108).
V8_SEQUENCE_RULE = "O plano é uma sequência de treinos, sem dia da semana."

#: A frase de sem histórico da spec (§Camada de IA › Prompts).
NO_HISTORY = "Sem histórico de treino neste plano."

#: O cabeçalho do resumo de progresso que o T-071 monta do wger falso.
PROGRESS_HEADING = "Progresso no plano iniciado em 26/10/2026"


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeWger:
    """O que o resumo de progresso lê do wger; conta aberturas e leituras."""

    def __init__(self) -> None:
        self.opens = 0
        self.reads = 0

    def __enter__(self) -> FakeWger:
        self.opens += 1
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def _read(self) -> None:
        self.reads += 1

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


def _store_with_active_plan() -> FakePlanStore:
    """O store com o plano de exemplo aprovado e em vigor na rotina 7 do wger."""
    from coach.domain.plan import example_plan

    store = FakePlanStore()
    version_id = store.create_version(
        status="aprovado",
        plan=example_plan(),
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


def _system(spy: Any) -> str:
    """O prompt de sistema da 1ª chamada ao LLM falso."""
    return str(spy.calls[0]["messages"][0]["content"])


def test_default_generation_records_v10(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store: FakePlanStore,
    profile_yaml: str,
) -> None:
    # o literal «v10», não a constante: se PROMPT_VERSION mudar por engano, este teste fica vermelho
    result = generate_plan(profile, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml)

    assert result.ok is True
    version = store.get_version(result.version_id)
    assert version.status == "proposto"
    assert version.prompt_version == "v10"


def test_default_generation_sends_the_v10_system_prompt(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store: FakePlanStore,
    profile_yaml: str,
) -> None:
    # o sistema enviado é o do v10: o plano em sequência e a seção da nova tentativa, sem a do v5
    spy = llm("valido")
    generate_plan(profile, catalog, store=store, llm=spy, yaml_text=profile_yaml)

    system = _system(spy)
    assert V8_SEQUENCE_RULE in system
    assert V6_SECTION in system
    assert V5_SECTION not in system


def test_default_generation_reads_progress_of_the_approved_plan(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    profile_yaml: str,
) -> None:
    # com plano aprovado em vigor, o progresso lido do wger falso vai no prompt do padrão
    spy = llm("valido")
    wger = FakeWger()
    result = generate_plan(
        profile,
        catalog,
        store=_store_with_active_plan(),
        llm=spy,
        wger=wger,
        yaml_text=profile_yaml,
    )

    assert result.ok is True
    assert PROGRESS_HEADING in _system(spy)
    assert wger.reads > 0


def test_default_generation_without_approved_plan_does_not_open_wger(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    profile_yaml: str,
) -> None:
    # sem plano aprovado, a frase de sem histórico entra no prompt e o wger não é aberto
    spy = llm("valido")
    wger = FakeWger()
    result = generate_plan(
        profile,
        catalog,
        store=FakePlanStore(),
        llm=spy,
        wger=wger,
        yaml_text=profile_yaml,
    )

    assert result.ok is True
    assert NO_HISTORY in _system(spy)
    assert wger.opens == 0
    assert wger.reads == 0
