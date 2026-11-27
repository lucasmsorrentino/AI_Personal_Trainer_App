"""Transporte HTTP do gateway: a última barreira antes da rede.

O wger apaga em cascata (rotina → dias → slots → entradas → configs → sessões →
logs) e não tem desfazer. Por isso, mesmo que algum código chame o ``httpx``
direto, o transporte recusa com :class:`WgerWriteRefused`, sem sair para a rede:

- DELETE, sempre;
- PUT, sempre;
- PATCH fora de ``/api/v2/routine/{id}/`` (nome e datas da rotina criada na sessão);
- qualquer método fora de GET, HEAD, OPTIONS, POST e PATCH;
- cabeçalhos de sobrescrita de método (``X-HTTP-Method-Override`` e afins).
"""

import re

import httpx

from coach.wger.errors import WgerWriteRefused

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "POST"})
_PATCH_ALLOWED = (re.compile(r"/api/v2/routine/\d+/"),)
_OVERRIDE_HEADERS = ("x-http-method-override", "x-http-method", "x-method-override")


def check_request(request: httpx.Request, *, base_path: str = "") -> None:
    """Levanta :class:`WgerWriteRefused` se a requisição fere a regra «nunca apagar»."""
    method = request.method.upper()
    path = request.url.path
    for header in _OVERRIDE_HEADERS:
        if header in request.headers:
            raise WgerWriteRefused(f"cabeçalho {header} recusado: {method} {path}")
    if method in _SAFE_METHODS:
        return
    if method == "PATCH":
        prefix = base_path.rstrip("/")
        if path.startswith(prefix + "/"):
            relative = path[len(prefix) :]
            if any(allowed.fullmatch(relative) for allowed in _PATCH_ALLOWED):
                return
    raise WgerWriteRefused(f"{method} {path} recusado: o Coach nunca apaga nem edita fora da regra")


class GuardedTransport(httpx.BaseTransport):
    """Envolve outro transporte do httpx e aplica :func:`check_request` antes dele."""

    def __init__(self, inner: httpx.BaseTransport, *, base_path: str = "") -> None:
        self._inner = inner
        self._base_path = base_path

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        check_request(request, base_path=self._base_path)
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()
