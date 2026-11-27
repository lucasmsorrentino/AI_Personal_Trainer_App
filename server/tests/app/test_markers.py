"""Comportamento dos marcadores ``docker`` e ``rede`` no ``conftest`` raiz.

Roda o pytest num diretório temporário com uma cópia fiel do ``conftest.py``
raiz, para provar o gancho real e não uma cópia escrita à mão.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

_CONFTEST_RAIZ = Path(__file__).resolve().parents[1] / "conftest.py"

_TESTE_DOCKER = '''\
import pytest


@pytest.mark.docker
def test_marcado_docker() -> None:
    raise AssertionError("não devia rodar sem Docker")
'''

_TESTE_REDE = '''\
import pytest


@pytest.mark.rede
def test_marcado_rede() -> None:
    raise AssertionError("não devia rodar sem COACH_TESTES_REDE=1")
'''


def _montar_diretorio(tmp_path: Path) -> None:
    (tmp_path / "conftest.py").write_text(
        _CONFTEST_RAIZ.read_text(encoding="utf-8"), encoding="utf-8"
    )


def _rodar_pytest(alvo: Path) -> subprocess.CompletedProcess[str]:
    ambiente = os.environ.copy()
    ambiente.pop("PYTEST_PLUGINS", None)
    ambiente.pop("PYTEST_ADDOPTS", None)
    ambiente["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-ra",
            "--basetemp",
            str(alvo / ".pytest-tmp"),
            ".",
        ],
        cwd=alvo,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
        env=ambiente,
    )


def _rodar_caso(nome_arquivo: str, conteudo: str) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory(prefix="coach-marker-") as diretorio:
        alvo = Path(diretorio)
        _montar_diretorio(alvo)
        (alvo / nome_arquivo).write_text(conteudo, encoding="utf-8")
        return _rodar_pytest(alvo)


def test_docker_marker_skips_without_docker(monkeypatch) -> None:
    monkeypatch.setenv("COACH_TESTES_DOCKER", "0")
    resultado = _rodar_caso("test_docker.py", _TESTE_DOCKER)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "1 skipped" in resultado.stdout
    assert "Docker indisponível" in resultado.stdout


def test_docker_marker_ignores_external_pytest_plugins(
    monkeypatch,
) -> None:
    monkeypatch.setenv("COACH_TESTES_DOCKER", "0")
    monkeypatch.setenv("PYTEST_PLUGINS", "plugin_externo_que_nao_existe")
    resultado = _rodar_caso("test_docker.py", _TESTE_DOCKER)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "1 skipped" in resultado.stdout
    assert "Docker indisponível" in resultado.stdout


def test_docker_marker_ignores_external_pytest_options(
    monkeypatch,
) -> None:
    monkeypatch.setenv("COACH_TESTES_DOCKER", "0")
    monkeypatch.setenv("PYTEST_ADDOPTS", "--collect-only")
    resultado = _rodar_caso("test_docker.py", _TESTE_DOCKER)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "1 skipped" in resultado.stdout
    assert "Docker indisponível" in resultado.stdout


def test_rede_marker_skips_without_env(monkeypatch) -> None:
    monkeypatch.delenv("COACH_TESTES_REDE", raising=False)
    resultado = _rodar_caso("test_rede.py", _TESTE_REDE)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "1 skipped" in resultado.stdout
    assert "COACH_TESTES_REDE=1" in resultado.stdout


def test_rede_marker_runs_when_env_set(monkeypatch) -> None:
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    resultado = _rodar_caso("test_rede.py", _TESTE_REDE)

    assert resultado.returncode == 1, resultado.stdout + resultado.stderr
    assert "1 failed" in resultado.stdout
