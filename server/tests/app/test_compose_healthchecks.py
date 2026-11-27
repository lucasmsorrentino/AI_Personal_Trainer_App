"""O healthcheck do ``celery_worker`` aguenta a carga do notebook (T-067).

Segue um ``inspect ping`` — agora mirando só o próprio nó, com ``--timeout``
do Celery — e a janela do compose (``timeout``/``interval``/``retries``/
``start_period``) absorve o arranque sob carga, para o primeiro ``up -d``
pós-boot convergir sem segunda tentativa. O ``celery_beat`` segue dependendo
do worker saudável.
"""

import re
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
_COMPOSE_FILE = _REPO_ROOT / "compose.yaml"

_UNITS_IN_SECONDS = {"h": 3600, "m": 60, "s": 1}


def _load_compose() -> dict:
    return yaml.safe_load(_COMPOSE_FILE.read_text(encoding="utf-8"))


def _duration_seconds(text: str) -> int:
    """Converte uma duração do compose (``30s``, ``1m``, ``1m30s``) em segundos."""
    return sum(
        int(value) * _UNITS_IN_SECONDS[unit]
        for value, unit in re.findall(r"(\d+)([hms])", text)
    )


def _worker_service() -> dict:
    return _load_compose()["services"]["celery_worker"]


def _worker_healthcheck_command() -> str:
    """O comando do healthcheck como texto, em ``CMD`` ou ``CMD-SHELL``."""
    test_definition = _worker_service()["healthcheck"]["test"]
    return " ".join(test_definition[1:])


def test_worker_is_still_proven_by_an_inspect_ping() -> None:
    """O healthcheck segue um ``inspect ping``, não um mero «processo vivo»."""
    command = _worker_healthcheck_command()
    assert "celery" in command
    assert "inspect" in command, "o healthcheck deixou de provar que o worker responde"
    assert "ping" in command


def test_worker_ping_targets_only_its_own_node() -> None:
    """O ping mira ``-d celery@$$HOSTNAME``, com ``--timeout`` explícito do Celery."""
    test_definition = _worker_service()["healthcheck"]["test"]
    assert test_definition[0] == "CMD-SHELL", (
        "sem shell o $HOSTNAME não expande: o ping miraria um nó literal inexistente"
    )
    command = test_definition[1]
    assert "-d celery@$$HOSTNAME" in command, "o ping deve mirar só o próprio nó"
    assert "--timeout" in command, "o timeout do Celery deve ser explícito"


def test_worker_healthcheck_window_sustains_notebook_load() -> None:
    """Timeout ≥ 30 s e interval ≥ 60 s, com retries 3 e start_period 60 s."""
    healthcheck = _worker_service()["healthcheck"]
    assert _duration_seconds(healthcheck["timeout"]) >= 30, (
        "sob carga a checagem passava dos 5 s do oficial e o compose marcava falha"
    )
    assert _duration_seconds(healthcheck["interval"]) >= 60, (
        "cada checagem carrega o Django: a cada 10 s custa perto de um quarto de núcleo"
    )
    # Números do ticket, para o primeiro `up -d` pós-boot convergir sem segunda tentativa.
    assert healthcheck["retries"] == 3
    assert _duration_seconds(healthcheck["start_period"]) == 60


def test_hostname_uses_compose_escape() -> None:
    """No texto final do teste o nó sai como ``$HOSTNAME`` — o ``$$`` é o escape."""
    text = _COMPOSE_FILE.read_text(encoding="utf-8")
    assert "celery@$$HOSTNAME" in text, (
        "faltou o escape: um $ só seria interpolado pelo compose e viraria vazio"
    )
    assert "celery@$HOSTNAME" not in text


def test_beat_still_depends_on_healthy_worker() -> None:
    """A dependência saudável não pode virar ``service_started`` de atalho."""
    dependencies = _load_compose()["services"]["celery_beat"]["depends_on"]
    assert dependencies["celery_worker"]["condition"] == "service_healthy", (
        "a correção é o marcador do worker, não enfraquecer a dependência do beat"
    )


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("30s", 30), ("1m", 60), ("1m30s", 90), ("2m", 120)],
)
def test_compose_duration_converter(text: str, seconds: int) -> None:
    assert _duration_seconds(text) == seconds
