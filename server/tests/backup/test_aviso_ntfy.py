"""Aviso de falha pelo ntfy quando NTFY_URL está definido.

Um ouvinte HTTP falso (busybox nc) captura o POST que o backup.sh manda na
falha: sem banco acessível, o pg_dump falha e o aviso tem de sair.
"""

import time
import uuid

import pytest

pytestmark = [pytest.mark.docker, pytest.mark.rede]


def test_falha_de_backup_dispara_aviso_ntfy(
    docker_cli, imagem_backup, rede_backup, rodar_backup, remoto_local, par_age
) -> None:
    ouvinte = f"t028-ntfy-{uuid.uuid4().hex[:8]}"
    inicia = docker_cli(
        ["run", "-d", "--name", ouvinte, "--network", rede_backup, imagem_backup,
         "sh", "-c", "nc -l -p 8080 | tee /captura"]
    )
    assert inicia.returncode == 0, inicia.stderr
    try:
        resultado = rodar_backup(
            ["backup.sh"],
            origem={"host": "inexistente", "user": "wger", "password": "x", "db": "wger"},
            par=par_age,
            env={"NTFY_URL": f"http://{ouvinte}:8080/backup"},
        )
        assert resultado.returncode != 0, "backup sem banco devia falhar"

        captura = ""
        for _ in range(20):
            captura = docker_cli(["logs", ouvinte]).stdout
            if "POST" in captura:
                break
            time.sleep(1)

        assert "POST /backup" in captura, f"nenhum POST chegou ao ntfy: {captura!r}"
        assert "Falha no backup" in captura, f"corpo do aviso errado: {captura!r}"
    finally:
        docker_cli(["rm", "-f", ouvinte])
