"""Validador em 3 camadas (T-023) com conserto (T-082): schema → conserto → catálogo → regras.

É a porta por onde todo plano do LLM passa antes de virar dado do Coach (spec § Saída
estruturada: «a validação nunca é opcional»). As camadas rodam nesta ordem:

1. **schema** (T-018, ``schema_check.parse_plan``): o texto vira ``MesocyclePlan`` no modo estrito;
2. **conserto** (T-082, ``repair.repair_plan``): alternativa inválida sai, alternativa
   obrigatória que falta é preenchida e método único é corrigido — cada mudança vira um aviso
   ``aviso.*`` que não reprova;
3. **catálogo** (T-018, ``catalog_check.check``): exercício existe, bate com o catálogo e cabe no
   equipamento, nas restrições e nas exclusões do perfil;
4. **regras do motor** (T-019, ``balance.check``): equilíbrio e estrutura do mesociclo; o
   preparo do dia (T-176, ``preparation.check``); com ``experience`` no contexto, também o nível
   do exercício (T-175, ``level.check``).

Se a camada 1 falha, não há plano para as outras olharem: só as violações de schema voltam. O
conserto nunca reprova e nunca levanta; as camadas 3 e 4 conferem **o plano consertado**, e as
violações das duas saem juntas, na ordem das camadas, para o LLM corrigir tudo de uma vez. A
camada 4 confia no padrão e na lateralidade do plano, que a camada 3 confere contra o catálogo.

Avisos (código ``aviso.*``, T-058) nunca barram o plano: quando só restam avisos, o plano volta
aprovado — e o aviso continua consultável no resultado, porque ``validate_with_warnings``
devolve o outcome completo (plano, o que barra e o que só avisa), com os avisos do conserto
junto dos outros, no sucesso e na reprovação. ``validate`` é a casca fina
de contrato antigo: o plano, ou a lista de violações com os avisos acompanhando os erros de
verdade. O catálogo que a camada 4 recebe já vem filtrado pelo perfil — equipamento, exclusões
e restrições que bloqueiam —, com o mesmo filtro do contexto do planejador.
"""

from collections.abc import Collection
from dataclasses import dataclass, field
from uuid import UUID

from coach.catalog.loader import Catalog
from coach.domain.plan import MesocyclePlan
from coach.domain.rules import BalanceThresholds, BodyEmphasis, PlanLimits
from coach.domain.violations import Violation
from coach.domain.vocab import BodyRegion, Equipment, Level
from coach.validation import balance, catalog_check, level, preparation, repair, schema_check
from coach.validation.balance import WARNING_PREFIX


@dataclass(frozen=True)
class ValidationContext:
    """O que as camadas 2 e 3 precisam além do texto, vindo do catálogo e do perfil.

    ``thresholds`` e ``limits`` já trazem as sobrescritas do perfil; ``equipment`` vazio
    significa só o peso do corpo. ``emphasis`` é a ênfase do corpo (``enfase`` do perfil,
    T-189): «pernas» ou «tronco» acendem ``regra.enfase``; ``None`` deixa a regra de fora.
    """

    catalog: Catalog
    session_minutes: int
    equipment: Collection[Equipment | str] = ()
    restricted_regions: Collection[BodyRegion | str] = ()
    excluded: Collection[UUID | str] = ()
    thresholds: BalanceThresholds = field(default_factory=BalanceThresholds)
    limits: PlanLimits = field(default_factory=PlanLimits)
    experience: Level | None = None
    emphasis: BodyEmphasis | None = None


@dataclass(frozen=True)
class ValidationOutcome:
    """O resultado completo da validação (T-058, retorno do revisor).

    ``violations`` traz só o que barra (código sem o prefixo ``aviso.``); ``warnings``, só os
    avisos ``aviso.*``. Plano aprovado: ``plan`` preenchido e ``violations`` vazia — mesmo com
    avisos. Plano reprovado: ``plan`` é ``None`` e ``violations`` não é vazia.
    """

    plan: MesocyclePlan | None
    violations: list[Violation]
    warnings: list[Violation]


def validate_with_warnings(text: str, ctx: ValidationContext) -> ValidationOutcome:
    """Valida como ``validate`` e devolve plano, violações e avisos separados.

    É a porta para o chamador que precisa do aviso também no sucesso: plano aprovado com regra
    dispensada (ex.: R2 sem dominante de joelho no catálogo disponível) volta com ``plan``
    preenchido, ``violations`` vazia e o ``aviso.padrao_indisponivel`` em ``warnings``. Como
    ``validate``, nunca levanta para texto do LLM: lixo, JSON quebrado ou plano fora das regras
    voltam como violações com código estável e mensagem PT-BR.
    """
    parsed = schema_check.parse_plan(text)
    if isinstance(parsed, list):
        return ValidationOutcome(plan=None, violations=parsed, warnings=[])
    fixed = repair.repair_plan(
        parsed, ctx.catalog, ctx.equipment, ctx.restricted_regions, ctx.excluded
    )
    violations = [
        *catalog_check.check(
            fixed.plan, ctx.catalog, ctx.equipment, ctx.restricted_regions, ctx.excluded
        ),
        *balance.check(
            fixed.plan,
            ctx.thresholds,
            ctx.limits,
            ctx.session_minutes,
            available=ctx.catalog.available(ctx.equipment, ctx.restricted_regions, ctx.excluded),
            emphasis=ctx.emphasis,
        ),
        *preparation.check(fixed.plan, ctx.catalog, ctx.limits),
        *level.check(fixed.plan, ctx.catalog, ctx.experience),
    ]
    warnings = [
        *fixed.changes,
        *(violation for violation in violations if violation.code.startswith(WARNING_PREFIX)),
    ]
    blocking = [
        violation for violation in violations if not violation.code.startswith(WARNING_PREFIX)
    ]
    if blocking:
        return ValidationOutcome(plan=None, violations=blocking, warnings=warnings)
    return ValidationOutcome(plan=fixed.plan, violations=[], warnings=warnings)


def validate(text: str, ctx: ValidationContext) -> MesocyclePlan | list[Violation]:
    """O plano, se o texto passa nas 3 camadas; senão, a lista (não vazia) de violações.

    Nunca levanta para texto do LLM: lixo, JSON quebrado ou plano fora das regras voltam como
    violações com código estável e mensagem PT-BR, prontas para a nova tentativa. Avisos
    ``aviso.*`` (T-058) não contam para reprovar: com só avisos, o plano volta aprovado; com
    violações de verdade, os avisos acompanham a lista, depois das que barram. Para ler o aviso
    também no plano aprovado, use ``validate_with_warnings``.
    """
    outcome = validate_with_warnings(text, ctx)
    if outcome.plan is not None:
        return outcome.plan
    if not outcome.warnings:
        return outcome.violations
    return [*outcome.violations, *outcome.warnings]
