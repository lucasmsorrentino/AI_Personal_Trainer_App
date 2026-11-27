"""Contrato do ``deploy/generate-env.sh`` com a interpolação do compose.

A primeira subida real (T-029) achou: o compose exige ``BACKUP_RCLONE_CONFIG``
com valor (``${BACKUP_RCLONE_CONFIG:?…}`` no serviço de backup, T-028), mas o
template ``.env.example`` traz a linha vazia — «podem ficar vazios até a F1»
reprova qualquer ``docker compose`` antes disso. O script de geração é quem
preenche um valor que mantenha a interpolação válida até a F1 (T-030) trocar
pelo caminho real do ``rclone.conf``.

Desde a volta da revisão 1 (T-066), o ``.env`` gerado não é mais simulado em
Python: o teste executa o script de verdade num diretório temporário com uma
cópia do ``.env.example`` e só a chamada externa ao Docker (linhas ``JWT_``)
é simulada, por um ``docker`` falso no ``PATH`` — padrão de
``tests/app/test_tailscale_serve_script.py`` para rodar bash no Windows.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "generate-env.sh"
_ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"

_FAKE_DOCKER = """\
#!/bin/sh
printf '%s\\n' "$*" >> "$T066_DOCKER_CALLS"
case "$*" in
  *generate-jwt-keys*)
    printf 'JWT_PRIVATE_KEY=jwt-falso-privada\\nJWT_PUBLIC_KEY=jwt-falso-publica\\n' ;;
esac
exit 0
"""


def test_generate_env_preenche_backup_rclone_config() -> None:
    """O .env gerado não deixa BACKUP_RCLONE_CONFIG vazio (exigência do compose)."""
    texto = _SCRIPT.read_text(encoding="utf-8")
    substituicoes = re.findall(r"-e \"s\|\^([A-Z0-9_]+)=\.\*\|[^|]*\|\"", texto)
    assert "BACKUP_RCLONE_CONFIG" in substituicoes, (
        "deploy/generate-env.sh não substitui BACKUP_RCLONE_CONFIG: o .env gerado "
        "deixa a linha vazia e a interpolação obrigatória do compose "
        "(${BACKUP_RCLONE_CONFIG:?…}) reprova o primeiro comando docker compose"
    )


def _rodar_generate_env(tmp_path: Path) -> subprocess.CompletedProcess[str]:
    """Roda o script de verdade com um ``docker`` simulado no ``PATH``.

    A raiz sintética (``cwd``) tem só uma cópia do ``.env.example``: o script
    não toca em mais nada do repositório. O ``docker compose run`` que geraria
    as chaves JWT é atendido pelo executável falso, que devolve duas linhas
    fictícias — sem rede, notebook nem Docker real.
    """
    sh = shutil.which("sh") or shutil.which("bash")
    if sh is None:
        pytest.skip("sem sh/bash para rodar deploy/generate-env.sh (script POSIX)")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    falso = bin_dir / "docker"
    falso.write_text(_FAKE_DOCKER, encoding="utf-8", newline="\n")
    falso.chmod(0o755)
    raiz = tmp_path / "raiz"
    raiz.mkdir()
    shutil.copyfile(_ENV_EXAMPLE, raiz / ".env.example")
    chamadas = tmp_path / "docker-calls.log"
    chamadas.touch()
    env = os.environ.copy()
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    env["T066_DOCKER_CALLS"] = str(chamadas)
    return subprocess.run(
        [sh, _SCRIPT.as_posix(), "notebook.tailnet.ts.net"],
        cwd=raiz,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_env_gerado_pelo_script_mantem_x_forwarded_proto_header_set(
    tmp_path: Path,
) -> None:
    """O .env que o generate-env.sh produz contém X_FORWARDED_PROTO_HEADER_SET=True.

    A linha não é alvo de nenhum ``sed`` do script: as expressões
    ``s|^NOME=.*`` só reescrevem as variáveis listadas, as linhas ``JWT_``
    saem (as de verdade entram depois, via docker simulado) e todo o resto
    passa do template ao ``.env`` como está. Sem a variável, o wger ignora o
    ``X-Forwarded-Proto`` e a paginação da API sai com ``http://``.
    """
    proc = _rodar_generate_env(tmp_path)
    assert proc.returncode == 0, proc.stderr
    gerado = tmp_path / "raiz" / ".env"
    linhas = gerado.read_text(encoding="utf-8").splitlines()
    assert "X_FORWARDED_PROTO_HEADER_SET=True" in linhas, (
        "o .env gerado perdeu X_FORWARDED_PROTO_HEADER_SET=True do template: "
        "o wger ignoraria o X-Forwarded-Proto e a paginação sairia com http://"
    )
    chamadas = (tmp_path / "docker-calls.log").read_text(encoding="utf-8")
    assert "generate-jwt-keys" in chamadas, (
        "o script não chamou o docker simulado para as chaves JWT: a execução "
        "não cobriu o caminho real do script (sed + cat .env.jwt >> .env)"
    )
    assert "JWT_PRIVATE_KEY=jwt-falso-privada" in linhas, (
        "as linhas JWT do docker simulado não chegaram ao .env gerado: a cópia "
        "não passou pelo fim do script (wc -l, cat e append)"
    )
