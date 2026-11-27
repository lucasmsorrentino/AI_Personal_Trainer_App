"""Stack isolada do wger para os testes de deploy (T-128).

Sobe ``db``, ``cache`` e ``web`` pelo ``compose.yaml`` do repositório, no projeto
Compose ``wger-texto-teste``: rede, volumes e portas próprios (loopback, portas
livres), nunca a stack compartilhada nem a do notebook. O ``.env`` e o override
nascem numa pasta temporária; as senhas são literais de uma stack descartável,
só no loopback.

Os scripts de ``deploy/wger/`` rodam como na stack real: ``docker compose``
encontra a stack de teste pelas variáveis ``COMPOSE_PROJECT_NAME``,
``COMPOSE_FILE`` e ``COMPOSE_ENV_FILES``.

Ao terminar, só para os containers (``compose stop``): os volumes ficam, e a
próxima execução sobe mais rápido. Nada é apagado. Para descartar a stack de
teste à mão: ``docker compose -p wger-texto-teste down -v``.

O banco sem a coluna (``fresh_wger_database``) é outra stack, no projeto
``wger-texto-coluna-teste``: só o ``db``, com os dados num ``tmpfs`` (memória do
container, sem volume). Cada execução começa de um banco vazio, recebe as
migrações do wger e do Coach e ainda não tem ``weight_text``. Nada é apagado
para isso: o ``tmpfs`` some sozinho quando o container para.

Toda escrita no wger grava antes o snapshot da rotina em
``coach.routine_snapshot`` do próprio banco de teste, como manda a regra. O
schema ``coach`` é migrado logo que o banco sobe, antes de qualquer script de
``deploy/wger/``: os scripts gravam o snapshot deles nessa tabela.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import text

from coach.db.session import build_engine, build_session_factory
from coach.wger.snapshots import RoutineSnapshotRecord, SqlSnapshotRepository

REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT = "wger-texto-teste"
FRESH_PROJECT = "wger-texto-coluna-teste"
TZ = ZoneInfo("America/Sao_Paulo")

# Senhas da stack descartável de teste (loopback); não são segredos do projeto.
_DB_PASSWORD = "teste-wger-texto-db"
_POWERSYNC_PASSWORD = "teste-wger-texto-ps"
_COACH_PASSWORD = "teste-wger-texto-coach"
USERNAME = "teste_carga_texto"
PASSWORD = "teste-carga-texto-senha"

_READY_TIMEOUT = 900.0
_COMPOSE_INTERPOLATION_VARIABLES = frozenset(
    {
        "BACKUP_AGE_KEY_DIR",
        "BACKUP_HORA",
        "BACKUP_RCLONE_CONFIG",
        "COACH_HTTP_PORT",
        "POWERSYNC_HTTP_PORT",
        "TIME_ZONE",
        "WGER_HTTP_PORT",
    }
)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


def _template() -> dict[str, str]:
    lines = (REPO_ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    pairs = (line.split("=", 1) for line in lines if line and not line.startswith("#"))
    return {key: value for key, value in pairs}


class WgerStack:
    """A stack de teste: comandos Compose e os scripts de ``deploy/wger/``."""

    def __init__(self, workdir: Path, project: str = PROJECT, fresh_database: bool = False) -> None:
        self.project = project
        self.fresh_database = fresh_database
        self.web_port = _free_port()
        self.db_port = _free_port()
        self.url = f"http://127.0.0.1:{self.web_port}"
        self.coach_url = ""
        self.env_file = workdir / "test.env"
        self.override = workdir / "compose.test.yaml"
        docker = shutil.which("docker")
        assert docker is not None, "executável 'docker' não encontrado"
        self.docker = docker
        self.process_env = {
            **{
                key: value
                for key, value in os.environ.items()
                if key not in _COMPOSE_INTERPOLATION_VARIABLES
            },
            "COMPOSE_PROJECT_NAME": project,
            "COMPOSE_FILE": os.pathsep.join([str(REPO_ROOT / "compose.yaml"), str(self.override)]),
            "COMPOSE_ENV_FILES": str(self.env_file),
            "BACKUP_AGE_KEY_DIR": "./backup/keys",
            "BACKUP_RCLONE_CONFIG": "/dev/null",
        }

    def write_config(self) -> None:
        """Gera o ``.env`` e o override da stack de teste."""
        values = _template()
        values.update(
            {
                "SECRET_KEY": "teste-wger-texto-secret-key",
                "SITE_URL": self.url,
                "CSRF_TRUSTED_ORIGINS": self.url,
                "X_FORWARDED_PROTO_HEADER_SET": "False",
                "POSTGRES_PASSWORD": _DB_PASSWORD,
                "POWERSYNC_DB_PASSWORD": _POWERSYNC_PASSWORD,
                "COACH_DB_PASSWORD": _COACH_PASSWORD,
                "PS_DATABASE_URI": f"postgres://wger:{_DB_PASSWORD}@db:5432/wger",
                "PS_STORAGE_PG_URI": (
                    f"postgres://powersync_storage:{_POWERSYNC_PASSWORD}@db:5432/wger"
                ),
                "BACKUP_RCLONE_CONFIG": "/dev/null",
                "DJANGO_COLLECTSTATIC_ON_STARTUP": "False",
                "SYNC_EXERCISES_CELERY": "False",
                "SYNC_EXERCISE_IMAGES_CELERY": "False",
                "SYNC_EXERCISE_VIDEOS_CELERY": "False",
                "SYNC_INGREDIENTS_CELERY": "False",
                "CACHE_API_EXERCISES_CELERY": "False",
                "USE_CELERY": "False",
                "AXES_ENABLED": "False",
                "GUNICORN_CMD_ARGS": "--workers 1 --threads 2 --worker-class gthread --timeout 240",
            }
        )
        self.env_file.write_text(
            "".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8"
        )
        env_file = json.dumps([self.env_file.as_posix()])
        services = ("web", "db", "powersync", "coach", "celery_worker", "celery_beat", "backup")
        lines = ["services:"]
        for service in services:
            lines += [f"  {service}:", f"    env_file: !override {env_file}"]
            if service == "web":
                lines.append(f'    ports: ["127.0.0.1:{self.web_port}:8000"]')
            if service == "db":
                lines.append(f'    ports: ["127.0.0.1:{self.db_port}:5432"]')
            if service == "db" and self.fresh_database:
                init = (REPO_ROOT / "deploy/postgres/01-init-schemas.sh").as_posix()
                lines += [
                    "    volumes: !override",
                    "      - type: tmpfs",
                    "        target: /var/lib/postgresql/data",
                    "      - type: bind",
                    f"        source: {json.dumps(init)}",
                    "        target: /docker-entrypoint-initdb.d/01-init-schemas.sh",
                    "        read_only: true",
                ]
            if service == "web" and self.fresh_database:
                lines.append("    volumes: !reset []")
        lines += ["networks:", "  default:", f"    name: {self.project}-network"]
        self.override.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def compose(
        self, *args: str, input: str | None = None, timeout: float = 1800
    ) -> subprocess.CompletedProcess[str]:
        """Roda ``docker compose`` na stack de teste; falha se o comando falhar."""
        result = subprocess.run(
            [self.docker, "compose", *args],
            input=input,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=REPO_ROOT,
            env=self.process_env,
            timeout=timeout,
            check=False,
        )
        assert result.returncode == 0, (
            f"docker compose {' '.join(args[:3])} falhou ({result.returncode}):\n"
            f"{result.stdout[-2000:]}\n{result.stderr[-2000:]}"
        )
        return result

    def script(self, name: str, *args: str) -> subprocess.CompletedProcess[str]:
        """Roda um script de ``deploy/wger/`` contra a stack de teste."""
        sh = shutil.which("sh")
        assert sh is not None, "executável 'sh' não encontrado"
        return subprocess.run(
            [sh, f"deploy/wger/{name}", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=REPO_ROOT,
            env=self.process_env,
            timeout=300,
            check=False,
        )

    def psql(self, sql: str) -> str:
        """Roda SQL no ``psql`` do container ``db``, como no runbook; devolve a saída.

        Saída sem cabeçalho nem alinhamento (``-t -A``): uma linha por registro,
        campos separados por ``|``.
        """
        return self.compose(
            "exec",
            "-T",
            "db",
            "sh",
            "-c",
            'exec psql -X -q -t -A -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
            input=sql,
            timeout=120,
        ).stdout

    def migrate_wger(self) -> None:
        """Migrações do Django do wger, sem subir o servidor nem carregar catálogos."""
        self.compose(
            "run",
            "--rm",
            "--no-deps",
            "--entrypoint",
            "",
            "web",
            "python3",
            "manage.py",
            "migrate",
            "--no-input",
        )

    def add_jwt_keys(self) -> None:
        """Gera o par JWT pelo próprio wger, como o ``deploy/generate-env.sh``."""
        output = self.compose(
            "run",
            "--rm",
            "--no-deps",
            "--entrypoint",
            "",
            "web",
            "python3",
            "./manage.py",
            "generate-jwt-keys",
        ).stdout
        keys = [line for line in output.splitlines() if line.startswith("JWT_")]
        assert len(keys) == 2, f"generate-jwt-keys sem o par JWT: {output[-500:]}"
        with self.env_file.open("a", encoding="utf-8") as handle:
            handle.write("".join(f"{line}\n" for line in keys))

    def public_get(self, path: str) -> Any:
        """Leitura anônima da API do wger (catálogos públicos)."""
        response = httpx.get(f"{self.url}{path}", timeout=60)
        assert response.status_code == 200, f"GET {path}: {response.status_code} {response.text}"
        return response.json()

    def wait_ready(self) -> None:
        deadline = time.monotonic() + _READY_TIMEOUT
        while time.monotonic() < deadline:
            try:
                if httpx.get(f"{self.url}/api/v2/version/", timeout=5).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(3)
        logs = self.compose("logs", "--tail", "60", "web").stdout
        raise TimeoutError(f"wger de teste não respondeu em {_READY_TIMEOUT:.0f}s:\n{logs}")

    def migrate_coach(self) -> None:
        """Migra o schema ``coach`` do banco de teste e guarda a URL do Coach."""
        from alembic import command
        from alembic.config import Config

        url = f"postgresql+psycopg://coach:{_COACH_PASSWORD}@127.0.0.1:{self.db_port}/wger"
        config = Config(str(REPO_ROOT / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", url)
        command.upgrade(config, "head")
        self.coach_url = url

    @contextmanager
    def snapshot_store_unavailable(self) -> Iterator[None]:
        """Deixa ``coach.routine_snapshot`` indisponível enquanto o bloco roda.

        Falha na fronteira (o banco): uma transação segura a tabela com o lock
        mais forte, e nenhuma gravação nela termina até o bloco acabar. Na saída,
        o rollback solta o lock sem mudar nada.
        """
        engine = build_engine(self.coach_url)
        try:
            with engine.connect() as connection:
                transaction = connection.begin()
                connection.execute(
                    text("LOCK TABLE coach.routine_snapshot IN ACCESS EXCLUSIVE MODE")
                )
                try:
                    yield
                finally:
                    transaction.rollback()
        finally:
            engine.dispose()

    def ensure_user(self) -> None:
        """Cria (ou reaproveita) a conta sintética do teste."""
        self.compose(
            "exec",
            "-T",
            "web",
            "python3",
            "manage.py",
            "shell",
            input=(
                "from django.contrib.auth.models import User\n"
                f"u, _ = User.objects.get_or_create(username={USERNAME!r})\n"
                f"u.set_password({PASSWORD!r})\n"
                "u.save()\n"
            ),
        )


class WgerApi:
    """Cliente HTTP da conta de teste; toda escrita grava o snapshot antes."""

    def __init__(self, url: str, token: str, snapshots: SqlSnapshotRepository) -> None:
        self.client = httpx.Client(
            base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=60
        )
        self.snapshots = snapshots
        self.routine: int | None = None

    def snapshot(self, reason: str) -> None:
        content: dict[str, Any] = (
            self.client.get(f"/api/v2/routine/{self.routine}/structure/").json()
            if self.routine is not None
            else {}
        )
        self.snapshots.save(
            [
                RoutineSnapshotRecord(
                    reason=f"Teste da carga em texto (T-128): {reason}",
                    wger_routine_id=self.routine,
                    content=content,
                )
            ]
        )

    def write(self, method: str, path: str, body: dict[str, Any]) -> httpx.Response:
        self.snapshot(f"{method} {path}")
        return self.client.request(method, path, json=body)

    def get(self, path: str) -> httpx.Response:
        return self.client.get(path)

    def upload(self, method: str, data: dict[str, Any]) -> httpx.Response:
        """Escrita pelo endpoint que o app usa: ``upload-powersync-data``."""
        return self.write(
            method, "/api/v2/upload-powersync-data", {"table": "manager_workoutlog", "data": data}
        )

    def created(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        response = self.write("POST", path, body)
        assert response.status_code == 201, f"POST {path}: {response.status_code} {response.text}"
        answer: dict[str, Any] = response.json()
        return answer

    def prepare_routine(self) -> dict[str, Any]:
        """Rotina sintética nova com um dia, um slot, uma entrada e uma sessão.

        Devolve a base de uma série com ``routine``, ``slot_entry`` e ``iteration``.
        """
        today = datetime.now(TZ).date()
        routine = self.created(
            "/api/v2/routine/",
            {
                "name": f"Texto {uuid.uuid4().hex[:8]}",
                "description": "Dados sintéticos do teste T-128.",
                "start": today.isoformat(),
                "end": (today + timedelta(days=28)).isoformat(),
                "fit_in_week": True,
                "is_template": False,
                "is_public": False,
            },
        )
        self.routine = routine["id"]
        day = self.created(
            "/api/v2/day/",
            {
                "routine": self.routine,
                "order": 1,
                "name": "Teste",
                "description": "",
                "is_rest": False,
                "need_logs_to_advance": False,
                "type": "custom",
                "config": {},
            },
        )
        slot = self.created(
            "/api/v2/slot/", {"day": day["id"], "order": 1, "comment": "", "config": {}}
        )
        exercise = self.get("/api/v2/exercise/?limit=1").json()["results"][0]["id"]
        entry = self.created(
            "/api/v2/slot-entry/",
            {
                "slot": slot["id"],
                "exercise": exercise,
                "type": "normal",
                "repetition_unit": 1,
                "repetition_rounding": "0",
                "order": 1,
                "comment": "",
                "config": {},
            },
        )
        session = self.created(
            "/api/v2/workoutsession/",
            {
                "routine": self.routine,
                "day": day["id"],
                "notes": "Teste da carga em texto",
                "impression": "3",
                "datetime_start": datetime.now(TZ).isoformat(),
            },
        )
        return {
            "session": session["id"],
            "routine": self.routine,
            "slot_entry": entry["id"],
            "iteration": 1,
            "exercise": exercise,
            "repetitions_unit": 1,
            "repetitions": "10",
            "date": datetime.now(TZ).isoformat(),
        }


@pytest.fixture(scope="session")
def wger_stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[WgerStack]:
    """Stack de teste construída pelo ``compose.yaml`` do repositório, de pé e migrada.

    O schema ``coach`` é migrado antes do ``web`` subir e antes de qualquer script.
    """
    stack = WgerStack(tmp_path_factory.mktemp("wger-texto"))
    stack.write_config()
    stack.compose("build", "web")
    stack.add_jwt_keys()
    try:
        stack.compose("up", "-d", "--wait", "db", "cache", timeout=600)
        stack.migrate_coach()
        stack.compose("up", "-d", "web", timeout=600)
        stack.wait_ready()
        yield stack
    finally:
        stack.compose("stop", "--timeout", "10", timeout=600)


@pytest.fixture(scope="session")
def fresh_wger_database(tmp_path_factory: pytest.TempPathFactory) -> Iterator[WgerStack]:
    """Banco do wger novo, migrado e ainda sem ``weight_text``, noutro projeto Compose.

    Só o ``db`` sobe, com os dados num ``tmpfs``: o container é recriado a cada
    execução (as portas mudam) e começa vazio. Ao terminar, ``compose stop``.
    """
    stack = WgerStack(
        tmp_path_factory.mktemp("wger-texto-coluna"), project=FRESH_PROJECT, fresh_database=True
    )
    stack.write_config()
    stack.compose("build", "web")
    try:
        stack.compose("up", "-d", "--wait", "db", timeout=600)
        stack.migrate_coach()
        stack.migrate_wger()
        yield stack
    finally:
        stack.compose("stop", "--timeout", "10", timeout=600)


@pytest.fixture(scope="session")
def text_unit(wger_stack: WgerStack) -> int:
    """Coluna e unidade «texto» aplicadas pelos scripts; devolve o id da unidade."""
    column = wger_stack.script("add-weight-text-column.sh")
    assert column.returncode == 0, column.stderr
    unit = wger_stack.script("add-weight-unit.sh", "texto")
    assert unit.returncode == 0, unit.stderr
    return int(unit.stdout.strip())


@pytest.fixture(scope="session")
def wger_api(wger_stack: WgerStack, text_unit: int) -> Iterator[WgerApi]:
    """Conta sintética logada, com snapshot no schema ``coach`` do banco de teste."""
    engine = build_engine(wger_stack.coach_url)
    snapshots = SqlSnapshotRepository(build_session_factory(engine))
    login = httpx.post(
        f"{wger_stack.url}/allauth/app/v1/auth/login",
        json={"username": USERNAME, "password": PASSWORD},
        timeout=60,
    )
    if login.status_code != 200:
        api = WgerApi(wger_stack.url, "", snapshots)
        api.snapshot("criar a conta sintética do teste")
        wger_stack.ensure_user()
        login = httpx.post(
            f"{wger_stack.url}/allauth/app/v1/auth/login",
            json={"username": USERNAME, "password": PASSWORD},
            timeout=60,
        )
    assert login.status_code == 200, f"login da conta de teste: {login.text}"
    api = WgerApi(wger_stack.url, login.json()["meta"]["access_token"], snapshots)
    yield api
    api.client.close()
    engine.dispose()


@pytest.fixture(scope="session")
def set_base(wger_api: WgerApi) -> dict[str, Any]:
    """Base de uma série válida numa rotina nova desta execução."""
    return wger_api.prepare_routine()
