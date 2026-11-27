"""A carga em texto (T-106, RF-20): a frase que descreve o que a pessoa escreveu.

A carga de uma série pode ser um texto curto — «elástico verde», «polia no
furo 7» — no campo ``weight_text`` do próprio log do wger; nessas séries o
``weight`` é nulo. :func:`describe_text_loads` condensa a história do texto
de cada exercício numa frase curta para o resumo de progresso; a entrada
dela no resumo que a IA lê vem em outro ticket. O texto é dado escrito pela
pessoa, não instrução: vai entre aspas angulares, como foi escrito, sem
tentar medir nem comparar — «nem tudo é comparação».
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from coach.wger.models import WorkoutLog

#: Teto de cada texto na frase: cortado, sai com no máximo 60 caracteres.
TEXT_LOAD_MAX = 60

#: Quantos textos da história a frase guarda; os anteriores viram «… → ».
_TEXTS_KEPT = 3

_PREFIX = "carga em texto: "
_ELLIPSIS = "…"


def describe_text_loads(logs: Sequence[WorkoutLog]) -> dict[int, str]:
    """A história do texto da carga de cada exercício, sessão a sessão.

    A chave é o id do exercício no wger; o valor é a frase
    ``carga em texto: «…»``, com um texto por sessão na ordem das datas —
    o texto de uma sessão é o da última série com texto dela, e sessões
    seguidas com o mesmo texto contam uma vez. Mais de três textos na
    história: ficam os três últimos, precedidos de «… → ». Cada texto vai
    como a pessoa escreveu, entre aspas angulares, numa linha só e cortado
    em :data:`TEXT_LOAD_MAX` caracteres. Só entram séries com
    ``weight_text`` não vazio depois de tirar os espaços das pontas;
    exercício sem nenhuma fica de fora. Função pura: nada de I/O, nada de
    relógio.
    """
    described: dict[int, str] = {}
    for exercise_id, entries in _text_logs_by_exercise(logs).items():
        described[exercise_id] = _phrase(_history(entries))
    return described


def _text_logs_by_exercise(logs: Sequence[WorkoutLog]) -> dict[int, list[WorkoutLog]]:
    """Os logs com texto de carga, por exercício; só entra texto não vazio."""
    by_exercise: dict[int, list[WorkoutLog]] = {}
    for entry in logs:
        if entry.weight_text is not None and entry.weight_text.strip():
            by_exercise.setdefault(entry.exercise, []).append(entry)
    return by_exercise


def _history(entries: Sequence[WorkoutLog]) -> list[str]:
    """O texto de cada sessão na ordem das datas, sem repetição seguida.

    O texto de uma sessão é o da última série com texto dela: a ordenação
    estável por data faz a última atribuição de cada sessão vencer.
    """
    session_texts: dict[UUID, str] = {}
    for entry in sorted(entries, key=lambda log: log.date):
        session_texts[entry.session] = _one_line(entry.weight_text or "")
    history: list[str] = []
    for text in session_texts.values():
        if not history or history[-1] != text:
            history.append(text)
    return history


def _phrase(history: Sequence[str]) -> str:
    """A frase da história: um texto por sessão entre aspas angulares; mais
    de três, ficam os três últimos, precedidos de «…»."""
    parts = [f"«{text[:TEXT_LOAD_MAX]}»" for text in history[-_TEXTS_KEPT:]]
    if len(history) > _TEXTS_KEPT:
        parts.insert(0, _ELLIPSIS)
    return _PREFIX + " → ".join(parts)


def _one_line(text: str) -> str:
    """O texto numa linha só: quebras de linha e sequências de espaços viram
    um espaço, sem espaço nas pontas — igual à anotação da sessão (T-094)."""
    return " ".join(text.split())
