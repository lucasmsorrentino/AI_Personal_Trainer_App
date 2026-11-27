"""Gatilho mensal do agendador com a data injetada (T-038).

O ``scheduler.sh`` aceita ``BACKUP_DATA_TESTE`` só para teste: com ela definida,
roda um único ciclo na hora, sem esperar as 02:00 nem entrar em loop, e usa a
data injetada na checagem do dia 1º. ``backup.sh`` e ``restore_test.sh`` são
trocados por scripts falsos que só registram a chamada; o ntfy é um ouvinte
``nc`` na rede de teste (mesmo recurso do teste de aviso do T-028).
"""

import subprocess
import time
import uuid
from pathlib import Path

import pytest

pytestmark = [pytest.mark.docker, pytest.mark.rede]

FAKE_BACKUP = """#!/bin/sh
printf 'backup.sh %s\\n' "$*" >> /log/chamadas.txt
exit 0
"""

FAKE_RESTORE = """#!/bin/sh
printf 'restore_test.sh %s\\n' "$*" >> /log/chamadas.txt
exit 0
"""


def _fake_scripts(tmp_path: Path) -> dict[str, Path]:
    """Scripts falsos com fim de linha LF (T-035): só registram que foram chamados."""
    fakes = {"backup": tmp_path / "backup.sh", "restore": tmp_path / "restore_test.sh"}
    fakes["backup"].write_text(FAKE_BACKUP, encoding="utf-8", newline="\n")
    fakes["restore"].write_text(FAKE_RESTORE, encoding="utf-8", newline="\n")
    return fakes


def _rodar_agendador(
    docker_cli,
    imagem_backup,
    rede_backup,
    tmp_path: Path,
    *,
    data: str,
    env: dict[str, str] | None = None,
    chave: Path | None = None,
) -> str:
    """Sobe o scheduler em segundo plano com a data injetada; devolve o nome do container."""
    nome = f"t038-sched-{uuid.uuid4().hex[:8]}"
    fakes = _fake_scripts(tmp_path)
    args = [
        "run",
        "-d",
        "--name",
        nome,
        "--network",
        rede_backup,
        "-v",
        f"{tmp_path}:/log",
        "-v",
        f"{fakes['backup']}:/usr/local/bin/backup.sh:ro",
        "-v",
        f"{fakes['restore']}:/usr/local/bin/restore_test.sh:ro",
        "-e",
        f"BACKUP_DATA_TESTE={data}",
    ]
    if chave is not None:
        args += ["-v", f"{chave}:/run/backup/keys/age.key:ro"]
    for nome_var, valor in (env or {}).items():
        args += ["-e", f"{nome_var}={valor}"]
    args += [imagem_backup, "scheduler.sh"]
    resultado = docker_cli(args)
    assert resultado.returncode == 0, resultado.stderr
    return nome


def _esperar_fim(docker_cli, nome: str, timeout: int = 90) -> str:
    """Espera o fim do ciclo único; falha claro se a data injetada não é honrada."""
    try:
        fim = subprocess.run(
            ["docker", "wait", nome],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        docker_cli(["rm", "-f", nome])
        pytest.fail(
            f"scheduler não terminou em {timeout}s: sem honrar a data injetada, "
            "ele entra no loop e dorme até a hora do backup"
        )
    return fim.stdout.strip()


def _chamadas(tmp_path: Path) -> str:
    """Conteúdo do registro dos scripts falsos (vazio se nada foi chamado)."""
    registro = tmp_path / "chamadas.txt"
    return registro.read_text(encoding="utf-8") if registro.exists() else ""


def _ouvinte_ntfy(docker_cli, imagem_backup, rede_backup) -> str:
    """Ouvinte HTTP falso (busybox nc) que captura o POST do aviso."""
    nome = f"t038-ntfy-{uuid.uuid4().hex[:8]}"
    inicia = docker_cli(
        [
            "run",
            "-d",
            "--name",
            nome,
            "--network",
            rede_backup,
            imagem_backup,
            "sh",
            "-c",
            "nc -l -p 8080 | tee /captura",
        ]
    )
    assert inicia.returncode == 0, inicia.stderr
    return nome


def test_dia_1_com_chave_roda_restore_test_depois_do_backup(
    docker_cli, imagem_backup, rede_backup, tmp_path, par_age
) -> None:
    """Dia 1º com a chave montada: o teste mensal de restauração é chamado."""
    nome = _rodar_agendador(
        docker_cli,
        imagem_backup,
        rede_backup,
        tmp_path,
        data="2026-03-01",
        chave=Path(par_age["arquivo"]),
    )
    try:
        codigo = _esperar_fim(docker_cli, nome)
        chamadas = _chamadas(tmp_path)
        logs = docker_cli(["logs", nome]).stdout
        assert codigo == "0", f"scheduler saiu com erro: {logs}"
        assert "backup.sh" in chamadas, f"backup do dia não rodou: {chamadas!r}"
        assert "restore_test.sh" in chamadas, f"teste mensal não rodou: {chamadas!r}"
        assert chamadas.index("backup.sh") < chamadas.index("restore_test.sh"), (
            f"teste mensal tem de vir depois do backup do dia: {chamadas!r}"
        )
    finally:
        docker_cli(["rm", "-f", nome])


def test_dia_1_sem_chave_avisa_no_ntfy_e_nao_roda_restore_test(
    docker_cli, imagem_backup, rede_backup, tmp_path
) -> None:
    """Dia 1º sem a chave: sai o aviso no ntfy e o teste mensal não roda."""
    ouvinte = _ouvinte_ntfy(docker_cli, imagem_backup, rede_backup)
    try:
        nome = _rodar_agendador(
            docker_cli,
            imagem_backup,
            rede_backup,
            tmp_path,
            data="2026-03-01",
            env={"NTFY_URL": f"http://{ouvinte}:8080/backup"},
        )
        try:
            codigo = _esperar_fim(docker_cli, nome)
            chamadas = _chamadas(tmp_path)
            assert codigo == "0", f"scheduler saiu com erro: {docker_cli(['logs', nome]).stdout}"
            assert "restore_test.sh" not in chamadas, (
                f"teste mensal rodou sem a chave: {chamadas!r}"
            )
            captura = ""
            for _ in range(10):
                captura = docker_cli(["logs", ouvinte]).stdout
                if "POST /backup" in captura:
                    break
                time.sleep(1)
            assert "POST /backup" in captura, f"nenhum aviso chegou ao ntfy: {captura!r}"
            assert "chave privada não montada" in captura, f"aviso sem o motivo: {captura!r}"
        finally:
            docker_cli(["rm", "-f", nome])
    finally:
        docker_cli(["rm", "-f", ouvinte])


def test_dia_comum_nao_roda_restore_test_nem_avisa(
    docker_cli, imagem_backup, rede_backup, tmp_path
) -> None:
    """Dia comum: o backup diário roda e nada do gatilho mensal acontece."""
    ouvinte = _ouvinte_ntfy(docker_cli, imagem_backup, rede_backup)
    try:
        nome = _rodar_agendador(
            docker_cli,
            imagem_backup,
            rede_backup,
            tmp_path,
            data="2026-03-15",
            env={"NTFY_URL": f"http://{ouvinte}:8080/backup"},
        )
        try:
            codigo = _esperar_fim(docker_cli, nome)
            chamadas = _chamadas(tmp_path)
            assert codigo == "0", f"scheduler saiu com erro: {docker_cli(['logs', nome]).stdout}"
            assert "backup.sh" in chamadas, f"ciclo diário não rodou: {chamadas!r}"
            assert "restore_test.sh" not in chamadas, (
                f"teste mensal fora do dia 1º: {chamadas!r}"
            )
            time.sleep(3)
            captura = docker_cli(["logs", ouvinte]).stdout
            assert "POST" not in captura, f"aviso indevido no dia comum: {captura!r}"
        finally:
            docker_cli(["rm", "-f", nome])
    finally:
        docker_cli(["rm", "-f", ouvinte])
