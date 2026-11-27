"""Planejador (T-072): resposta cortada no limite vira `schema.resposta_cortada`.

Com `finish_reason == "length"`, o JSON veio aberto porque a resposta parou no
limite de tokens — não porque a IA errou vírgula. A violação nova diz isso à IA
no `$erros_anteriores` e, com as 3 tentativas cortadas, o aviso final aponta ao
Lucas o limite de resposta e onde ele mora (`config/litellm.yaml`).
"""

from __future__ import annotations

from typing import Any

from coach.catalog import Catalog
from coach.llm.records import LlmResponse
from coach.planner.planner import MAX_ATTEMPTS, plan
from coach.profile.model import AthleteProfile

TRUNCATED_JSON = '{"progression_weeks": 4, "days": [{"position": 1, "exercises": ['


class TruncatingLlm:
    """LLM de teste: sempre o mesmo JSON cortado, com o `finish_reason` dado.

    Guarda os prompts renderizados, um por chamada, para conferir o que a IA
    recebeu em `$erros_anteriores` na tentativa seguinte.
    """

    def __init__(self, finish_reason: str | None, tokens_output: int = 16000) -> None:
        self._finish_reason = finish_reason
        self._tokens_output = tokens_output
        self.prompts: list[str] = []

    def complete(
        self,
        alias: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        self.prompts.append("\n".join(message["content"] for message in messages))
        return LlmResponse(
            text=TRUNCATED_JSON,
            tokens_input=1000,
            tokens_output=self._tokens_output,
            latency_s=0.1,
            model="test-model",
            finish_reason=self._finish_reason,
        )


def test_length_attempt_becomes_resposta_cortada_instead_of_json_invalido(
    perfil: AthleteProfile, catalogo: Catalog
) -> None:
    result = plan(perfil, catalogo, llm=TruncatingLlm("length"))

    codes = [[violation.code for violation in attempt] for attempt in result.violations]
    assert codes == [["schema.resposta_cortada"]] * MAX_ATTEMPTS
    assert result.ok is False


def test_retry_prompt_asks_for_a_shorter_answer(
    perfil: AthleteProfile, catalogo: Catalog
) -> None:
    llm = TruncatingLlm("length")

    plan(perfil, catalogo, llm=llm)

    assert len(llm.prompts) == MAX_ATTEMPTS
    assert "de forma mais enxuta" in llm.prompts[1]
    assert "confira vírgulas" not in llm.prompts[1]


def test_all_attempts_truncated_final_warning_cites_response_limit(
    perfil: AthleteProfile, catalogo: Catalog
) -> None:
    llm = TruncatingLlm("length", tokens_output=16000)

    result = plan(perfil, catalogo, llm=llm)

    assert result.warning is not None
    assert "limite de resposta" in result.warning
    assert "16000 tokens de saída" in result.warning
    assert "max_tokens" in result.warning
    assert "config/litellm.yaml" in result.warning


def test_same_truncated_json_with_stop_stays_json_invalido(
    perfil: AthleteProfile, catalogo: Catalog
) -> None:
    result = plan(perfil, catalogo, llm=TruncatingLlm("stop"))

    codes = [[violation.code for violation in attempt] for attempt in result.violations]
    assert codes == [["schema.json_invalido"]] * MAX_ATTEMPTS
