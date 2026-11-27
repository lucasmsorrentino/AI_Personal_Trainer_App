"""Suíte do caso de uso do plano (T-026): sem rede e sem banco de verdade.

O LLM usa as mesmas respostas gravadas do planejador (``tests/planner/respostas``);
o banco do Coach é um :class:`FakePlanStore` em memória; o wger é um transporte
httpx em memória (:class:`InMemoryWger`) que cria rotinas de verdade, com ids e
aninhamento, registra cada chamada e pode falhar no N-ésimo slot. O snapshot
fica num repositório falso que anota a ordem dos eventos na mesma linha do
tempo do transporte.
"""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from coach.catalog import Catalog, load_catalog
from coach.domain.plan import MesocyclePlan, example_plan
from coach.llm import LlmResponse, ReplayLlm
from coach.plans.approve import PlanError
from coach.plans.store import PlanStore, PlanVersionInfo, VersionNotFound
from coach.profile.model import AthleteProfile
from coach.wger import RoutineSnapshotRecord, WgerClient, WgerCredentials

REPO = Path(__file__).resolve().parents[2]
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"
RESPONSES = REPO / "tests" / "planner" / "respostas"

BASE_URL = "http://wger.test"

BASE_PROFILE: dict[str, Any] = {
    "idade": 41,
    "altura_cm": 183,
    "experiencia": "intermediario",
    "objetivos": {"forca_geral": 5, "equilibrio": 4, "recomposicao_corporal": 2},
    "treinos_por_semana": 3,
    "minutos_por_sessao": 70,
    "equipamentos": [
        "barra",
        "anilhas",
        "rack",
        "banco",
        "halteres",
        "kettlebell",
        "barra_fixa",
        "elastico",
        # T-052: a polia acompanha as alternativas do exemplo no catálogo mini.
        "polia",
    ],
    "incremento_anilha_kg": 1.25,
    "incremento_halter_kg": 2.0,
}

PROFILE_YAML = "idade: 41\naltura_cm: 183\nexperiencia: intermediario\n"

#: Rotina anterior no wger: começa numa segunda e acaba numa sexta (T-026, overlap).
PREVIOUS_ROUTINE_ID = 7


class SpyLlm:
    """``ReplayLlm`` que guarda as mensagens e o schema de cada chamada."""

    def __init__(self, *names: str) -> None:
        self._replay = ReplayLlm(*names, fixtures=RESPONSES)
        self.calls: list[dict[str, Any]] = []

    def complete(
        self,
        alias: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        self.calls.append({"alias": alias, "messages": messages, "schema": schema})
        return self._replay.complete(alias, messages, schema)


class FakePlanStore:
    """PlanStore em memória: mesmas regras de status do real, sem Postgres.

    ``fail_mark_failed`` faz o registro de «falhou» levantar esse erro, como o
    banco fora do ar no meio da aprovação.
    """

    def __init__(self) -> None:
        self.profiles: list[tuple[str, dict[str, Any]]] = []
        self.profiles_by_id: dict[UUID, dict[str, Any]] = {}
        self.versions: dict[UUID, PlanVersionInfo] = {}
        self.calls: dict[UUID, list[Any]] = {}
        self.fail_mark_failed: Exception | None = None
        self._lock = threading.Lock()

    @contextmanager
    def lock(self) -> Iterator[None]:
        if not self._lock.acquire(blocking=False):
            raise PlanError(
                "Já existe uma aprovação ou rejeição de plano em andamento; "
                "aguarde ela terminar antes de tentar de novo."
            )
        try:
            yield
        finally:
            self._lock.release()

    def save_profile(self, yaml_sha256: str, data: dict[str, Any]) -> UUID:
        profile_id = uuid4()
        self.profiles.append((yaml_sha256, data))
        self.profiles_by_id[profile_id] = dict(data)
        return profile_id

    def create_version(
        self,
        *,
        status: str,
        plan: MesocyclePlan | None,
        justification: str | None,
        llm_alias: str,
        llm_model: str,
        prompt_version: str,
        attempts: int,
        reason: str | None,
        athlete_profile_id: UUID,
    ) -> UUID:
        version_id = uuid4()
        self.versions[version_id] = PlanVersionInfo(
            id=version_id,
            status=status,
            plan=plan,
            justification=justification,
            wger_routine_id=None,
            llm_alias=llm_alias,
            llm_model=llm_model,
            prompt_version=prompt_version,
            attempts=attempts,
            reason=reason,
            athlete_profile_id=athlete_profile_id,
        )
        return version_id

    def save_calls(self, plan_version_id: UUID, records: Sequence[Any]) -> None:
        self.calls.setdefault(plan_version_id, []).extend(records)

    def get_version(self, version_id: UUID) -> PlanVersionInfo:
        if version_id not in self.versions:
            raise VersionNotFound(f"versão {version_id} não existe")
        return self.versions[version_id]

    def get_profile(self, profile_id: UUID) -> dict[str, Any] | None:
        return self.profiles_by_id.get(profile_id)

    def active_version(self) -> PlanVersionInfo | None:
        for version in self.versions.values():
            if version.status == "ativo":
                return version
        return None

    def count_versions_with_routine(self) -> int:
        return sum(1 for v in self.versions.values() if v.wger_routine_id is not None)

    def activate(
        self,
        version_id: UUID,
        *,
        wger_routine_id: int,
        close_version_id: UUID | None = None,
    ) -> None:
        self.versions[version_id] = replace(
            self.versions[version_id], status="ativo", wger_routine_id=wger_routine_id
        )
        if close_version_id is not None:
            self.versions[close_version_id] = replace(
                self.versions[close_version_id], status="encerrado"
            )

    def mark_failed(self, version_id: UUID, reason: str) -> None:
        if self.fail_mark_failed is not None:
            raise self.fail_mark_failed
        self.versions[version_id] = replace(
            self.versions[version_id], status="falhou", reason=reason
        )

    def reject(self, version_id: UUID, reason: str) -> None:
        self.versions[version_id] = replace(
            self.versions[version_id], status="rejeitado", reason=reason
        )


class FakeSnapshotRepository:
    """Repositório de snapshot em memória que anota a ordem dos eventos."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.records: list[RoutineSnapshotRecord] = []

    def save(self, records: Sequence[RoutineSnapshotRecord]) -> list[UUID]:
        self.events.append("snapshot")
        self.records.extend(records)
        return [uuid4() for _ in records]


class InMemoryWger:
    """wger 2.7 falso em memória: cria rotinas de verdade e loga cada chamada.

    ``fail_on_slot`` devolve HTTP 500 no N-ésimo POST de slot, para a suíte
    exercitar a falha no meio da aprovação. ``lose_patch_response`` aplica o N-ésimo
    PATCH e perde a resposta (``httpx.ReadTimeout``); ``fail_reads_after_patch`` faz
    toda leitura depois do primeiro PATCH ficar sem resposta; ``edit_before_snapshot``
    muda a rotina direto no wger na primeira leitura da estrutura dela, entre a
    listagem e o snapshot.
    """

    def __init__(self, exercises: Mapping[UUID, int], events: list[str] | None = None) -> None:
        self.exercises = dict(exercises)
        self.calls: list[dict[str, Any]] = []
        self.events: list[str] = events if events is not None else []
        self.routines: dict[int, dict[str, Any]] = {}
        self._seeded_ids: set[int] = set()
        self.fail_on_slot: int | None = None
        self.fail_on_patch: int | None = None
        self.lose_patch_response: int | None = None
        self.fail_reads_after_patch = False
        self.edit_before_snapshot: dict[int, dict[str, Any]] = {}
        self._slot_count = 0
        self._patch_count = 0
        self._next_id = 100
        self._lock = threading.Lock()

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def seed_routine(
        self, routine_id: int, *, name: str, start: str, end: str
    ) -> None:
        """Rotina que já existia no wger (a anterior, nunca editada)."""
        self._seeded_ids.add(routine_id)
        self._next_id = max(self._next_id, routine_id + 1)
        self.routines[routine_id] = {
            "id": routine_id,
            "name": name,
            "description": "",
            "start": start,
            "end": end,
            "fit_in_week": False,
            "is_template": False,
            "is_public": False,
            "created": "2026-10-26T03:39:19-03:00",
            "days": [],
        }

    def new_routines(self) -> list[dict[str, Any]]:
        """Rotinas criadas pelas chamadas do teste (as semeadas ficam de fora)."""
        return [r for rid, r in self.routines.items() if rid not in self._seeded_ids]

    # --- transporte -------------------------------------------------------------

    def _handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        if path == "/allauth/app/v1/auth/login":
            return httpx.Response(
                200, json={"status": 200, "meta": {"access_token": "a1", "refresh_token": "r1"}}
            )
        if path == "/allauth/app/v1/tokens/refresh":
            return httpx.Response(
                200, json={"status": 200, "data": {"access_token": "a2", "refresh_token": "r2"}}
            )
        body = json.loads(request.content) if request.content else {}
        with self._lock:
            self.events.append(f"{method} {path}")
            self.calls.append({"method": method, "path": path, "json": body})
            if method == "GET" and self.fail_reads_after_patch and self._patch_count:
                raise httpx.ReadTimeout("leitura simulada sem resposta", request=request)
            handler = {
                ("GET", "/api/v2/exercise/"): self._list_exercises,
                ("GET", "/api/v2/routine/"): self._list_routines,
                ("POST", "/api/v2/routine/"): self._create_routine,
                ("POST", "/api/v2/day/"): self._create_day,
                ("POST", "/api/v2/slot/"): self._create_slot,
                ("POST", "/api/v2/slot-entry/"): self._create_slot_entry,
            }
            action = handler.get((method, path))
            if action is not None:
                return action(body)
            if match := (self._routine_match(path)):
                routine_id = int(match.group(1))
                if method == "GET" and path.endswith("/structure/"):
                    return self._structure(routine_id)
                if method == "GET":
                    return self._routine(routine_id)
                if method == "PATCH":
                    response = self._update_routine(routine_id, body)
                    if self._patch_count == self.lose_patch_response:
                        raise httpx.ReadTimeout("resposta simulada perdida", request=request)
                    return response
            if config := (self._config_match(path, method)):
                return self._create_config(config, body)
            return httpx.Response(404, json={"detail": f"rota não mapeada: {method} {path}"})

    @staticmethod
    def _trim_id(path: str) -> str:
        """``/api/v2/routine/101/`` → ``/api/v2/routine/`` para achar o handler."""
        parts = path.strip("/").split("/")
        if len(parts) == 4 and parts[3]:
            parts = parts[:3]
        return "/" + "/".join(parts) + "/"

    @staticmethod
    def _routine_match(path: str) -> Any:
        import re

        return re.fullmatch(r"/api/v2/routine/(\d+)/?(structure/)?", path)

    @staticmethod
    def _config_match(path: str, method: str) -> str | None:
        if method != "POST" or not path.endswith("-config/"):
            return None
        return path[len("/api/v2/") : -len("-config/")]

    # --- leituras ---------------------------------------------------------------

    def _list_exercises(self, _body: dict[str, Any]) -> httpx.Response:
        results = [{"id": local, "uuid": str(key)} for key, local in self.exercises.items()]
        return httpx.Response(
            200, json={"count": len(results), "next": None, "previous": None, "results": results}
        )

    def _list_routines(self, _body: dict[str, Any]) -> httpx.Response:
        results = list(self.routines.values())
        return httpx.Response(
            200, json={"count": len(results), "next": None, "previous": None, "results": results}
        )

    def _routine(self, routine_id: int) -> httpx.Response:
        routine = self.routines.get(routine_id)
        if routine is None:
            return httpx.Response(404, json={"detail": "rotina não existe"})
        return httpx.Response(200, json=routine)

    def _structure(self, routine_id: int) -> httpx.Response:
        import copy

        routine = self.routines.get(routine_id)
        if routine is None:
            return httpx.Response(404, json={"detail": "rotina não existe"})
        routine.update(self.edit_before_snapshot.pop(routine_id, {}))
        # Como o wger 2.7 (``tests/fixtures/wger/routine-structure.json``): os campos
        # da rotina, com início e fim, e os dias aninhados.
        structure = {
            key: copy.deepcopy(value)
            for key, value in routine.items()
            if key not in ("is_template", "is_public")
        }
        return httpx.Response(200, json=structure)

    # --- escritas ---------------------------------------------------------------

    def _create_routine(self, body: dict[str, Any]) -> httpx.Response:
        routine_id = self._next_id
        self._next_id += 1
        routine = {"id": routine_id, "created": "2026-11-08T20:00:00-03:00", "days": [], **body}
        self.routines[routine_id] = routine
        return httpx.Response(201, json=routine)

    def _create_day(self, body: dict[str, Any]) -> httpx.Response:
        routine = self.routines.get(body.get("routine"))
        if routine is None:
            return httpx.Response(400, json={"routine": ["rotina inexistente"]})
        day_id = self._next_id
        self._next_id += 1
        day = {"id": day_id, "slots": [], **body}
        routine["days"].append(day)
        return httpx.Response(201, json=day)

    def _create_slot(self, body: dict[str, Any]) -> httpx.Response:
        day = self._find_day(body.get("day"))
        if day is None:
            return httpx.Response(400, json={"day": ["dia inexistente"]})
        self._slot_count += 1
        if self.fail_on_slot is not None and self._slot_count == self.fail_on_slot:
            return httpx.Response(500, json={"detail": "erro simulado no wger"})
        slot_id = self._next_id
        self._next_id += 1
        slot = {"id": slot_id, "entries": [], **body}
        day["slots"].append(slot)
        return httpx.Response(201, json=slot)

    def _create_slot_entry(self, body: dict[str, Any]) -> httpx.Response:
        slot = self._find_slot(body.get("slot"))
        if slot is None:
            return httpx.Response(400, json={"slot": ["slot inexistente"]})
        entry_id = self._next_id
        self._next_id += 1
        entry = {"id": entry_id, "configs": [], **body}
        slot["entries"].append(entry)
        return httpx.Response(201, json=entry)

    def _create_config(self, kind: str, body: dict[str, Any]) -> httpx.Response:
        entry = self._find_entry(body.get("slot_entry"))
        if entry is None:
            return httpx.Response(400, json={"slot_entry": ["entrada inexistente"]})
        config_id = self._next_id
        self._next_id += 1
        entry["configs"].append({"id": config_id, **body})
        return httpx.Response(201, json={"id": config_id, **body})

    def _update_routine(self, routine_id: int, body: dict[str, Any]) -> httpx.Response:
        routine = self.routines.get(routine_id)
        if routine is None:
            return httpx.Response(404, json={"detail": "rotina não existe"})
        self._patch_count += 1
        if self.fail_on_patch is not None and self._patch_count == self.fail_on_patch:
            return httpx.Response(500, json={"detail": "erro simulado no PATCH do wger"})
        routine.update(body)
        return httpx.Response(200, json=routine)

    def _find_day(self, day_id: Any) -> dict[str, Any] | None:
        for routine in self.routines.values():
            for day in routine["days"]:
                if day["id"] == day_id:
                    return day
        return None

    def _find_slot(self, slot_id: Any) -> dict[str, Any] | None:
        for routine in self.routines.values():
            for day in routine["days"]:
                for slot in day["slots"]:
                    if slot["id"] == slot_id:
                        return slot
        return None

    def _find_entry(self, entry_id: Any) -> dict[str, Any] | None:
        for routine in self.routines.values():
            for day in routine["days"]:
                for slot in day["slots"]:
                    for entry in slot["entries"]:
                        if entry["id"] == entry_id:
                            return entry
        return None


# --- fixtures -------------------------------------------------------------------


@pytest.fixture(autouse=True)
def no_network_or_recording(monkeypatch: pytest.MonkeyPatch) -> None:
    """O caso de uso nunca abre socket nos testes e nunca grava fixture."""

    def blocked_socket(*args: object, **kwargs: object) -> socket.socket:
        raise RuntimeError("teste do plano tentou abrir socket; a suíte roda sem rede")

    monkeypatch.setattr(socket, "socket", blocked_socket)
    monkeypatch.delenv("COACH_LLM_GRAVAR", raising=False)


@pytest.fixture
def profile() -> AthleteProfile:
    """Perfil completo com o qual o plano de exemplo passa nas 3 camadas."""
    return AthleteProfile.model_validate(BASE_PROFILE)


@pytest.fixture
def profile_yaml() -> str:
    """O texto do ``profile.yaml`` de teste, para o hash do snapshot do perfil."""
    return PROFILE_YAML


@pytest.fixture
def catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


@pytest.fixture
def llm() -> type[SpyLlm]:
    """Fábrica do cliente gravado: um nome de resposta por chamada, em ordem."""
    return SpyLlm


@pytest.fixture
def store() -> FakePlanStore:
    return FakePlanStore()


def create_version(
    store: PlanStore,
    status: str,
    *,
    wger_routine_id: int | None = None,
    plan: MesocyclePlan | None = None,
) -> UUID:
    """Uma versão de plano no store falso, com o plano de exemplo.

    A versão nasce «proposto» e, quando o pedido é «ativo», passa pelo
    ``activate`` com a rotina do wger — o mesmo caminho da aprovação de verdade.
    """
    profile_id = store.save_profile("hash-de-teste", {"idade": 41})
    plan = plan if plan is not None else example_plan()
    version_id = store.create_version(
        status="proposto",
        plan=plan,
        justification=plan.rationale,
        llm_alias="planner",
        llm_model="zai/glm-5.3",
        prompt_version="v1",
        attempts=1,
        reason=None,
        athlete_profile_id=profile_id,
    )
    if status == "ativo":
        assert wger_routine_id is not None, "versão ativa semeada precisa de rotina"
        store.activate(version_id, wger_routine_id=wger_routine_id)
    return version_id


@dataclass(frozen=True)
class Scenario:
    """A rotina anterior encerrando e a proposta a aprovar."""

    previous_id: UUID
    proposed_id: UUID


def _version_pair(store: FakePlanStore) -> Scenario:
    previous = create_version(store, "ativo", wger_routine_id=PREVIOUS_ROUTINE_ID)
    proposed = create_version(store, "proposto")
    return Scenario(previous_id=previous, proposed_id=proposed)


@pytest.fixture
def scenario(store: FakePlanStore, in_memory_wger: InMemoryWger) -> Scenario:
    """Versão anterior ativa (rotina 7 no wger, já fora do período) + proposta."""
    in_memory_wger.seed_routine(
        PREVIOUS_ROUTINE_ID,
        name="Mesociclo 1 · 02/11/2026",
        start="2026-11-02",
        end="2026-11-06",
    )
    return _version_pair(store)


@pytest.fixture
def scenario_overlap(store: FakePlanStore, in_memory_wger: InMemoryWger) -> Scenario:
    """Versão anterior ativa na rotina 7, que ainda vale até sexta 13/11/2026."""
    in_memory_wger.seed_routine(
        PREVIOUS_ROUTINE_ID,
        name="Mesociclo 1 · 02/11/2026",
        start="2026-11-02",
        end="2026-11-13",
    )
    return _version_pair(store)


@pytest.fixture
def proposed_version(store: FakePlanStore) -> UUID:
    return create_version(store, "proposto")


@pytest.fixture
def events() -> list[str]:
    """Linha do tempo compartilhada entre o wger falso e o snapshot falso."""
    return []


@pytest.fixture
def snapshots(events: list[str]) -> FakeSnapshotRepository:
    return FakeSnapshotRepository(events)


@pytest.fixture
def in_memory_wger(catalog: Catalog, events: list[str]) -> InMemoryWger:
    ids = {entry.uuid: index for index, entry in enumerate(catalog.entries, start=1)}
    return InMemoryWger(ids, events=events)


@pytest.fixture
def client(
    in_memory_wger: InMemoryWger, snapshots: FakeSnapshotRepository
) -> Iterator[WgerClient]:
    with WgerClient(
        BASE_URL,
        WgerCredentials("atleta", "senha-de-teste-nao-vaza"),
        snapshots=snapshots,
        transport=in_memory_wger.transport,
    ) as gateway:
        yield gateway
