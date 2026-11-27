"""Smoke do deploy rodado de outra máquina do tailnet (T-029).

O aceite do T-029 é o smoke contra os endereços MagicDNS publicados pelo
``tailscale serve``, rodado de **outra** máquina do tailnet. wger e PowerSync
já aceitam ``--wger-url``/``--powersync-url``; o Coach, não: a checagem dele só
existia via ``docker compose exec``, que não roda fora do notebook. O
``--coach-url`` confere o ``/health`` do Coach pela URL pública, sem docker.
"""

import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import deploy.smoke as smoke


class _Handler(BaseHTTPRequestHandler):
    """Servidor falso: ``/health`` responde o JSON do Coach, o resto 200."""

    def do_GET(self) -> None:  # noqa: N802 - nome da stdlib
        corpo = (
            json.dumps({"status": "ok"}).encode()
            if self.path == "/health"
            else b"ok"
        )
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *_args: object) -> None:  # silencia o log do teste
        return


@pytest.fixture()
def servidor_local() -> str:
    """URL base de um servidor HTTP local em porta efêmera."""
    servidor = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{servidor.server_port}"
    finally:
        servidor.shutdown()


def test_coach_url_confere_por_http_sem_docker(
    servidor_local: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Com --coach-url, o /health do Coach é checado por HTTP, sem docker."""
    monkeypatch.setattr(
        smoke.subprocess,
        "run",
        lambda *_a, **_k: pytest.fail("com --coach-url o smoke não chama docker"),
    )
    codigo = smoke.main(
        [
            "--wger-url",
            servidor_local,
            "--powersync-url",
            servidor_local,
            "--coach-url",
            servidor_local,
        ]
    )
    assert codigo == 0


def test_sem_coach_url_usa_docker_exec(
    servidor_local: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem --coach-url, o Coach continua checado com docker compose exec (guard)."""
    comandos: list[list[str]] = []

    def fake_run(comando: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        comandos.append(list(comando))
        return subprocess.CompletedProcess(comando, 0, stdout='{"status": "ok"}', stderr="")

    monkeypatch.setattr(smoke.subprocess, "run", fake_run)
    codigo = smoke.main(
        ["--wger-url", servidor_local, "--powersync-url", servidor_local]
    )
    assert codigo == 0
    assert any("exec" in comando for comando in comandos), comandos
