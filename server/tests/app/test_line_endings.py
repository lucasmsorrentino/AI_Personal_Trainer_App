"""O ``.gitattributes`` fixa LF no checkout dos arquivos que rodam nos containers.

Neste PC o git usa ``core.autocrlf=true``: o índice guarda LF, mas todo checkout
grava CRLF. Um ``deploy/postgres/01-init-schemas.sh`` com CRLF falha dentro do
container com «bad interpreter», os schemas não nascem e o PowerSync fica
reiniciando — o bug que o T-008 achou ao subir a stack num worktree novo.
"""

import subprocess
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[2]

_EXtensoes_texto = ["*.sh", "*.py", "*.yaml", "*.yml", "*.conf"]


def _rastreados(*padroes: str) -> list[str]:
    """Lista os arquivos rastreados que casam com os padroes de caminho."""
    saida = subprocess.run(
        ["git", "ls-files", "--", *padroes],
        cwd=_RAIZ,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [linha for linha in saida.splitlines() if linha]


def _eol(caminho: str) -> str:
    """Responde o atributo ``eol`` que o git resolve para o caminho."""
    saida = subprocess.run(
        ["git", "check-attr", "eol", "--", caminho],
        cwd=_RAIZ,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return saida.rsplit(": ", 1)[-1]


def test_tracked_text_extensions_checkout_as_lf() -> None:
    """Todo ``*.sh``, ``*.py``, ``*.yaml``, ``*.yml`` e ``*.conf`` sai LF."""
    arquivos = _rastreados(*_EXtensoes_texto)
    assert arquivos, "esperava arquivos de texto rastreados para cobrir"
    for arquivo in arquivos:
        assert _eol(arquivo) == "lf", arquivo


def test_everything_under_deploy_and_backup_checks_out_as_lf() -> None:
    """Tudo em ``deploy/`` e ``backup/`` sai LF, sem olhar a extensão."""
    arquivos = _rastreados("deploy/", "backup/")
    assert arquivos, "esperava arquivos em deploy/ rastreados para cobrir"
    for arquivo in arquivos:
        assert _eol(arquivo) == "lf", arquivo
    # ``backup/`` ainda não tem arquivos rastreados; a regra já vale para o
    # primeiro que nascer (``check-attr`` casa o padrão sem o arquivo existir).
    assert _eol("backup/postgres/dump.sql") == "lf", "backup/"


def test_dockerfile_and_compose_yaml_checkout_as_lf() -> None:
    """``Dockerfile`` e ``compose.yaml`` saem LF."""
    assert _eol("Dockerfile") == "lf", "Dockerfile"
    assert _eol("compose.yaml") == "lf", "compose.yaml"


def test_deploy_shell_scripts_checkout_executable() -> None:
    """Os ``.sh`` de ``deploy/`` saem executáveis no checkout e no ``git archive``.

    O runbook chama ``./deploy/generate-env.sh`` direto; sem o bit de execução o
    ``git archive | tar -x`` do notebook entrega 644 e o passo falha com
    «Permission denied» — achado da primeira subida real (T-029).
    """
    saida = subprocess.run(
        ["git", "ls-files", "-s", "--", "deploy/*.sh"],
        cwd=_RAIZ,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    arquivos = [linha for linha in saida.splitlines() if linha]
    assert arquivos, "esperava scripts .sh em deploy/ rastreados para cobrir"
    for linha in arquivos:
        modo, _, caminho = linha.split(maxsplit=2)
        assert modo == "100755", caminho
