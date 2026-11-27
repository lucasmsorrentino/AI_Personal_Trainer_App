"""Camada 1 do validador: o texto do LLM vira ``MesocyclePlan`` ou violações de schema (T-018).

O planejador manda o plano como JSON — puro ou dentro de bloco ```` ```json ````. A camada 1
extrai o JSON, valida no modo **estrito** (``MesocyclePlan.model_validate_json(…, strict=True)``,
sem mudar o modelo do T-014: número como texto e decimal em campo inteiro são recusados, como
no schema publicado) e traduz cada erro do Pydantic para uma ``Violation`` com código estável,
caminho JSON (``days[1].exercises[3].sets``, nomes em inglês do T-014) e mensagem em PT-BR — a
lista volta ao LLM na nova tentativa, então a mensagem diz o que corrigir.

Códigos estáveis desta camada:

- ``schema.json_invalido`` — o texto não é um JSON válido (texto livre, vírgula sobrando…);
- ``schema.resposta_cortada`` — a resposta parou no limite de tokens antes de fechar o JSON
  (``finish_reason == "length"`` do LLM, T-072): o defeito não está no texto, está no tamanho;
- ``schema.campo_faltante`` — campo obrigatório ausente;
- ``schema.campo_extra`` — campo fora do contrato (``extra=forbid`` do T-014);
- ``schema.tipo_invalido`` — tipo errado (``"target_rir": "2"``, ``5.0`` em inteiro…);
- ``schema.valor_invalido`` — valor fora da lista ou da faixa (dia da semana, limites, UUID…);
- ``schema.regra_do_contrato`` — regra entre campos do próprio contrato (msg PT-BR do modelo).
"""

import re
from typing import Any

from pydantic import ValidationError
from pydantic_core import ErrorDetails

from coach.domain.plan import MesocyclePlan
from coach.domain.violations import Violation, json_path

JSON_FENCE = re.compile(r"```json[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)

JSON_INVALID = "schema.json_invalido"
TRUNCATED = "schema.resposta_cortada"
MISSING_FIELD = "schema.campo_faltante"
EXTRA_FIELD = "schema.campo_extra"
WRONG_TYPE = "schema.tipo_invalido"
BAD_VALUE = "schema.valor_invalido"
CONTRACT_RULE = "schema.regra_do_contrato"

_JSON_MESSAGE = (
    "não deu para ler o texto como JSON — confira vírgulas, aspas e chaves e mande só o "
    "JSON do plano, sem texto em volta"
)

TRUNCATED_MESSAGE = (
    "sua resposta foi cortada no limite de tamanho antes de fechar o JSON; "
    "responda com o plano inteiro de forma mais enxuta: notes e rationale curtas, "
    "sem repetir texto"
)

_TYPE_MESSAGES: dict[str, str] = {
    "int_type": "esperava um número inteiro: mande sem aspas e sem casa decimal",
    "float_type": "esperava um número decimal",
    "str_type": "esperava um texto entre aspas",
    "bool_type": "esperava true ou false",
    "uuid_type": "esperava a UUID do exercício como texto",
    "uuid_parsing": "UUID malformada: mande a UUID do exercício do catálogo, entre aspas",
    "model_type": "esperava um objeto JSON",
    "model_attributes_type": "esperava um objeto JSON",
    "list_type": "esperava uma lista JSON",
    "tuple_type": "esperava uma lista JSON",
}


def extract_json_text(text: str) -> str:
    """O JSON do plano: o conteúdo do primeiro bloco ```` ```json ```` ou o texto inteiro.

    O LLM às vezes embrulha o JSON em cercas de código; quando há bloco ```` ```json `````,
    vale só o que está dentro do primeiro deles — o resto é conversa em volta.
    """
    match = JSON_FENCE.search(text)
    return (match.group(1) if match else text).strip()


def parse_plan(text: str) -> MesocyclePlan | list[Violation]:
    """Camada 1: o texto do LLM como ``MesocyclePlan`` ou as violações de schema.

    Nunca levanta para entrada do LLM: tudo que o contrato recusa volta como
    ``list[Violation]``; o plano só volta quando é válido por inteiro.
    """
    try:
        return MesocyclePlan.model_validate_json(extract_json_text(text), strict=True)
    except ValidationError as error:
        return [_violation_of(problem) for problem in error.errors(include_url=False)]


def truncated_violation() -> Violation:
    """A violação da resposta cortada no limite de tokens (T-072).

    O planejador gera quando ``finish_reason == "length"``: o JSON veio aberto
    porque o limite de resposta do modelo chegou antes do fim, então a mensagem
    pede o plano mais enxuto — não aponta vírgula ou chave, que não é o defeito.
    """
    return Violation(code=TRUNCATED, path="", message=TRUNCATED_MESSAGE)


def _violation_of(problem: ErrorDetails) -> Violation:
    """Um erro do Pydantic vira ``Violation`` com código estável e mensagem em PT-BR."""
    kind = problem["type"]
    path = json_path(problem["loc"])
    ctx: dict[str, Any] = problem.get("ctx") or {}
    if kind == "json_invalid":
        return Violation(code=JSON_INVALID, path="", message=_JSON_MESSAGE)
    if kind == "missing":
        return Violation(code=MISSING_FIELD, path=path, message="campo obrigatório ausente")
    if kind == "extra_forbidden":
        return Violation(
            code=EXTRA_FIELD, path=path, message="campo fora do contrato do plano; remova-o"
        )
    if kind == "value_error":
        return Violation(
            code=CONTRACT_RULE,
            path=path,
            message=str(problem["msg"]).removeprefix("Value error, "),
        )
    if kind in ("enum", "literal_error"):
        expected = ctx.get("expected")
        detail = f": {expected}" if expected else ""
        return Violation(
            code=BAD_VALUE, path=path, message=f"valor fora da lista permitida{detail}"
        )
    if kind in ("greater_than_equal", "greater_than", "less_than_equal", "less_than"):
        return Violation(code=BAD_VALUE, path=path, message=_bound_message(kind, ctx))
    if kind == "string_too_long":
        limit = ctx.get("max_length")
        detail = f": no máximo {limit} caracteres" if limit is not None else ""
        return Violation(code=BAD_VALUE, path=path, message=f"texto longo demais{detail}")
    if kind in _TYPE_MESSAGES:
        return Violation(code=WRONG_TYPE, path=path, message=_TYPE_MESSAGES[kind])
    return Violation(
        code=BAD_VALUE, path=path, message="valor não aceito pelo contrato do plano"
    )


def _bound_message(kind: str, ctx: dict[str, Any]) -> str:
    """Mensagem de faixa com o limite que o Pydantic trouxe no contexto (``ge``, ``le``…)."""
    bounds = {
        "greater_than_equal": ("no mínimo", "ge"),
        "greater_than": ("mais que", "gt"),
        "less_than_equal": ("no máximo", "le"),
        "less_than": ("menos que", "lt"),
    }
    label, key = bounds[kind]
    limit = ctx.get(key)
    return f"valor fora da faixa: o campo deve ser {label} {limit}" if limit is not None else (
        "valor fora da faixa permitida pelo contrato"
    )
