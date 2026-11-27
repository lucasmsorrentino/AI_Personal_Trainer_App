"""O serviço de backup no compose.yaml segue o aceito no T-028.

Agenda diária (02:00 no fuso do projeto), ``restart: unless-stopped``,
healthcheck, montagens só leitura e nenhum provedor fixo no código.
"""

from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]


def _compose() -> dict:
    return yaml.safe_load((RAIZ / "compose.yaml").read_text(encoding="utf-8"))


def test_servico_backup_com_agenda_restart_e_montagens_somente_leitura() -> None:
    servicos = _compose()["services"]
    assert "backup" in servicos, "serviço backup ausente do compose.yaml"
    servico = servicos["backup"]

    assert servico["restart"] == "unless-stopped"
    assert servico["build"] == "./backup"

    ambiente = servico["environment"]
    assert "BACKUP_HORA=${BACKUP_HORA:-02:00}" in ambiente
    assert "TZ=${TIME_ZONE:-America/Sao_Paulo}" in ambiente
    assert "BACKUP_TZ=${TIME_ZONE:-America/Sao_Paulo}" in ambiente

    assert servico["depends_on"]["db"]["condition"] == "service_healthy"
    assert "healthcheck" in servico

    montagens = ";".join(servico["volumes"])
    assert "BACKUP_RCLONE_CONFIG" in montagens, "rclone.conf não montado"
    assert "/run/backup/rclone.conf:ro" in montagens, "rclone.conf não é somente leitura"
    assert "/run/backup/keys:ro" in montagens, "chave privada não montada somente leitura"


def test_nenhum_provedor_fixo_no_codigo_de_backup() -> None:
    arquivos = sorted((RAIZ / "backup").glob("*.sh")) + [RAIZ / "compose.yaml"]
    for arquivo in arquivos:
        texto = arquivo.read_text(encoding="utf-8")
        assert "drive:" not in texto, f"{arquivo.name} amarra provedor"
        assert "oracle" not in texto.lower(), f"{arquivo.name} amarra provedor"
