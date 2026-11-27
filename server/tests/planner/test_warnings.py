"""Planejador (T-064): os avisos da validação chegam ao resultado do plano.

O T-058 tirou do catálogo, via restrição, padrões inteiros e criou avisos
(``aviso.*``) que não barram; a ``validate_with_warnings`` expõe o outcome
completo. O planejador passa a validá-la: só as ``violations`` reprovam e mantêm
a lógica de nova tentativa, e o ``PlanResult`` ganha ``warnings`` com os avisos
da tentativa aceita — quem pediu o plano fica sabendo que uma regra foi
dispensada (ex.: R2 sem nenhum dominante de joelho no catálogo disponível).
"""

from collections.abc import Callable
from typing import Any

from coach.catalog import Catalog
from coach.domain.violations import Violation
from coach.planner.planner import PlanResult, plan
from coach.profile.model import AthleteProfile

PATTERN_UNAVAILABLE = "aviso.padrao_indisponivel"
JOELHO_BLOQUEADO = [{"regiao": "joelho", "bloqueia": True, "nota": "dor ao agachar"}]

INVALIDAS = ("viola_joelho_quadril", "lixo", "viola_joelho_quadril")


def _warnings(result: PlanResult) -> list[Violation] | None:
    """Os avisos do resultado; ``None`` enquanto o campo não existir.

    O ``None`` é de propósito: faz o vermelho nascer por asserção (o campo exigido
    falta), e não por erro de atributo, no molde do T-058.
    """
    return getattr(result, "warnings", None)


def test_hip_only_answer_with_blocked_knee_is_accepted_with_the_pattern_warning(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    # restrição que bloqueia o joelho esvazia o padrão de joelho do catálogo: a
    # resposta só de quadril é aceita e o aviso da R2 dispensada segue no resultado
    perfil = AthleteProfile.model_validate(perfil_dict(restricoes=JOELHO_BLOQUEADO))
    result = plan(perfil, catalogo, llm=llm("somente_quadril"))
    assert result.ok is True
    assert result.violations == [[]]
    warnings = _warnings(result)
    assert warnings is not None
    assert [warning.code for warning in warnings] == [PATTERN_UNAVAILABLE]
    assert "dominante de joelho" in warnings[0].message


def test_accepted_plan_without_dispensed_rules_leaves_warnings_empty(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    # aprovado sem regra dispensada: nada em warnings
    result = plan(perfil, catalogo, llm=llm("valido"))
    assert result.ok is True
    assert _warnings(result) == []


def test_when_no_attempt_passes_warnings_stay_empty_and_violations_keep_today_shape(
    perfil: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    # nenhuma tentativa passa: warnings fica vazio e as violações de cada
    # tentativa seguem exatamente como hoje
    result = plan(perfil, catalogo, llm=llm(*INVALIDAS))
    assert result.ok is False
    assert _warnings(result) == []
    codes = [[violation.code for violation in attempt] for attempt in result.violations]
    assert codes == [["regra.joelho_quadril"], ["schema.json_invalido"], ["regra.joelho_quadril"]]


def test_warning_of_a_rejected_attempt_follows_the_violations_to_the_next_prompt(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    # 1ª resposta prescreve joelho com o joelho bloqueado: a camada 2 barra e o
    # aviso acompanha as violações — no resultado da tentativa e no prompt da
    # correção, como hoje com validate; a 2ª corrige para só quadril e o plano
    # sai com o aviso da tentativa aceita. Comportamento do caminho v5
    # (`$erros_anteriores`): o aviso viaja com as violações; no v6, padrão desde
    # o T-088, o aviso não entra na correção — o v6 está coberto por
    # `test_v6_retry_leaves_warnings_out_of_the_correction`.
    perfil = AthleteProfile.model_validate(perfil_dict(restricoes=JOELHO_BLOQUEADO))
    spy = llm("valido", "somente_quadril")
    result = plan(perfil, catalogo, llm=spy, prompt_version="v5")
    assert result.ok is True
    assert result.attempts == 2
    codes = [violation.code for violation in result.violations[0]]
    assert "catalogo.regiao_restrita" in codes
    assert PATTERN_UNAVAILABLE in codes
    assert result.violations[1] == []
    sent = spy.texts(1)
    for violation in result.violations[0]:
        assert violation.message in sent  # violações e aviso viajam juntos para a IA
    warnings = _warnings(result)
    assert warnings is not None
    assert [warning.code for warning in warnings] == [PATTERN_UNAVAILABLE]
