"""Autenticação no wger 2.7: JWT do allauth headless (modo app) com refresh rotativo.

Fluxo provado no spike T-008 (``docs/spikes/S-api-rotinas.md`` › «Autenticação»):

1. ``POST /allauth/app/v1/auth/login`` com usuário e senha → ``meta.access_token``
   e ``meta.refresh_token`` (access de 10 min; refresh de 120 dias);
2. ``POST /allauth/app/v1/tokens/refresh`` com o refresh → um par **novo** em
   ``data``; o refresh antigo passa a ser recusado;
3. ``Authorization: Bearer <access>`` nas rotas ``/api/v2/``.

O AXES do wger bloqueia o IP depois de 30 logins falhos, então o gestor nunca
insiste: refresh recusado vira no máximo um login novo; login recusado vira
:class:`WgerAuthError` na hora.
"""

from dataclasses import dataclass, field
from typing import Any

import httpx

from coach.wger.errors import WgerAuthError, WgerUnavailable

LOGIN_PATH = "/allauth/app/v1/auth/login"
REFRESH_PATH = "/allauth/app/v1/tokens/refresh"


@dataclass(frozen=True)
class WgerCredentials:
    """Usuário e senha do wger; a senha nunca aparece no ``repr``."""

    username: str
    password: str = field(repr=False)


class TokenManager:
    """Guarda o par de tokens em memória e o renova com rotação."""

    def __init__(self, http: httpx.Client, credentials: WgerCredentials) -> None:
        self._http = http
        self._credentials = credentials
        self._access: str | None = None
        self._refresh: str | None = None

    def access_token(self) -> str:
        """Token de acesso vigente; faz o login na primeira vez."""
        if self._access is None:
            self.login()
        if self._access is None:
            raise WgerAuthError("login sem access_token")
        return self._access

    def login(self) -> None:
        """Login com usuário e senha; recusa vira :class:`WgerAuthError`."""
        body = {"username": self._credentials.username, "password": self._credentials.password}
        payload = self._post(LOGIN_PATH, body, "login")
        self._store(payload.get("meta"), "login")

    def renew(self) -> None:
        """Renova o access: refresh rotativo; se o refresh for recusado, um login novo."""
        if self._refresh is not None:
            try:
                payload = self._post(REFRESH_PATH, {"refresh_token": self._refresh}, "refresh")
                self._store(payload.get("data"), "refresh")
                return
            except WgerAuthError:
                self._access = self._refresh = None
        self.login()

    def _post(self, path: str, body: dict[str, str], what: str) -> dict[str, Any]:
        try:
            response = self._http.post(path, json=body)
        except httpx.TransportError as exc:
            raise WgerUnavailable(f"wger não respondeu ao {what}: {exc}") from exc
        if response.status_code != 200:
            raise WgerAuthError(
                f"{what} recusado pelo wger (HTTP {response.status_code})",
                status_code=response.status_code,
                body=_safe_body(response),
            )
        payload = response.json()
        if not isinstance(payload, dict):
            raise WgerAuthError(f"{what}: resposta inesperada do wger", status_code=200)
        return payload

    def _store(self, tokens: Any, what: str) -> None:
        if not isinstance(tokens, dict):
            raise WgerAuthError(f"{what}: resposta sem tokens", status_code=200)
        access = tokens.get("access_token")
        refresh = tokens.get("refresh_token")
        if not isinstance(access, str) or not access or not isinstance(refresh, str):
            raise WgerAuthError(f"{what}: resposta sem access_token/refresh_token", status_code=200)
        self._access = access
        self._refresh = refresh or None


def _safe_body(response: httpx.Response) -> Any:
    """Corpo do erro para diagnóstico; sem eco de credencial (o allauth não ecoa)."""
    try:
        return response.json()
    except ValueError:
        return response.text[:500]
