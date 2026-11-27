"""Contrato do ``GET /health``: saúde do serviço para o compose e o Tailscale."""

from fastapi.testclient import TestClient

import coach
from coach.main import app


def test_health_ok() -> None:
    cliente = TestClient(app)
    resposta = cliente.get("/health")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok", "version": coach.__version__}
