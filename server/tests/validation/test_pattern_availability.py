"""T-058: R2 e R3 consideram o que as restrições deixam no catálogo.

O filtro de «disponível» é o mesmo do contexto do planejador: equipamento, exercícios
excluídos e restrições que bloqueiam. Quando o filtro esvazia um padrão (ex.: restrição no
joelho que deixa o catálogo sem nenhum dominante de joelho), a regra que pressupõe os dois
lados sai e a validação emite ``aviso.padrao_indisponivel`` — aviso não barra o plano
(decisão do arquiteto, 08/11/2026). A R17 (pernas em 2 dias) continua valendo.

Tudo passa pelo validador de propósito: é ele que aplica o filtro do perfil ao catálogo,
como o prompt do planejador faz. O aviso precisa estar no resultado mesmo quando o plano é
aprovado (retorno do revisor): ``validate_with_warnings`` devolve o outcome completo.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.rules import BalanceThresholds, PlanLimits
from coach.domain.violations import Violation
from coach.domain.vocab import BodyRegion, Equipment
from coach.validation import pipeline
from coach.validation.pipeline import ValidationContext, validate

REPO = Path(__file__).resolve().parents[2]
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"

ALL_EQUIPMENT = frozenset(Equipment)
KNEE = (BodyRegion.KNEE,)
HIP = (BodyRegion.HIP,)
NO_LEGS = (BodyRegion.KNEE, BodyRegion.HIP)

# Índices do exemplo (coach/domain/examples/valid_3x_full_body.json):
# Treino A = days[0]: 2 força joelho, 4 quadril unilateral · Treino B = days[1]: 3 terra
# romeno (quadril, bilateral) · Treino C = days[2]: 4 afundo (joelho unilateral).

# UUIDs do catálogo mini usados nas trocas (tudo dominante de quadril):
ROMANIAN_DEADLIFT_DUMBBELLS = "65d12ecf-54b8-466d-a412-e55c396cad69"  # bilateral, básico
SINGLE_LEG_RDL_BODYWEIGHT = "957ca37c-b6d7-4c30-8ba9-9512b0fa2659"  # unilateral, só o corpo
GOBLET_SQUAT = "b7c6a444-90ea-4f5b-9fea-748311606eaa"  # dominante de joelho bilateral
HIP_THRUST_BENCH = "af77220c-098c-47c2-9f8c-92a651998903"  # quadril bilateral, com banco
GLUTE_BRIDGE = "76d78b59-e045-4c36-9442-02af791accde"  # ponte de glúteo, só o corpo
# alternativas de preparo que carregam joelho (saem no plano sem joelho):
ANKLE_ROCK_KNEELING = "fa5252d3-973c-4b35-9324-a02460545283"
OPEN_BOOK = "164b83aa-195e-4eed-b820-b81df950d9bb"  # rotação torácica, sem joelho

# os unilaterais de pernas do catálogo mini (bloquear todos esvazia o padrão unilateral):
UNILATERAL_LEGS = (
    "a3f53507-f032-406d-a75f-e1b06a31901e",  # agachamento búlgaro com halteres
    "9c4bec57-8cc2-41b7-99db-4b023aad485c",  # afundo reverso com halteres
    "bbccff1d-d6e2-4615-9990-f85116a917f2",  # terra unilateral com halter
    "957ca37c-b6d7-4c30-8ba9-9512b0fa2659",  # terra romeno unilateral com o corpo
    "8a3e08ab-4e97-4aee-897a-60d8693b9b43",  # agachamento em passada com halteres
    "7ce489d2-1948-46de-aa80-277b2ca737aa",  # búlgaro com apoio no banco
)

PATTERN_UNAVAILABLE = "aviso.padrao_indisponivel"


@pytest.fixture
def catalog() -> Catalog:
    return load_catalog(CATALOG_MINI)


def _context(catalogo: Catalog, **overrides: Any) -> ValidationContext:
    values: dict[str, Any] = {
        "catalog": catalogo,
        "equipment": ALL_EQUIPMENT,
        "restricted_regions": (),
        "excluded": (),
        "thresholds": BalanceThresholds(),
        "limits": PlanLimits(),
        "session_minutes": 70,
    }
    values.update(overrides)
    return ValidationContext(**values)


def _text(mutate: Callable[[dict[str, Any]], None] | None = None) -> str:
    data = example_plan().model_dump(mode="json")
    if mutate is not None:
        mutate(data)
    return json.dumps(data, ensure_ascii=False)


def _codes(violations: list[Violation]) -> set[str]:
    return {violation.code for violation in violations}


def _with_warnings(text: str, ctx: ValidationContext) -> pipeline.ValidationOutcome | None:
    """O outcome de ``validate_with_warnings``; ``None`` enquanto a API não existir.

    O ``None`` é de propósito: faz o vermelho nascer por asserção (a função exigida falta),
    e não por erro de importação, que derrubaria a coleta do arquivo inteiro.
    """
    call = getattr(pipeline, "validate_with_warnings", None)
    return None if call is None else call(text, ctx)


def _hip_only(data: dict[str, Any]) -> None:
    """Troca os exercícios de joelho por dominantes de quadril equivalentes do mini.

    O Treino A ganha terra romeno com halteres no lugar do agachamento e o Treino C, terra
    romeno unilateral com o corpo no lugar do afundo; as alternativas deles saem, porque
    carregam joelho. Sem o joelho no catálogo, o plano fica válido exceto pela R2 (joelho 0 ×
    quadril 12).
    """
    data["days"][0]["exercises"][2].update(
        exercise_id=ROMANIAN_DEADLIFT_DUMBBELLS, pattern="dominante_de_quadril", alternatives=[]
    )
    data["days"][2]["exercises"][4].update(
        exercise_id=SINGLE_LEG_RDL_BODYWEIGHT, pattern="dominante_de_quadril", alternatives=[]
    )


def _bilateral_legs(data: dict[str, Any]) -> None:
    """Troca os unilaterais de pernas por bilaterais, mantendo joelho 6 × quadril 6.

    Sem nenhum unilateral de pernas no plano (0 de 12), a R3 passa a ser violada — a não ser
    que nenhum unilateral de pernas exista no catálogo disponível.
    """
    data["days"][0]["exercises"][4].update(
        exercise_id=ROMANIAN_DEADLIFT_DUMBBELLS,
        pattern="dominante_de_quadril",
        laterality="bilateral",
        starting_side="ambos",
        alternatives=[],
    )
    data["days"][2]["exercises"][4].update(
        exercise_id=GOBLET_SQUAT,
        pattern="dominante_de_joelho",
        laterality="bilateral",
        starting_side="ambos",
        alternatives=[],
    )


def _no_legs(data: dict[str, Any]) -> None:
    """Todas as séries de trabalho de pernas viram core (a mesma mutação do test_balance)."""
    for day, index in ((0, 2), (0, 4), (1, 3), (2, 4)):
        data["days"][day]["exercises"][index]["pattern"] = "core"


# --- R2: joelho × quadril -------------------------------------------------------------------


def test_hip_only_plan_is_approved_when_knee_is_blocked(catalog: Catalog) -> None:
    # restrição no joelho tira todo dominante de joelho do catálogo: a R2 sai com aviso e o
    # plano só de quadril passa (antes, «joelho (0) e quadril (20)» barrava todo plano) — e o
    # aviso segue no resultado, consultável pelo chamador mesmo com o plano aprovado
    outcome = _with_warnings(_text(_hip_only), _context(catalog, restricted_regions=KNEE))
    assert outcome is not None
    assert isinstance(outcome.plan, MesocyclePlan)
    assert outcome.violations == []
    assert [warning.code for warning in outcome.warnings] == [PATTERN_UNAVAILABLE]
    assert "dominante de joelho" in outcome.warnings[0].message


def test_the_same_hip_only_plan_still_violates_knee_hip_with_the_whole_catalog(
    catalog: Catalog,
) -> None:
    # sem a restrição, o catálogo tem joelho de sobra e a violação volta (guarda do filtro)
    result = validate(_text(_hip_only), _context(catalog))
    assert isinstance(result, list)
    assert _codes(result) == {"regra.joelho_quadril"}


def test_knee_blocked_example_reports_the_warning_beside_the_catalog_violations(
    catalog: Catalog,
) -> None:
    # o exemplo ainda prescreve joelho: a camada 2 barra os exercícios, a R2 não soma violação
    # e o aviso acompanha a lista
    result = validate(_text(), _context(catalog, restricted_regions=KNEE))
    assert isinstance(result, list)
    codes = _codes(result)
    assert "catalogo.regiao_restrita" in codes
    assert PATTERN_UNAVAILABLE in codes
    assert "regra.joelho_quadril" not in codes


def test_hip_blocked_catalog_also_reports_the_warning(catalog: Catalog) -> None:
    # o caso simétrico: sem dominante de quadril no catálogo, a R2 também não se aplica
    result = validate(_text(), _context(catalog, restricted_regions=HIP))
    assert isinstance(result, list)
    codes = _codes(result)
    assert "catalogo.regiao_restrita" in codes
    assert PATTERN_UNAVAILABLE in codes
    assert "regra.joelho_quadril" not in codes


# --- R3: unilateral de pernas ---------------------------------------------------------------


def test_plan_without_unilateral_legs_is_approved_when_none_is_available(
    catalog: Catalog,
) -> None:
    # excluídos os unilaterais de pernas do mini, o padrão some do catálogo: a R3 sai com
    # aviso e o plano só de bilaterais passa — com o aviso no resultado aprovado
    outcome = _with_warnings(_text(_bilateral_legs), _context(catalog, excluded=UNILATERAL_LEGS))
    assert outcome is not None
    assert isinstance(outcome.plan, MesocyclePlan)
    assert outcome.violations == []
    assert [warning.code for warning in outcome.warnings] == [PATTERN_UNAVAILABLE]
    assert "unilateral de pernas" in outcome.warnings[0].message


def test_the_same_plan_still_violates_unilateral_with_the_whole_catalog(
    catalog: Catalog,
) -> None:
    # com unilaterais disponíveis, a violação volta (guarda do filtro)
    result = validate(_text(_bilateral_legs), _context(catalog))
    assert isinstance(result, list)
    assert _codes(result) == {"regra.unilateral_pernas"}


# --- R17: pernas em 2 dias continua valendo -------------------------------------------------


def test_plan_without_legs_still_violates_leg_days_with_no_leg_available(
    catalog: Catalog,
) -> None:
    # sem nenhum exercício de pernas no catálogo, a R17 continua barrando; os avisos da R2 e
    # da R3 acompanham, sem substituir a violação
    result = validate(_text(_no_legs), _context(catalog, restricted_regions=NO_LEGS))
    assert isinstance(result, list)
    codes = _codes(result)
    assert "regra.pernas_dias" in codes
    assert PATTERN_UNAVAILABLE in codes


# --- o aviso --------------------------------------------------------------------------------


def test_the_warning_message_does_not_expose_the_profile(catalog: Catalog) -> None:
    # a mensagem nomeia o padrão que falta, nunca o motivo (equipamento, restrição ou exclusão)
    result = validate(_text(), _context(catalog, restricted_regions=KNEE))
    assert isinstance(result, list)
    codes = _codes(result)
    assert PATTERN_UNAVAILABLE in codes
    warning = next(v for v in result if v.code == PATTERN_UNAVAILABLE)
    assert "dominante de joelho" in warning.message
    lowered = warning.message.lower()
    for word in ("equipamento", "restri", "exclu"):
        assert word not in lowered


def test_equipment_also_feeds_the_availability_of_patterns(catalog: Catalog) -> None:
    # sem barra, banco e halteres nenhum exercício de joelho sobra: o aviso aparece também
    # quando quem esvazia o padrão é o equipamento, não a restrição
    equipment = ALL_EQUIPMENT - {Equipment.BARBELL, Equipment.BENCH, Equipment.DUMBBELLS}
    result = validate(_text(), _context(catalog, equipment=equipment))
    assert isinstance(result, list)
    codes = _codes(result)
    assert "catalogo.equipamento_indisponivel" in codes
    assert PATTERN_UNAVAILABLE in codes
    assert "regra.joelho_quadril" not in codes


# --- o aviso no resultado da validação (retorno do revisor) ----------------------------------


def test_rejected_plan_keeps_blocking_violations_and_warnings_together(
    catalog: Catalog,
) -> None:
    # reprovado: plan é None, violations traz só o que barra e o aviso segue em warnings —
    # o chamador não precisa escolher entre o erro real e a explicação da regra dispensada.
    # T-082: os avisos do conserto (alternativas que carregam joelho são retiradas)
    # acompanham o da R2 em warnings
    outcome = _with_warnings(_text(), _context(catalog, restricted_regions=KNEE))
    assert outcome is not None
    assert outcome.plan is None
    assert "catalogo.regiao_restrita" in _codes(outcome.violations)
    assert not _codes(outcome.violations) & {PATTERN_UNAVAILABLE}
    warning_codes = _codes(outcome.warnings)
    assert PATTERN_UNAVAILABLE in warning_codes
    assert warning_codes <= {PATTERN_UNAVAILABLE, "aviso.alternativa_retirada"}


def test_clean_approval_has_empty_warnings(catalog: Catalog) -> None:
    # aprovado sem regra dispensada: nada em warnings nem em violations
    outcome = _with_warnings(_text(), _context(catalog))
    assert outcome is not None
    assert isinstance(outcome.plan, MesocyclePlan)
    assert outcome.violations == []
    assert outcome.warnings == []


def test_validate_still_returns_the_plan_when_only_warnings_remain(catalog: Catalog) -> None:
    # guarda (nasce verde): validate mantém o contrato de hoje — o plano, quando só restam
    # avisos — porque o planejador continua chamando validate (decisão do arquiteto)
    result = validate(_text(_hip_only), _context(catalog, restricted_regions=KNEE))
    assert isinstance(result, MesocyclePlan)
