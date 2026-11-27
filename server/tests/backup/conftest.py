"""Fixtures dos testes de backup (T-028).

O que é caro nasce aqui e os arquivos de teste reaproveitam: a imagem do
serviço de backup (build de ``backup/``), a rede Docker da sessão, o par de
chaves ``age`` de teste e o Postgres de origem com as tabelas mínimas. O
remoto do rclone é uma pasta local: nenhum provedor é contatado.
"""

import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
IMAGEM_BACKUP = "personal-backup:t-028"
IMAGEM_POSTGRES = "docker.io/postgres:15.17-alpine"
MARCA = "MARCA-T-028"

SQL_SEMEADURA = f"""
CREATE SCHEMA coach;
CREATE TABLE public.manager_routine (id serial PRIMARY KEY, name text NOT NULL);
CREATE TABLE public.manager_workoutlog (id serial PRIMARY KEY, note text NOT NULL);
CREATE TABLE coach.plan_version (id serial PRIMARY KEY, rotulo text NOT NULL);
INSERT INTO public.manager_routine (name) VALUES ('{MARCA}');
INSERT INTO public.manager_workoutlog (note) VALUES ('log de prova');
INSERT INTO coach.plan_version (rotulo) VALUES ('v1');
"""


def rodar_docker(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess[str]:
    """Roda um comando ``docker`` e devolve o resultado; quem chama decide o que é erro."""
    return subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


@pytest.fixture(scope="session")
def imagem_backup() -> Iterator[str]:
    """Constrói a imagem do serviço de backup uma vez por sessão."""
    resultado = rodar_docker(["build", "-t", IMAGEM_BACKUP, str(RAIZ / "backup")], timeout=1200)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    yield IMAGEM_BACKUP


@pytest.fixture
def docker_cli() -> Callable[[list[str], int], subprocess.CompletedProcess[str]]:
    """Expõe o helper ``rodar_docker`` para os testes."""
    return rodar_docker


@pytest.fixture(scope="session")
def rede_backup() -> Iterator[str]:
    """Rede Docker privada da sessão para os containers de teste."""
    nome = f"t028-{uuid.uuid4().hex[:8]}"
    resultado = rodar_docker(["network", "create", nome])
    assert resultado.returncode == 0, resultado.stderr
    yield nome
    rodar_docker(["network", "rm", nome])


@pytest.fixture(scope="session")
def par_age(imagem_backup: str, tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """Par de chaves age de teste, gerado pelo age-keygen da própria imagem."""
    pasta = tmp_path_factory.mktemp("age")
    resultado = rodar_docker(
        [
            "run",
            "--rm",
            "-v",
            f"{pasta}:/chaves",
            imagem_backup,
            "sh",
            "-c",
            "age-keygen -o /chaves/age.key 2> /chaves/publica.txt",
        ]
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    publica = (pasta / "publica.txt").read_text(encoding="utf-8")
    destinatario = publica.split("Public key:", 1)[1].strip()
    return {"arquivo": str(pasta / "age.key"), "recipient": destinatario}


@pytest.fixture
def remoto_local(tmp_path: Path) -> Path:
    """Remoto rclone de teste: uma pasta local e um rclone.conf vazio ao lado."""
    remoto = tmp_path / "remoto"
    remoto.mkdir()
    (tmp_path / "rclone.conf").write_text("", encoding="utf-8")
    return remoto


@pytest.fixture
def postgres_origem(rede_backup: str) -> Iterator[dict[str, str]]:
    """Postgres de origem com as tabelas mínimas dos três schemas de interesse."""
    nome = f"t028-db-{uuid.uuid4().hex[:8]}"
    resultado = rodar_docker(
        [
            "run",
            "-d",
            "--name",
            nome,
            "--network",
            rede_backup,
            "-e",
            "POSTGRES_USER=wger",
            "-e",
            "POSTGRES_PASSWORD=senha-teste",
            "-e",
            "POSTGRES_DB=wger",
            IMAGEM_POSTGRES,
        ]
    )
    assert resultado.returncode == 0, resultado.stderr
    try:
        pronto = False
        for _ in range(60):
            if rodar_docker(["exec", nome, "pg_isready", "-U", "wger"]).returncode == 0:
                pronto = True
                break
            time.sleep(1)
        assert pronto, "Postgres de origem não respondeu em 60s"
        semeadura = rodar_docker(
            [
                "exec",
                nome,
                "psql",
                "-U",
                "wger",
                "-d",
                "wger",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                SQL_SEMEADURA,
            ]
        )
        assert semeadura.returncode == 0, semeadura.stdout + semeadura.stderr
        yield {
            "host": nome,
            "user": "wger",
            "password": "senha-teste",
            "db": "wger",
            "marca": MARCA,
        }
    finally:
        rodar_docker(["rm", "-f", nome])


@pytest.fixture
def rodar_backup(
    imagem_backup: str, rede_backup: str, remoto_local: Path
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Callable que roda um comando da imagem de backup com o remoto local montado."""

    def _rodar(
        comando: list[str],
        *,
        origem: dict[str, str] | None = None,
        par: dict[str, str] | None = None,
        montar_chave: bool = False,
        env: dict[str, str] | None = None,
        timeout: int = 600,
    ) -> subprocess.CompletedProcess[str]:
        conf = remoto_local.with_name("rclone.conf")
        args = [
            "run",
            "--rm",
            "--network",
            rede_backup,
            "-v",
            f"{remoto_local}:/remoto",
            "-v",
            f"{conf}:/run/backup/rclone.conf:ro",
        ]
        if origem is not None:
            args += [
                "-e",
                f"BACKUP_DB_HOST={origem['host']}",
                "-e",
                f"POSTGRES_USER={origem['user']}",
                "-e",
                f"POSTGRES_PASSWORD={origem['password']}",
                "-e",
                f"POSTGRES_DB={origem['db']}",
            ]
        if par is not None:
            args += ["-e", f"BACKUP_AGE_RECIPIENT={par['recipient']}"]
        if montar_chave and par is not None:
            args += ["-v", f"{par['arquivo']}:/run/backup/keys/age.key:ro"]
        variaveis = {"BACKUP_RCLONE_REMOTE": "/remoto", **(env or {})}
        for chave, valor in variaveis.items():
            args += ["-e", f"{chave}={valor}"]
        args += [imagem_backup, *comando]
        return rodar_docker(args, timeout=timeout)

    return _rodar
