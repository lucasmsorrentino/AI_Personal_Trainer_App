"""A imagem Docker do Coach constrói.

Precisa do daemon (``docker``) e da rede para puxar a imagem base, por isso
leva os dois marcadores: sem Docker, pula; sem rede liberada, também.
"""

import subprocess
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[2]


@pytest.mark.docker
@pytest.mark.rede
def test_docker_build_succeeds() -> None:
    resultado = subprocess.run(
        ["docker", "build", "-t", "personal-server:t-003", "."],
        cwd=_RAIZ,
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )

    assert resultado.returncode == 0, resultado.stderr[-2000:]
