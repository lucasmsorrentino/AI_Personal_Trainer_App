"""Planejador (T-083): com o prompt ``v6``, a nova tentativa corrige o plano anterior.

Até o ``v5``, a nova tentativa mandava só o prompt de sistema (com os erros em
``$erros_anteriores``) e o pedido fixo: o plano recusado não voltava. No ``v6`` (template sem
o placeholder ``erros_anteriores``) o texto exato da última resposta recusada volta como mensagem
do assistente, seguido do pedido de correção com a lista do que reprova. Resposta cortada ou
que não é JSON não volta: o texto quebrado não ajuda a corrigir nada.

Tudo sem rede: o LLM é o de respostas gravadas de ``conftest.py`` ou, quando o teste precisa de
uma resposta recusada diferente, um LLM roteirizado montado aqui (e não em ``respostas/``).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from coach.catalog import Catalog
from coach.llm.records import LlmResponse
from coach.planner.planner import USER_MESSAGE, plan
from coach.profile.model import AthleteProfile
from coach.validation.schema_check import truncated_violation

RESPOSTAS = Path(__file__).resolve().parent / "respostas"
JOELHO_BLOQUEADO = [{"regiao": "joelho", "bloqueia": True, "nota": "dor ao agachar"}]
CORRECTION_TEXT = "Corrija só o que está na lista"


def _fixture_text(name: str) -> str:
    data = json.loads((RESPOSTAS / f"{name}.json").read_text(encoding="utf-8"))
    return str(data["response"]["text"])


def _another_refused_answer() -> str:
    """Uma 2ª resposta recusada, diferente da 1ª: 9 semanas de progressão furam o schema."""
    return _fixture_text("viola_joelho_quadril").replace(
        '"progression_weeks": 5', '"progression_weeks": 9'
    )


class ScriptedLlm:
    """LLM de teste: um ``(texto, finish_reason)`` por chamada, guardando as mensagens enviadas."""

    def __init__(self, *answers: tuple[str, str | None]) -> None:
        self._answers = list(answers)
        self.calls: list[list[dict[str, str]]] = []

    def complete(
        self,
        alias: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        self.calls.append(messages)
        text, finish_reason = self._answers.pop(0)
        return LlmResponse(
            text=text,
            tokens_input=1000,
            tokens_output=1000,
            latency_s=0.1,
            model="test-model",
            finish_reason=finish_reason,
        )


def _roles(messages: list[dict[str, str]]) -> list[str]:
    return [message["role"] for message in messages]


def _joined(messages: list[dict[str, str]]) -> str:
    return "\n".join(message["content"] for message in messages)


def test_v6_retry_sends_previous_plan_back(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("viola_joelho_quadril", "valido")
    result = plan(perfil, catalogo, llm=spy, prompt_version="v6")
    assert result.ok is True
    assert result.attempts == 2
    second = spy.calls[1]["messages"]
    assert _roles(second) == ["system", "user", "assistant", "user"]
    assert second[1]["content"] == USER_MESSAGE
    assert second[2]["content"] == _fixture_text("viola_joelho_quadril")


def test_v6_first_attempt_sends_system_and_user_only(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil, catalogo, llm=spy, prompt_version="v6")
    first = spy.calls[0]["messages"]
    assert _roles(first) == ["system", "user"]
    assert first[1]["content"] == USER_MESSAGE


def test_v6_retry_asks_to_fix_only_the_listed_errors(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("viola_joelho_quadril", "valido")
    result = plan(perfil, catalogo, llm=spy, prompt_version="v6")
    request = spy.calls[1]["messages"][-1]["content"]
    assert CORRECTION_TEXT in request
    assert "mantenha igual todo o resto" in request.lower()
    assert "só o JSON" in request
    violation = result.violations[0][0]
    assert f"- {violation}" in request
    assert violation.message in request


def test_v6_system_prompt_is_the_same_in_every_attempt(
    perfil: AthleteProfile, catalogo: Catalog
) -> None:
    scripted = ScriptedLlm(
        (_fixture_text("viola_joelho_quadril"), None),
        (_another_refused_answer(), None),
        (_fixture_text("valido"), None),
    )
    plan(perfil, catalogo, llm=scripted, prompt_version="v6")
    systems = [call[0]["content"] for call in scripted.calls]
    assert len(systems) == 3
    assert systems[0] == systems[1] == systems[2]


def test_v6_third_attempt_carries_only_the_second_answer(
    perfil: AthleteProfile, catalogo: Catalog
) -> None:
    first = _fixture_text("viola_joelho_quadril")
    second = _another_refused_answer()
    assert second != first
    scripted = ScriptedLlm((first, None), (second, None), (_fixture_text("valido"), None))
    result = plan(perfil, catalogo, llm=scripted, prompt_version="v6")
    assert result.attempts == 3
    third = scripted.calls[2]
    assert _roles(third) == ["system", "user", "assistant", "user"]
    assert third[2]["content"] == second
    request = third[3]["content"]
    assert result.violations[1]
    for violation in result.violations[1]:
        assert violation.message in request
    sent = _joined(third[1:])
    assert first not in sent
    for violation in result.violations[0]:
        assert violation.message not in sent


def test_v6_retry_leaves_warnings_out_of_the_correction(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    perfil = AthleteProfile.model_validate(perfil_dict(restricoes=JOELHO_BLOQUEADO))
    spy = llm("valido", "somente_quadril")
    result = plan(perfil, catalogo, llm=spy, prompt_version="v6")
    assert result.ok is True
    warnings = [v for v in result.violations[0] if v.code.startswith("aviso.")]
    errors = [v for v in result.violations[0] if not v.code.startswith("aviso.")]
    assert warnings
    assert errors  # a tentativa recusada trouxe aviso e erro, como hoje
    request = spy.calls[1]["messages"][-1]["content"]
    for error in errors:
        assert error.message in request
    for warning in warnings:
        assert warning.message not in request
        assert warning.code not in request


def test_v6_truncated_answer_is_not_sent_back(perfil: AthleteProfile, catalogo: Catalog) -> None:
    cut = '{"progression_weeks": 4, "days": [{"position": 1, "exercises": ['
    scripted = ScriptedLlm((cut, "length"), (_fixture_text("valido"), None))
    result = plan(perfil, catalogo, llm=scripted, prompt_version="v6")
    assert result.ok is True
    second = scripted.calls[1]
    assert _roles(second) == ["system", "user"]
    assert second[1]["content"].startswith(USER_MESSAGE)
    assert truncated_violation().message in second[1]["content"]
    assert cut not in _joined(second)


def test_v6_invalid_json_is_not_sent_back(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("lixo", "valido")
    result = plan(perfil, catalogo, llm=spy, prompt_version="v6")
    assert result.ok is True
    second = spy.calls[1]["messages"]
    assert _roles(second) == ["system", "user"]
    assert second[1]["content"].startswith(USER_MESSAGE)
    assert result.violations[0][0].code == "schema.json_invalido"
    assert result.violations[0][0].message in second[1]["content"]
    assert _fixture_text("lixo") not in _joined(second)


def test_v5_retry_is_unchanged(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    # guarda: nasce verde, o caminho antigo já é assim
    spy = llm("viola_joelho_quadril", "valido")
    result = plan(perfil, catalogo, llm=spy, prompt_version="v5")
    second = spy.calls[1]["messages"]
    assert _roles(second) == ["system", "user"]
    assert second[1]["content"] == USER_MESSAGE
    assert result.violations[0][0].message in second[0]["content"]
