"""O teste mensal de restauração (backup/restore_test.sh).

Com um dump vazio cifrado no remoto, o teste de restauração tem de falhar e
dizer por quê; com um backup bom, decifra, restaura num Postgres temporário
e reporta as contagens das três tabelas esperadas.
"""

import pytest

pytestmark = [pytest.mark.docker, pytest.mark.rede]


def test_falha_com_dump_vazio(
    docker_cli, imagem_backup, rodar_backup, remoto_local, par_age
) -> None:
    cifrar = docker_cli(
        ["run", "--rm", "-v", f"{remoto_local}:/remoto", imagem_backup, "sh", "-c",
         ": > /remoto/vazio.dump && "
         f"age -r {par_age['recipient']} "
         "-o /remoto/wger-2026-10-01_0200.dump.age /remoto/vazio.dump && "
         "rm /remoto/vazio.dump"]
    )
    assert cifrar.returncode == 0, cifrar.stderr

    resultado = rodar_backup(["restore_test.sh"], par=par_age, montar_chave=True)

    assert resultado.returncode != 0, "teste de restauração aceitou um dump vazio"
    saida = resultado.stdout + resultado.stderr
    assert "FALHOU" in saida, f"saída não diz que falhou: {saida}"


def test_passa_com_backup_bom(rodar_backup, remoto_local, postgres_origem, par_age) -> None:
    gerado = rodar_backup(["backup.sh"], origem=postgres_origem, par=par_age)
    assert gerado.returncode == 0, gerado.stdout + gerado.stderr

    resultado = rodar_backup(["restore_test.sh"], par=par_age, montar_chave=True)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "public.manager_routine: 1" in resultado.stdout
    assert "public.manager_workoutlog: 1" in resultado.stdout
    assert "coach.plan_version: 1" in resultado.stdout
