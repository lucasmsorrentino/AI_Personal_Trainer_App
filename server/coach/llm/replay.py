"""Modo de teste: devolve respostas gravadas, sem rede, sem chave e sem custo."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from coach.llm.fixtures import load_fixture
from coach.llm.records import LlmResponse


class ReplayLlm:
    """Cliente de teste que serve as respostas gravadas em fixtures.

    ``nomes`` são os fixtures na ordem das chamadas (para laços de nova
    tentativa); sem ``nomes``, toda chamada usa o próprio alias como nome.
    A resposta gravada diz de qual alias é; pedir outro é erro.
    """

    def __init__(self, *nomes: str, fixtures: Path | None = None) -> None:
        self._fixtures = fixtures
        self._nomes = list(nomes)
        self._fila_fixa = bool(nomes)

    def complete(
        self,
        alias: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        """Devolve a resposta gravada para a próxima chamada do alias."""
        if self._fila_fixa:
            if not self._nomes:
                raise RuntimeError("acabaram os nomes de fixture; cada complete consome um")
            nome = self._nomes.pop(0)
        else:
            nome = alias
        gravado = load_fixture(self._fixtures, nome)
        if gravado.alias != alias:
            msg = f"fixture {nome!r} é do alias {gravado.alias!r}, mas a chamada pediu {alias!r}"
            raise ValueError(msg)
        return gravado.response
