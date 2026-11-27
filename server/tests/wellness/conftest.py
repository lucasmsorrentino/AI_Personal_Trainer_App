"""Infra dos testes de wellness: o gateway dublado na fronteira da rede.

O respx finge a rede como em ``tests/wger``. As categorias e medições aqui
são escritas à mão, no contrato do app (SPEC-005); as respostas gravadas
pelo spike das medições usavam outras chaves e outros nomes, e servem só
aos testes de contrato do gateway.
"""

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from coach.wger import WgerClient, WgerCredentials

_REPO_ROOT = Path(__file__).resolve().parents[2]
_FIXTURES = _REPO_ROOT / "tests" / "fixtures" / "wger"

BASE_URL = "http://wger.test"
LOGIN = "/allauth/app/v1/auth/login"


def _login_body() -> dict[str, Any]:
    """Corpo do login allauth headless (modo app): tokens em ``meta``."""
    return {
        "status": 200,
        "data": {"user": {"id": 1, "display": "x"}},
        "meta": {
            "is_authenticated": True,
            "session_token": "sessao",
            "access_token": "access-1",
            "refresh_token": "refresh-1",
        },
    }


@pytest.fixture
def fixture() -> Callable[[str], Any]:
    """Carrega uma resposta gravada do wger 2.7 pelo nome do arquivo."""

    def load(name: str) -> Any:
        return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))

    return load


@pytest.fixture
def wger() -> Iterator[respx.MockRouter]:
    """Rede falsa do wger com login pronto; qualquer rota não mapeada falha."""
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        router.post(LOGIN, name="login").mock(
            return_value=httpx.Response(200, json=_login_body())
        )
        yield router


@pytest.fixture
def client(wger: respx.MockRouter) -> Iterator[WgerClient]:
    with WgerClient(
        BASE_URL, WgerCredentials(username="atleta", password="senha-de-teste-nao-vaza")
    ) as gateway:
        yield gateway
