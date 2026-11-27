"""Cliente do wger: leitura livre; escrita só numa :class:`WriteSession`.

Duas regras do produto viram estrutura aqui (``docs/spec.md`` › «Riscos»):

- **nunca apagar:** não existe método que apague, e o :class:`GuardedTransport`
  recusa DELETE (e PUT/PATCH fora da rota da rotina) antes da rede;
- **snapshot antes de escrever:** :meth:`WgerClient.begin_write` lê a estrutura
  completa de cada rotina afetada, grava os snapshots e só então devolve a
  sessão. A sessão não nasce por outro caminho.

A sessão cria rotina, dia, slot, entrada e config, e só pendura um filho em pai
criado nela mesma; atualiza nome e datas só de rotina criada nela. Da rotina
anterior, só o fim pode ser antecipado, e só se ela está no snapshot da sessão
(spec › «Modelo de dados», rev. 50).
"""

from collections.abc import Mapping, Sequence
from datetime import date
from types import TracebackType
from typing import Any
from uuid import UUID

import httpx

from coach.wger.auth import TokenManager, WgerCredentials
from coach.wger.errors import (
    WgerAuthError,
    WgerError,
    WgerNotFound,
    WgerUnavailable,
    WgerValidationError,
    WgerWriteRefused,
)
from coach.wger.models import (
    ConfigKind,
    Day,
    DayCreate,
    Exercise,
    IterationConfig,
    IterationConfigCreate,
    Measurement,
    MeasurementCategory,
    Routine,
    RoutineCreate,
    RoutineUpdate,
    Slot,
    SlotCreate,
    SlotEntry,
    SlotEntryCreate,
    WorkoutLog,
    WorkoutSession,
)
from coach.wger.settings import WgerSettings
from coach.wger.snapshots import RoutineSnapshotRecord, SnapshotRepository
from coach.wger.transport import GuardedTransport, check_request

_ROUTINES = "/api/v2/routine/"
_EXERCISES = "/api/v2/exercise/"
_WORKOUT_SESSIONS = "/api/v2/workoutsession/"
_WORKOUT_LOGS = "/api/v2/workoutlog/"
_MEASUREMENT_CATEGORIES = "/api/v2/measurement-category/"
_MEASUREMENTS = "/api/v2/measurement/"
_PAGE_SIZE = 1000

#: Chave privada: só :meth:`WgerClient.begin_write` constrói uma :class:`WriteSession`.
_SESSION_KEY = object()


class WgerClient:
    """Único código do Coach que fala com a API do wger.

    ``snapshots`` é obrigatório para escrever; sem ele o cliente só lê.
    ``transport`` troca o transporte de rede (testes); ele sempre fica por trás
    do :class:`GuardedTransport`.
    """

    def __init__(
        self,
        base_url: str,
        credentials: WgerCredentials,
        *,
        snapshots: SnapshotRepository | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._base_path = httpx.URL(base_url).path.rstrip("/")
        guarded = GuardedTransport(transport or httpx.HTTPTransport(), base_path=self._base_path)
        self._http = httpx.Client(
            base_url=base_url,
            transport=guarded,
            timeout=timeout,
            headers={"Accept": "application/json"},
        )
        self._tokens = TokenManager(self._http, credentials)
        self._snapshots = snapshots
        self._exercise_map: dict[UUID, int] | None = None
        # Quantas vezes cada rotina teve o fim antecipado por este cliente (tentativas,
        # respondidas ou não): a sessão aberta antes de uma delas tem o período superado.
        self._end_moves: dict[int, int] = {}

    @classmethod
    def from_settings(
        cls,
        settings: WgerSettings | None = None,
        *,
        snapshots: SnapshotRepository | None = None,
    ) -> "WgerClient":
        """Cliente a partir de ``COACH_WGER_URL``, ``COACH_WGER_USER`` e ``COACH_WGER_PASSWORD``."""
        settings = settings or WgerSettings()
        if not settings.url or not settings.user or settings.password is None:
            raise ValueError(
                "wger não configurado: defina COACH_WGER_URL, COACH_WGER_USER e "
                "COACH_WGER_PASSWORD."
            )
        credentials = WgerCredentials(settings.user, settings.password.get_secret_value())
        return cls(
            settings.url,
            credentials,
            snapshots=snapshots,
            timeout=settings.timeout_seconds,
        )

    def __enter__(self) -> "WgerClient":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Fecha as conexões HTTP."""
        self._http.close()

    # --- leitura --------------------------------------------------------------

    def get_routine(self, routine_id: int) -> Routine:
        """Rotina pelo id."""
        return Routine.model_validate(self._request("GET", f"{_ROUTINES}{routine_id}/"))

    def get_routine_structure(self, routine_id: int) -> dict[str, Any]:
        """Estrutura completa da rotina (dias → slots → entradas → configs), como o wger devolve.

        É o conteúdo do snapshot: vai inteiro, sem passar por modelo, para nada se perder.
        """
        structure = self._request("GET", f"{_ROUTINES}{routine_id}/structure/")
        if not isinstance(structure, dict):
            raise WgerError(f"estrutura da rotina {routine_id} veio em formato inesperado")
        return structure

    def list_routines(self) -> list[Routine]:
        """Todas as rotinas do usuário, percorrendo as páginas."""
        return [Routine.model_validate(item) for item in self._paginate(_ROUTINES)]

    def exercise_ids_by_uuid(self) -> dict[UUID, int]:
        """Mapa UUID → id local do catálogo inteiro do wger.

        A API não filtra exercício por ``?uuid=`` (spike T-008), então o mapa é
        montado do nosso lado, a partir do catálogo completo.
        """
        exercises = (Exercise.model_validate(item) for item in self._paginate(_EXERCISES))
        return {UUID(exercise.uuid): exercise.id for exercise in exercises}

    def exercise_id(self, exercise_uuid: UUID | str) -> int:
        """Id local do exercício; o catálogo é lido uma vez e relido uma vez se faltar a UUID."""
        key = exercise_uuid if isinstance(exercise_uuid, UUID) else UUID(exercise_uuid)
        fresh = self._exercise_map is None
        if self._exercise_map is None:
            self._exercise_map = self.exercise_ids_by_uuid()
        if key not in self._exercise_map and not fresh:
            self._exercise_map = self.exercise_ids_by_uuid()
        if key not in self._exercise_map:
            raise WgerNotFound(f"exercício {key} não está no catálogo deste wger")
        return self._exercise_map[key]

    def list_sessions(self, routine_id: int) -> list[WorkoutSession]:
        """Sessões da rotina, percorrendo as páginas; só GET, sem escrita nova.

        O ``?routine=`` sai na query, mas o filtro é conferido de novo aqui: a
        spike T-008 viu a API ignorar ``?uuid=`` em ``/exercise/``.
        """
        items = self._paginate(_WORKOUT_SESSIONS, params={"routine": routine_id})
        sessions = [WorkoutSession.model_validate(item) for item in items]
        return [session for session in sessions if session.routine == routine_id]

    def list_logs(
        self,
        routine_id: int,
        sessions: Sequence[WorkoutSession] | None = None,
        *,
        expected_series_by_session: Mapping[UUID, int] | None = None,
    ) -> list[WorkoutLog]:
        """Logs pertinentes à rotina, percorrendo as páginas; só GET.

        O wger 2.7 filtra ``?routine=`` de verdade (FilterSet oficial), e o
        filtro exato esconde os órfãos (``routine`` vazia) que o resumo de
        progresso precisa contar. Por isso a leitura são duas: os vinculados
        por ``?routine=``, e os órfãos por ``?session=`` de cada sessão da
        rotina — órfão de sessão de outra rotina não entra, e nenhum log de
        outra rotina atravessa. O chamador pode fornecer as sessões já lidas
        e a quantidade esperada de séries por sessão; nesse caso, a consulta
        por sessão só ocorre quando faltam séries vinculadas à rotina. Sem a
        contagem esperada, o cliente mantém a leitura de todas as sessões.
        """
        items = self._paginate(_WORKOUT_LOGS, params={"routine": routine_id})
        linked = [
            log
            for log in (WorkoutLog.model_validate(item) for item in items)
            if log.routine == routine_id
        ]
        collected: list[WorkoutLog] = list(linked)
        seen = {log.id for log in linked}
        sessions_to_check = sessions if sessions is not None else self.list_sessions(routine_id)
        linked_by_session: dict[UUID, int] = {}
        for log in linked:
            linked_by_session[log.session] = linked_by_session.get(log.session, 0) + 1
        for session in sessions_to_check:
            expected = (
                expected_series_by_session.get(session.id, 0)
                if expected_series_by_session is not None
                else 0
            )
            if expected and linked_by_session.get(session.id, 0) >= expected:
                continue
            items = self._paginate(_WORKOUT_LOGS, params={"session": str(session.id)})
            for item in items:
                log = WorkoutLog.model_validate(item)
                if log.routine is None and log.id not in seen:
                    collected.append(log)
                    seen.add(log.id)
        return collected

    def list_measurement_categories(self) -> list[MeasurementCategory]:
        """Categorias de medição do usuário, percorrendo as páginas; só GET."""
        return [
            MeasurementCategory.model_validate(item)
            for item in self._paginate(_MEASUREMENT_CATEGORIES)
        ]

    def list_measurements(self, category_id: UUID) -> list[Measurement]:
        """Medições da categoria, percorrendo as páginas; só GET.

        A leitura sai com ``?category=`` e ``ordering=date`` (spike T-102).
        O servidor não filtra por chave de ``extra_data``: conferir o que a
        medição carrega é trabalho de :mod:`coach.wellness`.
        """
        items = self._paginate(
            _MEASUREMENTS, params={"category": str(category_id), "ordering": "date"}
        )
        return [Measurement.model_validate(item) for item in items]

    # --- escrita ------------------------------------------------------------------

    def begin_write(
        self,
        reason: str,
        affected_routines: Sequence[int],
        *,
        plan_version_id: UUID | None = None,
    ) -> "WriteSession":
        """Grava o snapshot das rotinas afetadas e só então abre a sessão de escrita.

        Sem rotina afetada, grava um registro vazio com o motivo. Se a leitura
        de alguma rotina ou a gravação do snapshot falhar, a exceção sobe e
        nenhuma sessão é aberta.
        """
        if self._snapshots is None:
            raise WgerWriteRefused("cliente sem repositório de snapshot: só leitura")
        if not reason.strip():
            raise ValueError("motivo obrigatório para escrever no wger")
        routine_ids = list(dict.fromkeys(affected_routines))
        records = [
            RoutineSnapshotRecord(
                reason=reason,
                wger_routine_id=routine_id,
                content=self.get_routine_structure(routine_id),
                plan_version_id=plan_version_id,
            )
            for routine_id in routine_ids
        ] or [RoutineSnapshotRecord(reason, None, {}, plan_version_id)]
        snapshot_ids = self._snapshots.save(records)
        periods = {
            record.wger_routine_id: period
            for record in records
            if record.wger_routine_id is not None
            and (period := _period(record.content)) is not None
        }
        return WriteSession(
            self,
            reason=reason,
            snapshot_ids=snapshot_ids,
            snapshot_periods=periods,
            end_moves_seen={rid: self._end_moves.get(rid, 0) for rid in periods},
            _key=_SESSION_KEY,
        )

    # --- HTTP -------------------------------------------------------------------

    def _paginate(
        self, path: str, *, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        offset = 0
        while True:
            query: dict[str, Any] = {"limit": _PAGE_SIZE, "offset": offset, **(params or {})}
            page = self._request("GET", path, params=query)
            batch = page["results"]
            items.extend(batch)
            offset += len(batch)
            if not batch or offset >= page["count"]:
                return items

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Envia com o Bearer vigente; um 401 renova o token e tenta de novo uma vez.

        A regra do transporte é conferida antes de pedir token, para que uma
        requisição proibida não gere nem o login.
        """
        check_request(
            self._http.build_request(method, path, json=json, params=params),
            base_path=self._base_path,
        )
        response = self._send(method, path, json=json, params=params)
        if response.status_code == 401:
            self._tokens.renew()
            response = self._send(method, path, json=json, params=params)
        return _parse(response)

    def _send(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None,
        params: dict[str, Any] | None,
    ) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._tokens.access_token()}"}
        try:
            return self._http.request(method, path, json=json, params=params, headers=headers)
        except httpx.TransportError as exc:
            raise WgerUnavailable(f"wger não respondeu a {method} {path}: {exc}") from exc


def _parse(response: httpx.Response) -> Any:
    """Corpo JSON da resposta 2xx; erro HTTP vira a exceção tipada correspondente."""
    status = response.status_code
    if 200 <= status < 300:
        return response.json() if response.content else None
    try:
        body: Any = response.json()
    except ValueError:
        body = response.text[:2000]
    where = f"{response.request.method} {response.request.url.path}"
    message = f"{where}: HTTP {status}"
    if status == 400:
        raise WgerValidationError(
            f"{message} — corpo recusado: {body}", status_code=status, body=body
        )
    if status in (401, 403):
        raise WgerAuthError(message, status_code=status, body=body)
    if status == 404:
        raise WgerNotFound(message, status_code=status, body=body)
    raise WgerError(message, status_code=status, body=body)


def _period(content: Mapping[str, Any]) -> tuple[date, date] | None:
    """Início e fim da rotina no snapshot; ``None`` se o wger não os trouxe."""
    try:
        return date.fromisoformat(content["start"]), date.fromisoformat(content["end"])
    except (KeyError, TypeError, ValueError):
        return None


class WriteSession:
    """Sessão de escrita no wger: só nasce de :meth:`WgerClient.begin_write`.

    Cria rotina, dia, slot, entrada e config; atualiza nome e datas só de rotina
    criada nela; antecipa o fim de uma rotina do snapshot dela
    (:meth:`end_routine_early`). Filhos só se penduram em pais criados nela. Toda recusa é
    :class:`WgerWriteRefused`, antes da rede. Depois de :meth:`close`, recusa tudo.
    """

    def __init__(
        self,
        client: WgerClient,
        *,
        reason: str,
        snapshot_ids: Sequence[UUID],
        snapshot_periods: Mapping[int, tuple[date, date]] | None = None,
        end_moves_seen: Mapping[int, int] | None = None,
        _key: object = None,
    ) -> None:
        if _key is not _SESSION_KEY:
            raise WgerWriteRefused(
                "WriteSession só nasce de WgerClient.begin_write, depois do snapshot"
            )
        self._client = client
        self._reason = reason
        self._snapshot_ids = tuple(snapshot_ids)
        self._saved_periods: dict[int, tuple[date, date]] = dict(snapshot_periods or {})
        self._snapshot_periods: dict[int, tuple[date, date]] = dict(self._saved_periods)
        self._end_moves_seen: dict[int, int] = dict(end_moves_seen or {})
        self._closed = False
        self._routines: set[int] = set()
        self._days: set[int] = set()
        self._slots: set[int] = set()
        self._entries: set[int] = set()

    @property
    def reason(self) -> str:
        """Motivo gravado no snapshot."""
        return self._reason

    @property
    def snapshot_ids(self) -> tuple[UUID, ...]:
        """Ids dos snapshots gravados antes desta sessão abrir."""
        return self._snapshot_ids

    @property
    def created_routines(self) -> frozenset[int]:
        """Rotinas criadas nesta sessão (as únicas que ela pode atualizar)."""
        return frozenset(self._routines)

    def snapshot_period(self, routine_id: int) -> tuple[date, date] | None:
        """Início e fim da rotina como o snapshot desta sessão os gravou."""
        return self._saved_periods.get(routine_id)

    @property
    def closed(self) -> bool:
        """Se a sessão já foi fechada."""
        return self._closed

    def __enter__(self) -> "WriteSession":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Fecha a sessão; nenhuma escrita passa depois disto."""
        self._closed = True

    def create_routine(self, data: RoutineCreate) -> Routine:
        """Cria uma rotina nova (um mesociclo novo)."""
        routine = Routine.model_validate(self._post(_ROUTINES, data))
        self._routines.add(routine.id)
        return routine

    def create_day(self, data: DayCreate) -> Day:
        """Cria um dia numa rotina criada nesta sessão."""
        self._require_own("rotina", data.routine, self._routines)
        day = Day.model_validate(self._post("/api/v2/day/", data))
        self._days.add(day.id)
        return day

    def create_slot(self, data: SlotCreate) -> Slot:
        """Cria um slot num dia criado nesta sessão."""
        self._require_own("dia", data.day, self._days)
        slot = Slot.model_validate(self._post("/api/v2/slot/", data))
        self._slots.add(slot.id)
        return slot

    def create_slot_entry(self, data: SlotEntryCreate) -> SlotEntry:
        """Cria uma entrada (exercício) num slot criado nesta sessão."""
        self._require_own("slot", data.slot, self._slots)
        entry = SlotEntry.model_validate(self._post("/api/v2/slot-entry/", data))
        self._entries.add(entry.id)
        return entry

    def create_config(self, kind: ConfigKind, data: IterationConfigCreate) -> IterationConfig:
        """Cria uma config por iteração numa entrada criada nesta sessão."""
        self._require_own("entrada", data.slot_entry, self._entries)
        return IterationConfig.model_validate(self._post(kind.path, data))

    def update_routine(self, routine_id: int, data: RoutineUpdate) -> Routine:
        """Atualiza nome e datas de uma rotina criada nesta sessão; nenhuma outra."""
        self._require_open()
        if routine_id not in self._routines:
            raise WgerWriteRefused(
                f"rotina {routine_id} não foi criada nesta sessão: a anterior nunca é editada"
            )
        body = data.model_dump(mode="json", exclude_none=True)
        payload = self._client._request("PATCH", f"{_ROUTINES}{routine_id}/", json=body)
        return Routine.model_validate(payload)

    def end_routine_early(self, routine_id: int, end: date) -> Routine:
        """Antecipa o fim de uma rotina do snapshot desta sessão; nada mais muda nela.

        É a única edição permitida na rotina anterior (spec › «Modelo de dados», rev. 50):
        o PATCH leva só ``end``, que tem de ser anterior ao fim atual e não anterior ao
        início dela. Rotina fora do snapshot, data posterior ou igual ao fim atual e data
        antes do início são :class:`WgerWriteRefused`, antes da rede. Também é recusada a
        sessão cujo período foi superado: outra antecipação dessa rotina pelo mesmo cliente
        depois que ela abriu, ou uma antecipação desta sessão que ficou sem resposta do wger.

        A guarda cobre o caso sequencial e não coordena threads: duas sessões sobre a mesma
        rotina ao mesmo tempo não acontecem no produto, porque o único caminho até aqui é o
        aprovar, que roda inteiro dentro de ``store.lock()`` (``pg_try_advisory_lock`` no
        Postgres, que serializa aprovar e rejeitar entre processos). O isolamento entre
        aprovações é desse lock, não desta sessão.
        """
        self._require_open()
        period = self._snapshot_periods.get(routine_id)
        if period is None:
            raise WgerWriteRefused(
                f"rotina {routine_id} não está no snapshot desta sessão: só o fim de uma "
                "rotina com snapshot gravado pode ser antecipado"
            )
        if self._client._end_moves.get(routine_id, 0) != self._end_moves_seen.get(routine_id, 0):
            raise WgerWriteRefused(
                f"o período da rotina {routine_id} no snapshot desta sessão foi superado por "
                "outra escrita do fim dela (ou por uma antecipação sem resposta do wger): "
                "abra uma sessão nova, que grava o snapshot de novo"
            )
        start, current_end = period
        if end >= current_end:
            raise WgerWriteRefused(
                f"o fim da rotina {routine_id} só pode ser antecipado: {end:%d/%m/%Y} não é "
                f"anterior ao fim atual, {current_end:%d/%m/%Y}"
            )
        if end < start:
            raise WgerWriteRefused(
                f"o fim da rotina {routine_id} não pode ficar antes do início dela: "
                f"{end:%d/%m/%Y} é anterior a {start:%d/%m/%Y}"
            )
        body = RoutineUpdate(end=end).model_dump(mode="json", exclude_none=True)
        moves = self._client._end_moves.get(routine_id, 0) + 1
        self._client._end_moves[routine_id] = moves
        payload = self._client._request("PATCH", f"{_ROUTINES}{routine_id}/", json=body)
        self._end_moves_seen[routine_id] = moves
        self._snapshot_periods[routine_id] = (start, end)
        return Routine.model_validate(payload)

    def _post(self, path: str, data: Any) -> Any:
        self._require_open()
        return self._client._request("POST", path, json=data.model_dump(mode="json"))

    def _require_open(self) -> None:
        if self._closed:
            raise WgerWriteRefused("sessão de escrita fechada")

    def _require_own(self, what: str, parent_id: int, own: set[int]) -> None:
        self._require_open()
        if parent_id not in own:
            raise WgerWriteRefused(
                f"{what} {parent_id} não nasceu nesta sessão: o Coach não mexe no que já existe"
            )
