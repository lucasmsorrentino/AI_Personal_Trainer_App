"""Backup de ponta a ponta com remoto rclone local (pasta) e par age de teste.

Exigido no plano do T-028: o backup gera um arquivo cifrado, com a data no
nome, que não abre sem a chave, que restaura com ela e que não deixa nada em
claro no disco. O agendador mira o próximo 02:00 de São Paulo.
"""

import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

pytestmark = [pytest.mark.docker, pytest.mark.rede]

FUSO = ZoneInfo("America/Sao_Paulo")
PADRAO_NOME = re.compile(r"^wger-\d{4}-\d{2}-\d{2}_\d{4}\.dump\.age$")


def test_backup_gera_arquivo_cifrado_com_a_data_no_nome(
    rodar_backup, remoto_local, postgres_origem, par_age
) -> None:
    antes = datetime.now(FUSO).strftime("%Y-%m-%d")
    resultado = rodar_backup(["backup.sh"], origem=postgres_origem, par=par_age)
    depois = datetime.now(FUSO).strftime("%Y-%m-%d")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    arquivos = sorted(remoto_local.glob("*.dump.age"))
    assert len(arquivos) == 1, f"esperava 1 backup, achei {[f.name for f in arquivos]}"
    nome = arquivos[0].name

    assert PADRAO_NOME.match(nome), f"nome sem data: {nome}"
    assert any(f"wger-{data}_" in nome for data in (antes, depois)), nome

    conteudo = arquivos[0].read_bytes()
    assert b"age-encryption.org" in conteudo, "arquivo não veio cifrado com age"
    assert postgres_origem["marca"].encode() not in conteudo, "dado em claro no arquivo"
    assert sorted(remoto_local.iterdir()) == arquivos, "sobrou arquivo fora do padrão no remoto"


def test_backup_nao_abre_sem_a_chave_e_restaura_com_a_chave(
    docker_cli, imagem_backup, rodar_backup, remoto_local, postgres_origem, par_age
) -> None:
    gerado = rodar_backup(["backup.sh"], origem=postgres_origem, par=par_age)
    assert gerado.returncode == 0, gerado.stdout + gerado.stderr
    nome = sorted(f.name for f in remoto_local.glob("*.dump.age"))[0]

    sem_chave = docker_cli(
        ["run", "--rm", "-v", f"{remoto_local}:/remoto", imagem_backup, "age", "-d",
         f"/remoto/{nome}", "-o", "/dev/null"]
    )
    assert sem_chave.returncode != 0, "decriptou sem a chave privada"

    restaurar = (
        "set -e; "
        f"age -d -i /chaves/age.key -o /tmp/ultimo.dump /remoto/{nome}; "
        "pg_restore --list /tmp/ultimo.dump > /dev/null; "
        "initdb -D /tmp/pg -U postgres -A trust > /dev/null; "
        "pg_ctl -D /tmp/pg -l /tmp/pg.log -o '-k /tmp -p 55432' -w start > /dev/null; "
        "pg_restore -h /tmp -p 55432 -U postgres --no-owner --no-privileges "
        "--dbname postgres /tmp/ultimo.dump; "
        "psql -h /tmp -p 55432 -U postgres -d postgres -tAc "
        "'SELECT count(*) FROM public.manager_routine'; "
        "psql -h /tmp -p 55432 -U postgres -d postgres -tAc "
        "'SELECT count(*) FROM public.manager_workoutlog'; "
        "psql -h /tmp -p 55432 -U postgres -d postgres -tAc "
        "'SELECT count(*) FROM coach.plan_version'"
    )
    com_chave = docker_cli(
        [
            "run",
            "--rm",
            "-v",
            f"{remoto_local}:/remoto",
            "-v",
            f"{par_age['arquivo']}:/chaves/age.key:ro",
            imagem_backup,
            "sh",
            "-c",
            restaurar,
        ]
    )
    assert com_chave.returncode == 0, com_chave.stdout + com_chave.stderr
    contagens = [linha.strip() for linha in com_chave.stdout.splitlines() if linha.strip()]
    assert contagens == ["1", "1", "1"], f"contagens restauradas erradas: {contagens}"


def test_agendador_mira_o_proximo_0200_de_sao_paulo(docker_cli, imagem_backup) -> None:
    resultado = docker_cli(["run", "--rm", imagem_backup, "scheduler.sh", "--proximo"])
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    alvo = int(resultado.stdout.strip())
    agora = time.time()
    assert agora < alvo <= agora + 25 * 3600, "próximo disparo fora da janela de um dia"

    hora = docker_cli(
        ["run", "--rm", imagem_backup, "sh", "-c",
         f"TZ=America/Sao_Paulo date -d @{alvo} +%H:%M"]
    )
    assert hora.stdout.strip() == "02:00", hora.stdout
