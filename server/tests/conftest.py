"""Saltos globais dos testes do Coach.

Testes ``@pytest.mark.docker`` pulam quando o Docker não responde; testes
``@pytest.mark.rede`` pulam a menos que ``COACH_TESTES_REDE`` seja ``1``.
A detecção do Docker pode ser forçada com ``COACH_TESTES_DOCKER``: ``1``
considera disponível, ``0`` indisponível; sem a variável, detecta com
``docker info`` e guarda o resultado na sessão.
"""

import os
import shutil
import subprocess

import pytest

_ENV_REDE = "COACH_TESTES_REDE"
_ENV_DOCKER = "COACH_TESTES_DOCKER"
_docker_disponibilidade: bool | None = None


def _chamar_docker_info() -> bool:
    """Responde se o comando ``docker info`` funciona em até 5s."""
    executavel = shutil.which("docker")
    if executavel is None:
        return False
    try:
        processo = subprocess.run(
            [executavel, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return processo.returncode == 0


def docker_disponivel() -> bool:
    """Diz se o Docker responde, honrando ``COACH_TESTES_DOCKER``."""
    global _docker_disponibilidade
    forcar = os.environ.get(_ENV_DOCKER)
    if forcar == "1":
        return True
    if forcar == "0":
        return False
    if _docker_disponibilidade is None:
        _docker_disponibilidade = _chamar_docker_info()
    return _docker_disponibilidade


def _motivo_docker_indisponivel() -> str:
    """Motivo claro do salto dos testes que precisam de Docker."""
    if shutil.which("docker") is None:
        return "Docker indisponível: executável 'docker' não encontrado"
    return "Docker indisponível: 'docker info' não respondeu em 5s"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Pula testes ``docker`` sem Docker e testes ``rede`` sem ``COACH_TESTES_REDE=1``."""
    motivo_docker = None if docker_disponivel() else _motivo_docker_indisponivel()
    for item in items:
        if motivo_docker is not None and "docker" in item.keywords:
            item.add_marker(pytest.mark.skip(reason=motivo_docker))
        if "rede" in item.keywords and os.environ.get(_ENV_REDE) != "1":
            item.add_marker(
                pytest.mark.skip(reason=f"rede externa exigida apenas com {_ENV_REDE}=1")
            )
