"""Regras das três versões do treino na camada 3 (RF-17; SPEC-002 § Regras, R18–R22).

Um teste por violação, mutando o exemplo do T-014: a duração da curta e da média vêm dos
tetos de ``PlanLimits`` (padrões 25 e 40 min, ajustáveis no perfil); a curta de todo dia
tem o preparo e um básico de força; a versão não diminui ao longo do dia; o superset fica
numa versão só.
"""

import copy
import json
from collections.abc import Callable
from typing import Any
from uuid import UUID

from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.rules import BalanceThresholds, PlanLimits
from coach.domain.violations import Violation
from coach.validation import balance

SESSION_MINUTES = 70

# A camada 3 não consulta o catálogo: o padrão vem do plano.
EXERCISE_ID = UUID("00000000-0000-4000-8000-000000000001")


def _data() -> dict[str, Any]:
    return copy.deepcopy(example_plan().model_dump(mode="json"))


def _plan(mutate: Callable[[dict[str, Any]], None] | None = None) -> MesocyclePlan:
    data = _data()
    if mutate is not None:
        mutate(data)
    return MesocyclePlan.model_validate(data)


def _check(
    plan: MesocyclePlan,
    *,
    limits: PlanLimits | None = None,
    session_minutes: int = SESSION_MINUTES,
) -> list[Violation]:
    return balance.check(plan, BalanceThresholds(), limits or PlanLimits(), session_minutes)


def _codes(violations: list[Violation]) -> set[str]:
    return {v.code for v in violations}


# --- duração de cada versão -----------------------------------------------------------------------


def test_example_passes_the_version_rules_with_the_default_ceilings() -> None:
    assert _check(example_plan()) == []


def test_example_passes_with_the_version_ceilings_from_plan_limits() -> None:
    limits = PlanLimits().overridden(
        {"short_version_minutes_max": 25, "medium_version_minutes_max": 40}
    )
    assert _check(example_plan(), limits=limits) == []


def test_short_version_above_its_ceiling_violates() -> None:
    # o supino (índice 3) entra na curta da Treino A: 22,0 + 11,2 = 33,2 min > 25
    plan = _plan(lambda d: d["days"][0]["exercises"][3].update(version="curta"))
    violations = _check(plan)
    assert _codes(violations) == {"regra.duracao_curta"}
    assert violations[0].path == "days[0]"


def test_medium_version_above_its_ceiling_violates() -> None:
    # terra unilateral, anti-rotação e prancha (índices 4–6) entram na média da Treino A:
    # 33,2 + 11,0 + 9,5 + 5,3 = 59,1 min, acima do teto de 40 e da folga de 5% (42)
    def mutate(d: dict[str, Any]) -> None:
        for index in (4, 5, 6):
            d["days"][0]["exercises"][index]["version"] = "media"

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.duracao_media"}
    assert violations[0].path == "days[0]"


def test_version_ceilings_come_from_plan_limits() -> None:
    # Treino A: curta 22,0 min e média 33,2 min; tetos 21 e 31 as reprovam. A curta do Treino
    # C (24,2) também passa do 21; a média do Treino B (31,0) só chega à folga de 5% de 31
    # (32,55): fica no aviso
    limits = PlanLimits().overridden(
        {"short_version_minutes_max": 21, "medium_version_minutes_max": 31}
    )
    violations = _check(example_plan(), limits=limits)
    assert {"regra.duracao_curta", "regra.duracao_media"} <= _codes(violations)
    assert "aviso.duracao_media" in _codes(violations)


def test_short_and_medium_versions_have_tolerance() -> None:
    # curta da Treino A: 22,0 min. Descanso do agachamento (índice 2) a 230 s → 26,0 min, dentro
    # da folga de 25 + 5% (26,25): aviso; a 245 s → 26,8 min: reprova. Média: 33,2 min com o
    # descanso do supino (índice 3) a 260 s → 40,2 min, na folga de 40 + 5% (42): aviso; a
    # 300 s → 42,2 min: reprova (teto da sessão sobe para 75 para a completa não entrar)
    def with_rest(index: int, rest: int) -> MesocyclePlan:
        return _plan(lambda d: d["days"][0]["exercises"][index].update(rest_seconds=rest))

    assert _codes(_check(with_rest(2, 230))) == {"aviso.duracao_curta"}
    assert _codes(_check(with_rest(2, 245))) == {"regra.duracao_curta"}
    assert _codes(_check(with_rest(3, 260), session_minutes=75)) == {"aviso.duracao_media"}
    assert _codes(_check(with_rest(3, 300), session_minutes=75)) == {"regra.duracao_media"}


def test_estimate_equal_to_tolerance_warns_and_does_not_block() -> None:
    # guarda: a curta da Treino C a 29,4 min exatos (preparo de 3 exercícios, 840 s, e
    # descanso do desenvolvimento a 100 s) contra o teto de 28 fica na própria folga de
    # 28 + 5% (29,4): aviso, sem reprovação; trocar `<=` por `<` na comparação com a folga
    # derruba o teste
    def borderline(d: dict[str, Any]) -> None:
        exercises = d["days"][2]["exercises"]
        third_prep = dict(exercises[1])
        third_prep["exercise_id"] = "99999999-9999-4999-8999-999999999999"
        exercises.insert(1, third_prep)  # 3 exercícios de preparo: 840 s
        exercises[4]["rest_seconds"] = 100  # desenvolvimento (agora índice 4)
        exercises[5]["version"] = "completa"  # afundo: a média não cresce

    limits = PlanLimits().overridden({"short_version_minutes_max": 28})
    plan = _plan(borderline)
    assert _codes(_check(plan, limits=limits)) == {"aviso.duracao_curta"}


def test_short_and_medium_version_messages_use_one_decimal() -> None:
    # curta a 26,0 min exatos contra a folga de 25 + 5% (26,25 sobe para 26,3 na mensagem) e
    # média a 42,0 exatos contra a folga de 42,0: estimativa e folga com uma casa decimal
    def borderline(d: dict[str, Any]) -> None:
        exercises = d["days"][2]["exercises"]
        third_prep = dict(exercises[1])
        third_prep["exercise_id"] = "99999999-9999-4999-8999-999999999998"
        exercises.insert(1, third_prep)  # 3 exercícios de preparo: 840 s
        exercises[4]["rest_seconds"] = 32  # desenvolvimento: curta a 26,0 min exatos
        exercises[5].update(rest_seconds=160, version="media")  # afundo: média a 42,0 exatos

    plan = _plan(borderline)
    curta = next(v.message for v in _check(plan) if v.code == "aviso.duracao_curta")
    assert "duração estimada de 26,0 min" in curta
    assert "(26,3 min)" in curta
    assert "duração estimada de 26 min" not in curta
    media = next(
        v.message for v in _check(plan, session_minutes=75) if v.code == "aviso.duracao_media"
    )
    assert "duração estimada de 42,0 min" in media
    assert "(42,0 min)" in media
    assert "duração estimada de 42 min" not in media


# --- a curta de todo dia tem o preparo e um básico ------------------------------------------------


def test_day_without_a_short_version_violates() -> None:
    def all_full(d: dict[str, Any]) -> None:
        for exercise in d["days"][0]["exercises"]:
            exercise["version"] = "completa"

    violations = _check(_plan(all_full))
    assert _codes(violations) == {"regra.versao_curta_vazia"}
    assert violations[0].path == "days[0]"


def test_short_version_without_a_strength_lift_violates() -> None:
    # o agachamento (índice 2) sai da curta: sobra só o preparo
    plan = _plan(lambda d: d["days"][0]["exercises"][2].update(version="media"))
    violations = _check(plan)
    assert _codes(violations) == {"regra.versao_curta_vazia"}
    assert "força" in violations[0].message


def test_short_version_without_prep_also_breaks_the_version_order() -> None:
    # o preparo todo vira «completa»: a curta fica sem preparo e a ordem das versões quebra,
    # porque a curta tem de ser um começo do dia (RF-17)
    def prep_goes_full(d: dict[str, Any]) -> None:
        for index in range(2):
            d["days"][0]["exercises"][index]["version"] = "completa"

    assert _codes(_check(_plan(prep_goes_full))) == {
        "regra.versao_curta_vazia",
        "regra.versao_fora_de_ordem",
    }


# --- a versão não diminui ao longo do dia ---------------------------------------------------------


def test_version_going_back_inside_the_day_violates() -> None:
    # a prancha (índice 6) volta a «media» depois de exercícios «completa»
    plan = _plan(lambda d: d["days"][0]["exercises"][6].update(version="media"))
    violations = _check(plan)
    assert _codes(violations) == {"regra.versao_fora_de_ordem"}
    assert violations[0].path == "days[0].exercises[6]"


# --- o superset fica numa versão só ---------------------------------------------------------------


def _exercise(**fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "exercise_id": str(EXERCISE_ID),
        "block": "preparo",
        "pattern": "mobilidade",
        "laterality": "unilateral",
        "starting_side": "esquerdo",
        "method": "por_amplitude",
        "unit": "repeticoes",
        "sets": 2,
        "range_min": 8,
        "range_max": 10,
        "target_rir": 4,
        "rest_seconds": 0,
        "superset_group": "",
        "notes": "",
        "version": "curta",
        "alternatives": [],
    }
    base.update(fields)
    return base


def _split_superset_day() -> dict[str, Any]:
    """Um dia que cumpre toda regra da spec, menos a do superset numa versão só.

    Curta: preparo (560 s = 9,3 min) + dois básicos de 3 a 5 repetições (780 s = 13,0 min) =
    22,3 min; média soma os unilaterais e a anti-rotação (39,3 min no total); completa soma
    o core do superset.
    """
    return {
        "position": 1,
        "exercises": [
            _exercise(),
            _exercise(
                pattern="equilibrio",
                unit="segundos",
                method="por_dificuldade",
                range_min=20,
                range_max=30,
                rest_seconds=15,
            ),
            _exercise(
                block="forca",
                pattern="dominante_de_joelho",
                laterality="bilateral",
                starting_side="ambos",
                method="carga_por_esforco",
                sets=3,
                range_min=3,
                range_max=5,
                target_rir=2,
                rest_seconds=30,
            ),
            _exercise(
                block="forca",
                pattern="dominante_de_quadril",
                laterality="bilateral",
                starting_side="ambos",
                method="carga_por_esforco",
                sets=3,
                range_min=3,
                range_max=5,
                target_rir=3,
                rest_seconds=30,
            ),
            _exercise(
                block="unilateral_estabilidade",
                pattern="dominante_de_joelho",
                method="dupla_progressao",
                sets=2,
                range_min=6,
                range_max=8,
                target_rir=2,
                rest_seconds=0,
                version="media",
            ),
            _exercise(
                block="unilateral_estabilidade",
                pattern="dominante_de_quadril",
                method="dupla_progressao",
                sets=2,
                range_min=6,
                range_max=8,
                target_rir=2,
                rest_seconds=0,
                version="media",
            ),
            _exercise(
                block="unilateral_estabilidade",
                pattern="anti_rotacao",
                method="dupla_progressao",
                sets=2,
                range_min=8,
                range_max=10,
                target_rir=2,
                rest_seconds=30,
                version="media",
                superset_group="A",
            ),
            _exercise(
                block="prevencao",
                pattern="core",
                laterality="bilateral",
                starting_side="ambos",
                method="por_tempo",
                unit="segundos",
                sets=2,
                range_min=30,
                range_max=40,
                target_rir=3,
                rest_seconds=30,
                version="completa",
                superset_group="A",
            ),
        ],
    }


def test_superset_with_two_versions_violates() -> None:
    # no superset «A», a anti-rotação é «media» e o core é «completa»
    day = _split_superset_day()
    assert json.dumps(day["exercises"][6]["superset_group"])  # o superset é o par final
    plan = MesocyclePlan.model_validate(
        {"progression_weeks": 5, "days": [day], "rationale": "Um dia para o superset partido."}
    )
    violations = _check(plan)
    assert _codes(violations) == {"regra.superset_partido"}
    assert violations[0].path == "days[0].exercises[7]"
