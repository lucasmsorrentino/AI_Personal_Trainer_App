"""Exceções tipadas do gateway do wger.

Erros da API viram uma subclasse de :class:`WgerError` com ``status_code`` e o
corpo da resposta (``body``). :class:`WgerWriteRefused` é a recusa do próprio
gateway (escrita fora da regra), sempre levantada antes de sair para a rede.
"""

from typing import Any


class WgerError(Exception):
    """Erro ao falar com o wger; ``status_code`` e ``body`` quando houve resposta."""

    def __init__(self, message: str, *, status_code: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class WgerAuthError(WgerError):
    """Login, refresh ou permissão recusados (HTTP 400 no login, 401, 403)."""


class WgerNotFound(WgerError):
    """Recurso inexistente (HTTP 404) ou UUID de exercício fora do catálogo local."""


class WgerValidationError(WgerError):
    """O wger recusou o corpo (HTTP 400); ``body`` traz os erros por campo."""


class WgerUnavailable(WgerError):
    """Falha de rede: o wger não respondeu."""


class WgerWriteRefused(WgerError):
    """O gateway recusou a escrita antes da rede (DELETE, PUT/PATCH fora da rota, alvo alheio)."""
