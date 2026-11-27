"""Violation: o tipo único de erro das três camadas do validador (SPEC-001 § Violation).

Schema (T-018), catálogo (T-018) e regras do motor (T-019) devolvem ``list[Violation]``. A lista
volta ao LLM na nova tentativa e aparece ao Lucas quando o plano é recusado, por isso a mensagem é
PT-BR e nunca traz dado do perfil além do que já está no plano.
"""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

CODE_PATTERN = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$"
"""Código estável: camada e nome em ``snake_case`` (ex.: ``catalogo.exercicio_inexistente``)."""


class Violation(BaseModel):
    """Uma regra que o plano fura."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str = Field(
        pattern=CODE_PATTERN,
        description="Código estável, por camada (ex.: «schema.campo_obrigatorio», "
        "«regra.puxar_empurrar»).",
    )
    path: str = Field(
        description="Caminho JSON no plano (ex.: «days[1].exercises[3].sets»); vazio = o "
        "plano inteiro.",
    )
    message: str = Field(min_length=1, description="Mensagem em PT-BR para o LLM e para o Lucas.")

    def __str__(self) -> str:
        return f"{self.path or 'plano'}: {self.message} [{self.code}]"


def json_path(loc: Sequence[str | int]) -> str:
    """Converte a localização de um erro do Pydantic (``("days", 1)``) em ``days[1]``."""
    path = ""
    for part in loc:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += f".{part}" if path else part
    return path
