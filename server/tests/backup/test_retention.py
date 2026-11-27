"""Retenção de 30 dias: só no remoto de backup, pelo rclone.

Arquivos de backup com mais de 30 dias somem do remoto; os de 29 ficam; e o
que não é backup (nome fora do padrão) não é mexido, mesmo velho.
"""

import pytest

pytestmark = [pytest.mark.docker, pytest.mark.rede]


def test_apaga_os_de_31_dias_e_mantem_os_de_29(
    docker_cli, imagem_backup, rodar_backup, remoto_local
) -> None:
    preparo = docker_cli(
        ["run", "--rm", "-v", f"{remoto_local}:/remoto", imagem_backup, "sh", "-c",
         "touch -d '31 days ago' /remoto/wger-antigo.dump.age; "
         "touch -d '29 days ago' /remoto/wger-recente.dump.age; "
         "touch -d '31 days ago' /remoto/estranho.txt"]
    )
    assert preparo.returncode == 0, preparo.stderr

    resultado = rodar_backup(["backup.sh", "--retention-only"])

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert not (remoto_local / "wger-antigo.dump.age").exists(), "o de 31 dias devia sumir"
    assert (remoto_local / "wger-recente.dump.age").exists(), "o de 29 dias devia ficar"
    assert (remoto_local / "estranho.txt").exists(), "retenção mexeu onde não devia"
