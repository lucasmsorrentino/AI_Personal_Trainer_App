"""A tentativa aceita depois de uma correção do ``v6`` guarda os avisos dela (T-091).

A revisão do T-088 apontou que ``test_warnings.py`` ficou fixado no ``v5`` e
``test_v6_retry.py`` cobre só o que vai no pedido de correção — nada cobre o
``PlanResult.warnings`` do plano aceito na 2ª tentativa. Aqui, com o padrão do
planejador (o ``v6``): a 1ª resposta prescreve joelho com o joelho bloqueado e é
recusada; a 2ª corrige para só quadril, é aceita com o aviso da regra dispensada
(``aviso.padrao_indisponivel``, R2 sem dominante de joelho) e o ``PlanResult``
sai ``ok`` com ``attempts == 2`` e o aviso em ``warnings``.

Tudo na costura de ``coach.planner.planner.plan`` com o LLM falso de
``conftest.py`` (respostas gravadas), sem rede.
"""

from collections.abc import Callable
from typing import Any

from coach.catalog import Catalog
from coach.planner.planner import PlanResult, plan
from coach.profile.model import AthleteProfile

PATTERN_UNAVAILABLE = "aviso.padrao_indisponivel"
JOELHO_BLOQUEADO = [{"regiao": "joelho", "bloqueia": True, "nota": "dor ao agachar"}]


def test_v6_accepted_retry_keeps_its_warnings(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    # 1ª resposta recusada (prescreve joelho bloqueado), 2ª aceita com aviso: o
    # plano sai ok, na 2ª tentativa, e o aviso da tentativa aceita fica em warnings
    perfil = AthleteProfile.model_validate(perfil_dict(restricoes=JOELHO_BLOQUEADO))
    spy = llm("valido", "somente_quadril")

    result = plan(perfil, catalogo, llm=spy, prompt_version="v6")

    assert isinstance(result, PlanResult)
    assert result.ok is True
    assert result.attempts == 2
    warnings = result.warnings
    assert [warning.code for warning in warnings] == [PATTERN_UNAVAILABLE]
    assert "dominante de joelho" in warnings[0].message
    assert result.violations[0]  # a 1ª tentativa foi recusada de verdade
    assert result.violations[1] == []
