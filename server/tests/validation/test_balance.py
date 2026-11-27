"""Camada 3 do validador: regras de equilíbrio e estrutura do mesociclo (SPEC-002).

Um teste por regra: o exemplo do T-014 passa sem violação, e uma mutação mínima que fura só
aquela regra devolve só aquele código. Os códigos são literais de propósito: são contrato com o
planejador e com a avaliação.
"""

import copy
import re
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from coach.catalog.loader import load_catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.rules import BalanceThresholds, PlanLimits
from coach.domain.violations import Violation
from coach.domain.vocab import PULL_PATTERNS, PUSH_PATTERNS, Weekday
from coach.validation import balance

MON, TUE, WED, THU, FRI, SAT, SUN = list(Weekday)
EXAMPLE_DAYS = frozenset({MON, WED, FRI})
CATALOG_MINI = Path(__file__).resolve().parents[1] / "fixtures" / "catalog_mini.yaml"
SESSION_MINUTES = 70  # spec «Sessão-modelo de 50 a 70 minutos»; a completa do exemplo: 51 a 59

# Índices do exemplo (coach/domain/examples/valid_3x_full_body.json), com o preparo de 2
# exercícios da volta 2 do T-173:
# Treino A = days[0]: 0–1 preparo (equilíbrio e mobilidade), 2 força joelho, 3 força empurrar
#   horizontal, 4 quadril unilateral, 5 anti-rotação, 6 prancha (core).
# Treino B = days[1]: 0–1 preparo (equilíbrio e mobilidade), 2 força puxar vertical, 3 terra
#   romeno (quadril, bilateral, no unilateral e estabilidade), 4 anti-rotação, 5 glúteo médio (A),
#   6 tibial (A).
# Treino C = days[2]: 0–1 preparo (equilíbrio e mobilidade), 2 força puxar horizontal (A), 3
#   força empurrar vertical (A), 4 afundo (joelho unilateral), 5 anti-rotação, 6 manguito.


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
    thresholds: BalanceThresholds | None = None,
    limits: PlanLimits | None = None,
    session_minutes: int = SESSION_MINUTES,
    available: Collection[CatalogEntry] | None = None,
) -> list[Violation]:
    return balance.check(
        plan,
        thresholds or BalanceThresholds(),
        limits or PlanLimits(),
        session_minutes,
        available=available,
    )


def _codes(violations: list[Violation]) -> set[str]:
    return {v.code for v in violations}


def _full_duration(violations: list[Violation]) -> list[Violation]:
    """Só as violações de duração da versão **completa** (`regra.duracao`/`aviso.duracao`).

    Com as constantes medidas (T-173, 24/11/2026) o exemplo cabe nos tetos comuns: completa
    59,1 (Treino A), 53,5 (B) e 51,9 (C) contra 70; curta 20,5 a 24,2 contra 25; média 31,0 a
    35,2 contra 40. Os testes da versão completa olham só a dela.
    """
    return [v for v in violations if v.code in (balance.DURATION, balance.DURATION_WARNING)]


def _ex(data: dict[str, Any], day: int, index: int) -> dict[str, Any]:
    exercise: dict[str, Any] = data["days"][day]["exercises"][index]
    return exercise


def _make_bilateral(exercise: dict[str, Any]) -> None:
    exercise["laterality"] = "bilateral"
    exercise["starting_side"] = "ambos"


# --- o exemplo -----------------------------------------------------------------------------------


def test_example_plan_has_no_violation() -> None:
    assert _check(example_plan()) == []


def test_violations_are_violation_objects_with_rule_layer_codes() -> None:
    # a remada curvada vira empurrar vertical: puxar 3 × empurrar 9
    plan = _plan(lambda d: _ex(d, 2, 2).update(pattern="empurrar_vertical"))
    violations = _check(plan)
    assert violations
    assert all(isinstance(v, Violation) and v.code.startswith("regra.") for v in violations)


# --- regras de equilíbrio da semana --------------------------------------------------------------


def test_more_push_than_pull_violates_pull_push() -> None:
    # a remada curvada vira empurrar vertical: puxar 3 × empurrar 9
    plan = _plan(lambda d: _ex(d, 2, 2).update(pattern="empurrar_vertical"))
    violations = _check(plan)
    assert _codes(violations) == {"regra.puxar_empurrar"}
    assert violations[0].path == ""


def test_pull_equal_to_push_passes() -> None:
    def mutate(d: dict[str, Any]) -> None:
        _ex(d, 1, 2)["sets"] = 4  # puxar 7
        _ex(d, 0, 3)["sets"] = 4  # empurrar 7

    assert _check(_plan(mutate)) == []


def test_pull_push_ratio_comes_from_thresholds() -> None:
    # puxar 6 × empurrar 6: passa em 1,0 e fura em 1,5
    thresholds = BalanceThresholds().overridden({"min_pull_to_push_ratio": 1.5})
    assert _codes(_check(example_plan(), thresholds=thresholds)) == {"regra.puxar_empurrar"}


def test_knee_hip_imbalance_above_20_percent_violates() -> None:
    # afundo do Treino C vira quadril: joelho 3 × quadril 9
    plan = _plan(lambda d: _ex(d, 2, 4).update(pattern="dominante_de_quadril"))
    assert _codes(_check(plan)) == {"regra.joelho_quadril"}


def test_knee_hip_imbalance_of_exactly_20_percent_passes() -> None:
    # joelho 4 × quadril 5: (5 − 4) ÷ 5 = 0,20
    def mutate(d: dict[str, Any]) -> None:
        _ex(d, 2, 4)["sets"] = 1  # joelho 4 (agachamento 3 + afundo 1)
        _ex(d, 1, 3)["sets"] = 2  # quadril 5 (terra unilateral 3 + terra romeno 2)

    assert _check(_plan(mutate)) == []


# --- joelho × quadril com bloqueio em 28% e aviso na faixa da meta (T-084) -----------------------
#
# A regra mira a meta (20%, `max_knee_hip_imbalance`); entre a meta e o bloqueio
# (`block_knee_hip_imbalance`, 28%) vale o aviso `aviso.joelho_quadril`, que não reprova.
# No exemplo, joelho e quadril somam 6 séries cada; a mensagem lista as séries de cada dia
# e o número que fecha a conta NA META.


def test_knee_hip_between_target_and_block_warns() -> None:
    # terra unilateral do Treino A sobe para 4 séries e o terra romeno do Treino B para 4:
    # joelho 6 × quadril 8, diferença de 25% — aviso, sem reprovação
    def mutate(d: dict[str, Any]) -> None:
        _ex(d, 0, 4)["sets"] = 4
        _ex(d, 1, 3)["sets"] = 4

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"aviso.joelho_quadril"}


def test_knee_hip_above_block_blocks() -> None:
    # 9 × 6 (33%) e 6 × 11 (45%): as duas passam do bloqueio de 28% e reprovam
    def quadril_baixo(d: dict[str, Any]) -> None:
        _ex(d, 2, 4).update(sets=6, version="completa")  # afundo: joelho 9

    def joelho_baixo(d: dict[str, Any]) -> None:
        _ex(d, 0, 4)["sets"] = 5  # terra unilateral: quadril 8
        _ex(d, 1, 3).update(sets=6, version="completa")  # terra romeno: quadril 11

    assert _codes(_check(_plan(quadril_baixo))) == {"regra.joelho_quadril"}
    assert _codes(_check(_plan(joelho_baixo))) == {"regra.joelho_quadril"}


def test_knee_hip_message_lists_sets_per_day_and_fix() -> None:
    # joelho 9 (Treino A 3, Treino C 6) × quadril 6 (Treino A 3, Treino B 3):
    # para ficar nos 20% da meta, quadril precisa de ceil(9 × 0,8) = 8 séries ou joelho de
    # no máximo floor(6 ÷ 0,8) = 7
    def quadril_baixo(d: dict[str, Any]) -> None:
        _ex(d, 2, 4).update(sets=6, version="completa")

    violations = _check(_plan(quadril_baixo))
    message = violations[0].message
    assert "dominante de joelho 9 (Treino A 3, Treino C 6)" in message
    assert "dominante de quadril 6 (Treino A 3, Treino B 3)" in message
    assert "diferença de 33%, acima do bloqueio de 28%" in message
    assert "quadril precisa de pelo menos 8 séries ou joelho de no máximo 7" in message


def test_block_threshold_below_target_is_rejected() -> None:
    # o bloqueio não pode ficar abaixo da meta: a faixa de aviso seria negativa
    with pytest.raises(ValidationError, match="não pode ser menor"):
        BalanceThresholds(block_knee_hip_imbalance=0.1)
    with pytest.raises(ValidationError, match="não pode ser menor"):
        BalanceThresholds().overridden({"block_knee_hip_imbalance": 0.1})


def test_block_threshold_equal_to_target_blocks_like_before() -> None:
    # bloqueio igual à meta fecha a faixa de aviso: 33% volta a reprovar, como antes da folga
    thresholds = BalanceThresholds().overridden({"block_knee_hip_imbalance": 0.20})

    def quadril_baixo(d: dict[str, Any]) -> None:
        _ex(d, 2, 4).update(sets=6, version="completa")

    assert _codes(_check(_plan(quadril_baixo), thresholds=thresholds)) == {"regra.joelho_quadril"}


def test_knee_hip_at_target_is_clean() -> None:
    # guarda: 20% exato (joelho 4 contra quadril 5; o afundo cai para 1 série e o terra
    # romeno para 2) fecha na meta e não vira nem aviso nem violação; trocar `>` por `>=` na
    # meta ou no bloqueio derruba o teste
    def vinte_por_cento(d: dict[str, Any]) -> None:
        _ex(d, 2, 4)["sets"] = 1
        _ex(d, 1, 3)["sets"] = 2

    assert _check(_plan(vinte_por_cento)) == []


def test_knee_hip_at_block_threshold_warns_and_does_not_block() -> None:
    # guarda: 28% exato (25 de quadril contra 18 de joelho; os três unilaterais de pernas
    # sobem para 6 séries e o Treino B ganha prevenção de quadril com 6, 6 e 1 séries e de
    # joelho com 6 e 3) fica na faixa de aviso; trocar `>` por `>=` no bloqueio derruba o teste
    extra = {
        "exercise_id": "3f2a1c88-5b1e-4c6d-9a77-111111111111",
        "block": "prevencao",
        "pattern": "dominante_de_quadril",
        "laterality": "unilateral",
        "starting_side": "esquerdo",
        "method": "dupla_progressao",
        "unit": "repeticoes",
        "sets": 6,
        "range_min": 6,
        "range_max": 8,
        "target_rir": 2,
        "rest_seconds": 30,
        "superset_group": "",
        "notes": "",
        "version": "completa",
        "alternatives": [],
    }

    def vinte_e_oito_por_cento(d: dict[str, Any]) -> None:
        _ex(d, 0, 4)["sets"] = 6  # terra unilateral: quadril 6
        _ex(d, 1, 3).update(sets=6, version="completa")  # terra romeno: quadril 12
        _ex(d, 2, 4).update(sets=6, version="completa")  # afundo: joelho 9
        appended = []
        for number, (pattern, sets) in enumerate(
            (("dominante_de_quadril", 6), ("dominante_de_quadril", 6), ("dominante_de_quadril", 1),
             ("dominante_de_joelho", 6), ("dominante_de_joelho", 3))
        ):
            exercise = dict(extra)
            exercise["pattern"] = pattern
            exercise["sets"] = sets
            exercise["exercise_id"] = f"3f2a1c88-5b1e-4c6d-9a77-00000000000{number}"
            appended.append(exercise)
        d["days"][1]["exercises"] = list(d["days"][1]["exercises"]) + appended

    # teto da sessão sobe para 130: as sessões maiores passam de 70 sem relação com a R2
    violations = _check(_plan(vinte_e_oito_por_cento), session_minutes=130)
    assert _codes(violations) == {"aviso.joelho_quadril"}


def _prep_quad(d: dict[str, Any], day: int) -> None:
    """Um exercício de dominante de quadril com 6 séries entra no preparo do dia, na versão
    «curta»; o descanso do básico da curta cai para zero, para a versão caber com 3 exercícios
    de preparo (280 s cada, T-173)."""
    extra = {
        "exercise_id": "4f2a1c88-5b1e-4c6d-9a77-111111111111",
        "block": "preparo",
        "pattern": "dominante_de_quadril",
        "laterality": "bilateral",
        "starting_side": "ambos",
        "method": "dupla_progressao",
        "unit": "repeticoes",
        "sets": 6,
        "range_min": 8,
        "range_max": 10,
        "target_rir": 2,
        "rest_seconds": 30,
        "superset_group": "",
        "notes": "",
        "version": "curta",
        "alternatives": [],
    }
    exercises = d["days"][day]["exercises"]
    exercises.insert(2, extra)
    next(e for e in exercises if e["block"] == "forca" and e["version"] == "curta")[
        "rest_seconds"
    ] = 0


def test_prep_sets_do_not_count_in_weekly_volume() -> None:
    # 6 séries de quadril no preparo da Treino A: joelho × quadril continua 6 × 6
    plan = _plan(lambda d: _prep_quad(d, 0))
    assert _check(plan) == []


def test_unilateral_below_a_third_of_leg_sets_violates() -> None:
    # o terra unilateral e o afundo viram bilaterais: 0 de 12
    def mutate(d: dict[str, Any]) -> None:
        _make_bilateral(_ex(d, 0, 4))
        _make_bilateral(_ex(d, 2, 4))

    assert _codes(_check(_plan(mutate))) == {"regra.unilateral_pernas"}


def test_unilateral_of_exactly_a_third_of_leg_sets_passes() -> None:
    # 6 de 18: o terra unilateral vira bilateral com 6 séries e o afundo sobe para 6 na
    # versão completa
    def mutate(d: dict[str, Any]) -> None:
        bilateral = _ex(d, 0, 4)
        _make_bilateral(bilateral)
        bilateral["sets"] = 6
        _ex(d, 2, 4).update(sets=6, version="completa")

    assert _check(_plan(mutate)) == []


def test_calf_and_tibial_do_not_count_as_legs() -> None:
    # tibial bilateral com 6 séries não dilui a fração unilateral
    plan = _plan(lambda d: _ex(d, 1, 6).update(sets=6))
    assert _check(plan) == []


def test_unilateral_set_counts_once_for_both_sides() -> None:
    # contando 1 por série, o terra unilateral sozinho dá 3 de 12 e fura; contando os dois
    # lados, 6 de 15 passariam
    def mutate(d: dict[str, Any]) -> None:
        _make_bilateral(_ex(d, 2, 4))

    assert _codes(_check(_plan(mutate))) == {"regra.unilateral_pernas"}


# --- pernas em pelo menos 2 dias ------------------------------------------------------------------

# séries de trabalho de pernas por dia no exemplo: Treino A agachamento e terra unilateral,
# Treino B terra romeno, Treino C afundo
_LEG_SPOTS: tuple[tuple[int, int], ...] = ((0, 2), (0, 4), (1, 3), (2, 4))


def _core_legs(d: dict[str, Any], spots: tuple[tuple[int, int], ...]) -> None:
    # fora da força, vira core; na força, sai do treino, porque core no bloco de força fura
    # regra.forca_padrao desde o T-081 e, com três treinos todos seguidos, outro básico de
    # tronco repetiria o padrão de um vizinho (T-171) — o alvo aqui é tirar as pernas. O básico
    # que fica passa para a versão curta, que precisa de um básico (T-052)
    leaving: dict[int, set[int]] = {}
    for day, index in spots:
        exercise = _ex(d, day, index)
        if exercise["block"] == "forca":
            leaving.setdefault(day, set()).add(index)
        else:
            exercise["pattern"] = "core"
    for day, indexes in leaving.items():
        kept = [e for i, e in enumerate(d["days"][day]["exercises"]) if i not in indexes]
        next(e for e in kept if e["block"] == "forca")["version"] = "curta"
        d["days"][day]["exercises"] = kept


def test_plan_without_legs_violates_leg_days() -> None:
    # todas as séries de trabalho de pernas viram core: dia nenhum tem pernas
    plan = _plan(lambda d: _core_legs(d, _LEG_SPOTS))
    violations = _check(plan)
    assert _codes(violations) == {"regra.pernas_dias"}
    assert [v.path for v in violations] == [""]


def test_legs_in_1_of_3_days_violates_leg_days() -> None:
    # pernas só na Treino A (agachamento e terra unilateral): a mensagem diz quantos dias
    # têm pernas e quantos o perfil pede
    plan = _plan(lambda d: _core_legs(d, ((1, 3), (2, 4))))
    violations = _check(plan)
    assert _codes(violations) == {"regra.pernas_dias"}
    assert "1 de 3" in violations[0].message
    assert "pelo menos 2" in violations[0].message


def test_legs_in_2_of_3_days_passes() -> None:
    # pernas na Treino B (terra romeno) e na Treino C (afundo)
    plan = _plan(lambda d: _core_legs(d, ((0, 2), (0, 4))))
    assert _check(plan) == []


def test_one_day_plan_with_legs_passes() -> None:
    # com 1 dia de treino, a regra pede pernas nesse dia: o manguito da Treino C vira
    # dominante de quadril na prevenção, com 3 séries, para o dia ter joelho 3 × quadril 3
    def mutate(d: dict[str, Any]) -> None:
        _ex(d, 2, 6).update(pattern="dominante_de_quadril", sets=3)
        _in_order(d, 2)

    assert _check(_plan(mutate)) == []


def test_one_day_plan_without_legs_violates_leg_days() -> None:
    def mutate(d: dict[str, Any]) -> None:
        _core_legs(d, ((2, 4),))
        _in_order(d, 2)

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.pernas_dias"}
    assert "0 de 1" in violations[0].message
    assert "todos os dias" in violations[0].message


def test_leg_sets_only_in_prep_do_not_count() -> None:
    # 6 séries de quadril no preparo da Treino B não fazem o dia contar
    def mutate(d: dict[str, Any]) -> None:
        _core_legs(d, _LEG_SPOTS)
        _prep_quad(d, 1)

    assert _codes(_check(_plan(mutate))) == {"regra.pernas_dias"}


def test_leg_days_threshold_comes_from_thresholds() -> None:
    # pernas em 2 de 3 dias fura um perfil que pede 3
    def mutate(d: dict[str, Any]) -> None:
        _core_legs(d, ((0, 2), (0, 4)))

    thresholds = BalanceThresholds().overridden({"min_leg_days_per_week": 3})
    assert _codes(_check(_plan(mutate), thresholds=thresholds)) == {"regra.pernas_dias"}


# --- regras de toda sessão -----------------------------------------------------------------------


def test_session_without_carry_or_anti_rotation_violates() -> None:
    plan = _plan(lambda d: _ex(d, 1, 4).update(pattern="core"))
    violations = _check(plan)
    assert _codes(violations) == {"regra.carregar_ou_antirrotacao"}
    assert [v.path for v in violations] == ["days[1]"]


def test_a_carry_does_not_replace_the_anti_rotation() -> None:
    # o catálogo do planejador não tem carregar (spec, revisão 49): só a anti-rotação vale
    plan = _plan(lambda d: _ex(d, 0, 5).update(pattern="carregar"))
    violations = _check(plan)
    assert _codes(violations) == {"regra.carregar_ou_antirrotacao"}
    assert [v.path for v in violations] == ["days[0]"]
    assert "anti-rotação" in violations[0].message
    assert "carregamento" not in violations[0].message


def test_carry_rule_can_be_turned_off_by_the_profile() -> None:
    plan = _plan(lambda d: _ex(d, 1, 4).update(pattern="core"))
    thresholds = BalanceThresholds().overridden({"carry_or_anti_rotation_every_session": False})
    assert _check(plan, thresholds=thresholds) == []


def test_prep_without_balance_violates() -> None:
    plan = _plan(lambda d: _ex(d, 0, 0).update(pattern="mobilidade"))
    violations = _check(plan)
    assert _codes(violations) == {"regra.preparo_equilibrio_mobilidade"}
    assert [v.path for v in violations] == ["days[0]"]


def test_prep_without_mobility_violates() -> None:
    plan = _plan(lambda d: _ex(d, 2, 1).update(pattern="equilibrio"))
    violations = _check(plan)
    assert _codes(violations) == {"regra.preparo_equilibrio_mobilidade"}
    assert [v.path for v in violations] == ["days[2]"]


def test_balance_outside_the_prep_block_does_not_count() -> None:
    # o equilíbrio da Treino A sai do preparo e vira o fim da prevenção; a versão dele sobe para
    # «completa», senão a ordem das versões quebra (T-052)
    def mutate(d: dict[str, Any]) -> None:
        exercises = d["days"][0]["exercises"]
        balance_drill = exercises.pop(0)
        balance_drill["block"] = "prevencao"
        balance_drill["version"] = "completa"
        exercises.append(balance_drill)

    assert _codes(_check(_plan(mutate))) == {"regra.preparo_equilibrio_mobilidade"}


def test_prep_rule_can_be_turned_off_by_the_profile() -> None:
    plan = _plan(lambda d: _ex(d, 0, 0).update(pattern="mobilidade"))
    thresholds = BalanceThresholds().overridden({"balance_and_mobility_in_prep": False})
    assert _check(plan, thresholds=thresholds) == []


# --- mesmo padrão pesado em treinos seguidos (T-171: sequência, com o último e o primeiro) -------
#
# No exemplo, o bloco de força do Treino A tem joelho e empurrar horizontal; o do B, só puxar
# vertical; o do C, puxar horizontal e empurrar vertical (o par de antagonistas em superset).
# Com três treinos, todos são seguidos: A–B, B–C e C–A (depois do último vem o primeiro,
# numa volta nova).


def _in_order(d: dict[str, Any], *indexes: int) -> None:
    """Os treinos do exemplo nesta ordem (um índice pode repetir), renumerados de 1 em diante."""
    days = [copy.deepcopy(d["days"][index]) for index in indexes]
    for position, day in enumerate(days, 1):
        day["position"] = position
    d["days"] = days


def _b_pulls_horizontal(d: dict[str, Any]) -> None:
    # o Treino B passa a ter puxar horizontal na força, como o C (puxar 6 = empurrar 6 mantido)
    _ex(d, 1, 2)["pattern"] = "puxar_horizontal"


def test_same_strength_pattern_on_non_consecutive_workouts_passes() -> None:
    # quatro treinos, A, B, C e de novo o B: os dois B têm puxar vertical, mas não são
    # seguidos. O afundo sobe para 5 séries na completa, porque o B duplicado soma só
    # quadril: joelho 8 × quadril 9
    def mutate(d: dict[str, Any]) -> None:
        _ex(d, 2, 4).update(sets=5, version="completa")
        _in_order(d, 0, 1, 2, 1)

    assert _check(_plan(mutate)) == []


def test_same_strength_pattern_on_consecutive_workouts_violates() -> None:
    violations = _check(_plan(_b_pulls_horizontal))
    assert _codes(violations) == {"regra.forca_dias_seguidos"}
    assert [v.path for v in violations] == ["days[2]"]
    assert violations[0].message == (
        "puxar_horizontal no bloco de força em Treino B e Treino C, treinos seguidos"
    )


def test_the_last_and_the_first_workouts_are_consecutive() -> None:
    # o desenvolvimento do C vira dominante de quadril na força, como o joelho do A: depois do
    # último vem o primeiro, numa volta nova; o afundo sobe para 5 séries na completa para
    # joelho 8 × quadril 9
    def mutate(d: dict[str, Any]) -> None:
        _ex(d, 2, 3)["pattern"] = "dominante_de_quadril"
        _ex(d, 2, 4).update(sets=5, version="completa")

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.forca_dias_seguidos"}
    assert [v.path for v in violations] == ["days[0]"]
    assert violations[0].message == HEAVY_LEGS_MESSAGE.format(first="Treino C", second="Treino A")


def test_a_single_workout_has_no_consecutive_workout() -> None:
    # um treino só (a Treino A com o supino virado puxar horizontal, para puxar 0 = empurrar
    # 0): ele não é seguido dele mesmo, mesmo repetido volta após volta
    def mutate(d: dict[str, Any]) -> None:
        _ex(d, 0, 3)["pattern"] = "puxar_horizontal"
        _in_order(d, 0)

    assert _check(_plan(mutate)) == []


def test_strength_pattern_also_in_another_block_of_the_next_workout_passes() -> None:
    # joelho na força do A e no unilateral do C (afundo), treinos vizinhos na volta (C–A):
    # não é «pesado» nos dois
    plan = example_plan()
    assert plan.days[0].exercises[2].pattern == "dominante_de_joelho"
    assert plan.days[2].exercises[4].pattern == "dominante_de_joelho"
    assert _check(plan) == []


def test_consecutive_workouts_rule_can_be_turned_off_by_the_profile() -> None:
    thresholds = BalanceThresholds().overridden(
        {"forbid_same_strength_pattern_on_consecutive_days": False}
    )
    assert _check(_plan(_b_pulls_horizontal), thresholds=thresholds) == []


# --- perna pesada (joelho e quadril) em treinos seguidos (T-075) --------------------------------

HEAVY_LEGS_MESSAGE = (
    "perna pesada (dominante de joelho ou de quadril) no bloco de força em {first} e {second}, "
    "treinos seguidos"
)
LEGS_AS_TWO_PATTERNS = {"legs_count_as_one_strength_pattern": False}


def _hip_in_b_strength(d: dict[str, Any]) -> None:
    """O terra romeno do Treino B volta ao bloco de força: quadril pesado logo depois do joelho
    pesado do A (o exemplo como era antes da sequência, em segunda e quarta)."""
    _ex(d, 1, 3).update(block="forca", range_min=4, range_max=6, rest_seconds=150)


def _upper_strength_missing() -> list[CatalogEntry]:
    """O catálogo mini sem nenhum empurrar nem puxar: só sobra o que não é força de tronco."""
    mini = load_catalog(CATALOG_MINI)
    return [entry for entry in mini if entry.pattern not in {*PUSH_PATTERNS, *PULL_PATTERNS}]


def _b_squats_like_a(d: dict[str, Any]) -> None:
    """O Treino B agacha na força, como o A (joelho nos dois)."""
    _hip_in_b_strength(d)
    _ex(d, 1, 3)["pattern"] = "dominante_de_joelho"
    _ex(d, 2, 4)["pattern"] = "dominante_de_quadril"  # troca o unilateral para manter o equilíbrio


def test_knee_then_hip_in_consecutive_workouts_violates() -> None:
    violations = _check(_plan(_hip_in_b_strength))
    assert _codes(violations) == {"regra.forca_dias_seguidos"}
    assert [v.path for v in violations] == ["days[1]"]
    assert violations[0].message == HEAVY_LEGS_MESSAGE.format(first="Treino A", second="Treino B")


def test_hip_in_the_last_and_knee_in_the_first_violates() -> None:
    # o treino de quadril pesado vai para o fim da sequência: o último e o primeiro são seguidos
    def mutate(d: dict[str, Any]) -> None:
        _hip_in_b_strength(d)
        _in_order(d, 0, 2, 1)

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.forca_dias_seguidos"}
    assert [v.path for v in violations] == ["days[0]"]
    assert violations[0].message == HEAVY_LEGS_MESSAGE.format(first="Treino C", second="Treino A")


def test_the_same_leg_pattern_in_consecutive_workouts_also_reports_heavy_legs() -> None:
    violations = _check(_plan(_b_squats_like_a))
    assert _codes(violations) == {"regra.forca_dias_seguidos"}
    assert violations[0].message == HEAVY_LEGS_MESSAGE.format(first="Treino A", second="Treino B")


def test_heavy_legs_and_repeated_upper_pattern_join_in_one_violation() -> None:
    # perna pesada (joelho no A, quadril no B) e o mesmo puxar_vertical na força dos dois
    # treinos saem numa violação só, com as duas razões separadas por «; » (SPEC-002, R6)
    def mutate(d: dict[str, Any]) -> None:
        _hip_in_b_strength(d)
        _ex(d, 0, 3)["pattern"] = "puxar_vertical"  # o A ganha o puxar_vertical do B

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.forca_dias_seguidos"}
    assert [v.path for v in violations] == ["days[1]"]
    assert violations[0].message == (
        HEAVY_LEGS_MESSAGE.format(first="Treino A", second="Treino B")
        + "; puxar_vertical no bloco de força em Treino A e Treino B, treinos seguidos"
    )


def test_legs_two_workouts_apart_pass() -> None:
    # quatro treinos: perna pesada no A (joelho) e no C (quadril), tronco no B e no D. O
    # terra unilateral sobe para 5 séries na completa, porque o C duplicado soma só joelho
    def mutate(d: dict[str, Any]) -> None:
        _hip_in_b_strength(d)
        _ex(d, 0, 4)["sets"] = 5
        _in_order(d, 0, 2, 1, 2)

    assert _check(_plan(mutate)) == []


def test_legs_as_one_pattern_can_be_turned_off() -> None:
    thresholds = BalanceThresholds().overridden(LEGS_AS_TWO_PATTERNS)
    assert _check(_plan(_hip_in_b_strength), thresholds=thresholds) == []


def test_turning_legs_as_one_off_keeps_the_per_pattern_rule() -> None:
    thresholds = BalanceThresholds().overridden(LEGS_AS_TWO_PATTERNS)
    violations = _check(_plan(_b_pulls_horizontal), thresholds=thresholds)
    assert _codes(violations) == {"regra.forca_dias_seguidos"}


def test_legs_as_one_pattern_does_nothing_when_the_consecutive_rule_is_off() -> None:
    thresholds = BalanceThresholds().overridden(
        {"forbid_same_strength_pattern_on_consecutive_days": False}
    )
    violations = _check(
        _plan(_hip_in_b_strength), thresholds=thresholds, available=_upper_strength_missing()
    )
    assert violations == []


def test_catalog_with_upper_strength_keeps_the_heavy_legs_rule() -> None:
    violations = _check(_plan(_hip_in_b_strength), available=list(load_catalog(CATALOG_MINI)))
    assert _codes(violations) == {"regra.forca_dias_seguidos"}


def test_without_upper_strength_in_catalog_only_warns() -> None:
    violations = _check(_plan(_hip_in_b_strength), available=_upper_strength_missing())
    assert _codes(violations) == {"aviso.padrao_indisponivel"}
    assert violations[0].path == ""
    assert "perna pesada" in violations[0].message
    assert "treinos seguidos" in violations[0].message


def test_without_upper_strength_in_catalog_the_per_pattern_rule_still_holds() -> None:
    violations = _check(_plan(_b_squats_like_a), available=_upper_strength_missing())
    assert _codes(violations) == {"regra.forca_dias_seguidos", "aviso.padrao_indisponivel"}


# --- estrutura da sessão --------------------------------------------------------------------------


def test_blocks_out_of_order_violate() -> None:
    # a prancha da Treino A (prevenção) vem antes da anti-rotação (unilateral e
    # estabilidade): a prevenção adianta quebra a ordem
    def mutate(d: dict[str, Any]) -> None:
        exercises = d["days"][0]["exercises"]
        exercises[4], exercises[6] = exercises[6], exercises[4]

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.ordem_dos_blocos"}
    assert [v.path for v in violations] == ["days[0].exercises[5]"]


def test_session_without_a_block_violates() -> None:
    # Treino B sem prevenção
    def mutate(d: dict[str, Any]) -> None:
        del d["days"][1]["exercises"][5:]

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.bloco_ausente"}
    assert [v.path for v in violations] == ["days[1]"]


def test_three_main_lifts_violate() -> None:
    # dois exercícios de puxar vertical entram na força da Treino B ao lado da barra fixa:
    # 3 básicos. Versão «completa» (e o terra romeno sobe para «completa» junto, senão a
    # ordem das versões quebra), para a média do dia não crescer; padrão de tronco, que
    # não repete na força dos vizinhos A e C e não mexe no equilíbrio da volta
    def mutate(d: dict[str, Any]) -> None:
        _ex(d, 1, 3)["version"] = "completa"
        for number in (0, 1):
            extra = copy.deepcopy(_ex(d, 1, 2))
            extra.update(
                sets=3,
                range_min=3,
                range_max=3,
                rest_seconds=0,
                version="completa",
                exercise_id=f"5f2a1c88-5b1e-4c6d-9a77-00000000000{number}",
            )
            d["days"][1]["exercises"].insert(3 + number, extra)

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.forca_basicos"}
    assert [v.path for v in violations] == ["days[1]"]


def test_one_main_lift_passes() -> None:
    # o desenvolvimento sai e a remada perde o superset (um exercício só no grupo é recusado
    # pelo schema): sobra um básico na força da Treino C
    def mutate(d: dict[str, Any]) -> None:
        d["days"][2]["exercises"].pop(3)
        d["days"][2]["exercises"][2]["superset_group"] = ""

    plan = _plan(mutate)
    assert _check(plan) == []


@pytest.mark.parametrize("sets", [2, 6])
def test_strength_sets_outside_3_to_5_violate(sets: int) -> None:
    # o supino e a barra fixa mudam juntos, para puxar e empurrar seguirem iguais (6 = 6 nos
    # dois casos); o descanso cai para zero para a curta da Treino B e a média da Treino A
    # continuarem cabendo: a mutação é do número de séries
    def mutate(d: dict[str, Any]) -> None:
        _ex(d, 0, 3).update(sets=sets, rest_seconds=0)
        _ex(d, 1, 2).update(sets=sets, rest_seconds=0)

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.forca_series"}
    assert [v.path for v in violations] == [
        "days[0].exercises[3].sets",
        "days[1].exercises[2].sets",
    ]


@pytest.mark.parametrize(
    ("range_min", "range_max", "field"),
    [(2, 6, "range_min"), (4, 8, "range_max")],
)
def test_strength_reps_outside_3_to_6_violate(range_min: int, range_max: int, field: str) -> None:
    plan = _plan(lambda d: _ex(d, 0, 3).update(range_min=range_min, range_max=range_max))
    violations = _check(plan)
    assert _codes(violations) == {"regra.forca_repeticoes"}
    assert [v.path for v in violations] == [f"days[0].exercises[3].{field}"]


def test_strength_exercise_in_seconds_violates_strength_reps() -> None:
    plan = _plan(lambda d: _ex(d, 0, 3).update(unit="segundos"))
    assert _codes(_check(plan)) == {"regra.forca_repeticoes"}


@pytest.mark.parametrize("rir", [1, 4])
def test_strength_rir_outside_2_to_3_violates(rir: int) -> None:
    plan = _plan(lambda d: _ex(d, 0, 3).update(target_rir=rir))
    violations = _check(plan)
    assert _codes(violations) == {"regra.forca_rir"}
    assert [v.path for v in violations] == ["days[0].exercises[3].target_rir"]


# --- padrão dos básicos do bloco de força (T-081) -------------------------------------------------


def test_calf_in_strength_block_violates() -> None:
    # o manguito da prevenção troca de padrão com o empurrar vertical da força do Treino C: as
    # contagens semanais de empurrar ficam as mesmas e só o bloco muda
    def mutate(d: dict[str, Any]) -> None:
        strength, prevention = _ex(d, 2, 3), _ex(d, 2, 6)
        strength["pattern"], prevention["pattern"] = prevention["pattern"], strength["pattern"]

    violations = _check(_plan(mutate))
    assert _codes(violations) == {"regra.forca_padrao"}
    assert [v.path for v in violations] == ["days[2].exercises[3].pattern"]


def test_core_in_strength_block_violates() -> None:
    plan = _plan(lambda d: _ex(d, 0, 3).update(pattern="core"))
    violations = _check(plan)
    assert _codes(violations) == {"regra.forca_padrao"}
    assert [v.path for v in violations] == ["days[0].exercises[3].pattern"]


@pytest.mark.parametrize(
    "pattern",
    [
        "dominante_de_joelho",
        "dominante_de_quadril",
        "empurrar_horizontal",
        "empurrar_vertical",
        "puxar_horizontal",
        "puxar_vertical",
    ],
)
def test_main_lifts_in_strength_block_pass(pattern: str) -> None:
    # cada um dos seis padrões de básico segue liberado no bloco de força
    plan = _plan(lambda d: _ex(d, 0, 3).update(pattern=pattern))
    assert "regra.forca_padrao" not in _codes(_check(plan))


def test_calf_in_prevention_block_passes() -> None:
    # o manguito e o glúteo médio seguem na prevenção, onde a sessão-modelo manda
    assert "regra.forca_padrao" not in _codes(_check(example_plan()))


@pytest.mark.parametrize(
    ("range_min", "range_max", "field"),
    [(5, 10, "range_min"), (8, 15, "range_max")],
)
def test_unilateral_block_reps_outside_6_to_12_violate(
    range_min: int, range_max: int, field: str
) -> None:
    plan = _plan(lambda d: _ex(d, 0, 4).update(range_min=range_min, range_max=range_max))
    violations = _check(plan)
    assert _codes(violations) == {"regra.unilateral_repeticoes"}
    assert [v.path for v in violations] == [f"days[0].exercises[4].{field}"]


def test_unilateral_block_in_seconds_has_no_rep_range() -> None:
    # anti-rotação de 45–60 s (prancha) no bloco unilateral: «ou tempo»
    plan = _plan(lambda d: _ex(d, 1, 4).update(unit="segundos", range_min=45, range_max=60))
    assert _check(plan) == []


def test_structure_limits_come_from_plan_limits() -> None:
    # força em 4–6 repetições fura um perfil que limita a 5
    limits = PlanLimits().overridden({"strength_reps_max": 5})
    assert _codes(_check(example_plan(), limits=limits)) == {"regra.forca_repeticoes"}


# --- mesociclo e perfil ---------------------------------------------------------------------------


def test_mesocycle_weeks_outside_profile_limits_violate() -> None:
    plan = _plan(lambda d: d.update(progression_weeks=6))
    limits = PlanLimits().overridden({"progression_weeks_max": 5})
    violations = _check(plan, limits=limits)
    assert _codes(violations) == {"regra.semanas_do_mesociclo"}
    assert [v.path for v in violations] == ["progression_weeks"]


@pytest.mark.parametrize(
    ("order", "compensate"),
    [((2,), "quadril"), ((0, 1, 2), None), ((0, 1, 2, 1), "afundo")],
    ids=["1", "3", "4"],
)
def test_any_number_of_workouts_in_the_sequence_passes(
    order: tuple[int, ...], compensate: str | None
) -> None:
    # T-171: o plano não tem dia da semana; os treinos por semana do perfil só estimam o
    # calendário e não limitam quantos treinos a sequência tem. Com um dia só ou com um
    # dia repetido, o equilíbrio joelho × quadril pede uma compensação: o manguito vira
    # quadril com 3 séries num dia só; o afundo sobe para 5 na completa com o C repetido
    def mutate(d: dict[str, Any]) -> None:
        if compensate == "quadril":
            _ex(d, 2, 6).update(pattern="dominante_de_quadril", sets=3)
        elif compensate == "afundo":
            _ex(d, 2, 4).update(sets=5, version="completa")
        _in_order(d, *order)

    assert _check(_plan(mutate)) == []


# --- duração estimada -----------------------------------------------------------------------------
#
# Estimativas do exemplo com as constantes medidas (T-173, 24/11/2026): 280 s por exercício
# de preparo e 60 s por série fora do preparo — Treino A 59,1 min, Treino B 53,5 e Treino C
# 51,9 (curta 20,5 a 24,2; média 31,0 a 35,2). Os tetos abaixo são calibrados a esses números.


def test_session_longer_than_profile_minutes_violates() -> None:
    # Treino A ≈ 59,1 min, Treino B ≈ 53,5, Treino C ≈ 51,9; teto de 48 reprova os três até na
    # folga de 5% (50,4)
    violations = _full_duration(_check(example_plan(), session_minutes=48))
    assert _codes(violations) == {"regra.duracao"}
    assert [v.path for v in violations] == ["days[0]", "days[1]", "days[2]"]


def test_session_duration_uses_plan_limits() -> None:
    # a Treino A tem 156 repetições-lado fora do preparo: com 6 s cada, a completa vai a
    # 64,3 min e passa do teto de 60 até na folga (63)
    limits = PlanLimits().overridden({"seconds_per_rep": 6})
    assert "regra.duracao" in _codes(_check(example_plan(), limits=limits, session_minutes=60))


# --- duração estimada com folga de 5% (T-084) ---------------------------------------------------
#
# A duração é estimativa, não medida: passar do teto por até `duration_tolerance` (5%) do teto
# vira aviso `aviso.duracao*`, que não reprova. O corte indicado na mensagem mira o teto, não a
# folga.


def test_session_within_tolerance_warns_and_does_not_block() -> None:
    # Treino A (59,1) passa do teto de 58 e fica dentro da folga de 5% (60,9); Treino B (53,5)
    # e Treino C (51,9) nem passam
    violations = _full_duration(_check(example_plan(), session_minutes=58))
    assert _codes(violations) == {"aviso.duracao"}
    assert [v.path for v in violations] == ["days[0]"]


def test_session_above_tolerance_blocks() -> None:
    # teto de 55, folga até 57,75: Treino A (59,1) passa da folga; Treino B (53,5) e Treino C
    # (51,9) ficam abaixo do teto
    violations = _full_duration(_check(example_plan(), session_minutes=55))
    assert _codes(violations) == {"regra.duracao"}
    assert [v.path for v in violations] == ["days[0]"]


def test_session_just_above_tolerance_blocks() -> None:
    # Treino A a 60,93 min contra a folga de 58 + 5% = 60,90 (rest da prancha a 86 s: 112 s a
    # mais nas 2 séries): 2 s acima já reprova
    def dois_segundos_acima(d: dict[str, Any]) -> None:
        _ex(d, 0, 6)["rest_seconds"] = 86

    violations = _check(_plan(dois_segundos_acima), session_minutes=58)
    assert "days[0]" in [v.path for v in violations if v.code == "regra.duracao"]


def test_zero_tolerance_blocks_like_before() -> None:
    # sem folga, 59,1 de 58 reprova como antes da tolerância existir
    limits = PlanLimits().overridden({"duration_tolerance": 0})
    violations = _full_duration(_check(example_plan(), limits=limits, session_minutes=58))
    assert _codes(violations) == {"regra.duracao"}
    assert [v.path for v in violations] == ["days[0]"]


def test_duration_message_lists_minutes_per_block_and_cut() -> None:
    # Treino A com teto de 55: preparo 560 s, força 1434 s, unilateral e estabilidade 1230 s,
    # prevenção 320 s = 59,07 min; voltar ao teto pede cortar 4,1 min
    violations = _full_duration(_check(example_plan(), session_minutes=55))
    message = violations[0].message
    assert "duração estimada de 59,1 min, acima do limite de 55 min" in message
    assert "preparo 9,3, força 23,9, unilateral e estabilidade 20,5, prevenção 5,3" in message
    assert "tire pelo menos 4,1 min da versão completa" in message


#: O plano de teste do T-173, escrito à mão: um treino com preparo, força, unilateral e
#: prevenção generosos (descanso de 300 s fora do preparo) para passar dos 60 min do Lucas
#: com folga nenhuma.
_CUT_PLAN: dict[str, Any] = {
    "progression_weeks": 5,
    "days": [
        {
            "position": 1,
            "exercises": [
                {
                    "exercise_id": "44444444-4444-4444-8444-444444444444",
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
                },
                {
                    "exercise_id": "55555555-5555-4555-8555-555555555555",
                    "block": "preparo",
                    "pattern": "equilibrio",
                    "laterality": "unilateral",
                    "starting_side": "esquerdo",
                    "method": "por_dificuldade",
                    "unit": "segundos",
                    "sets": 2,
                    "range_min": 20,
                    "range_max": 30,
                    "target_rir": 4,
                    "rest_seconds": 15,
                    "superset_group": "",
                    "notes": "",
                },
                {
                    "exercise_id": "11111111-1111-4111-8111-111111111111",
                    "block": "forca",
                    "pattern": "dominante_de_joelho",
                    "laterality": "bilateral",
                    "starting_side": "ambos",
                    "method": "carga_por_esforco",
                    "unit": "repeticoes",
                    "sets": 4,
                    "range_min": 4,
                    "range_max": 6,
                    "target_rir": 2,
                    "rest_seconds": 300,
                    "superset_group": "",
                    "notes": "",
                },
                {
                    "exercise_id": "22222222-2222-4222-8222-222222222222",
                    "block": "unilateral_estabilidade",
                    "pattern": "dominante_de_quadril",
                    "laterality": "unilateral",
                    "starting_side": "esquerdo",
                    "method": "dupla_progressao",
                    "unit": "repeticoes",
                    "sets": 3,
                    "range_min": 8,
                    "range_max": 10,
                    "target_rir": 2,
                    "rest_seconds": 300,
                    "superset_group": "",
                    "notes": "",
                },
                {
                    "exercise_id": "33333333-3333-4333-8333-333333333333",
                    "block": "prevencao",
                    "pattern": "core",
                    "laterality": "bilateral",
                    "starting_side": "ambos",
                    "method": "por_tempo",
                    "unit": "segundos",
                    "sets": 2,
                    "range_min": 30,
                    "range_max": 40,
                    "target_rir": 2,
                    "rest_seconds": 300,
                    "superset_group": "",
                    "notes": "",
                },
            ],
        }
    ],
    "rationale": "plano de teste do T-173",
}


def test_a_plan_over_sixty_minutes_is_told_how_much_to_cut() -> None:
    # preparo de 2 exercícios (560 s); força 4 × (24 + 300 + 60) + 60 = 1596 s; unilateral
    # 3 × (80 + 300 + 60) + 60 = 1380 s; prancha 2 × (40 + 300 + 60) + 60 = 860 s: 73,3 min.
    # Contra o teto de 60 do perfil, a mensagem diz, em minutos, quanto tirar — é ela que
    # volta ao LLM
    violations = _check(MesocyclePlan.model_validate(_CUT_PLAN), session_minutes=60)
    message = next(v.message for v in violations if v.code == "regra.duracao")
    assert "duração estimada de 73,3 min, acima do limite de 60 min" in message
    assert "preparo 9,3, força 26,6, unilateral e estabilidade 23,0, prevenção 14,3" in message
    assert "tire pelo menos 13,3 min da versão completa" in message


def test_duration_message_never_repeats_the_ceiling() -> None:
    # Treino A a 59,07 min com teto de 59: a estimativa aparece arredondada para cima na
    # primeira casa (59,1), nunca como 59 — o «50 min acima de 50 min» de antes da folga
    violations = _full_duration(_check(example_plan(), session_minutes=59))
    assert _codes(violations) == {"aviso.duracao"}
    message = next(v.message for v in violations if v.path == "days[0]")
    assert "duração estimada de 59,1 min" in message
    assert "duração estimada de 59 min" not in message


# --- o texto da mensagem com uma casa decimal e as fronteiras da folga (T-089) --------------------
#
# A conta da mensagem precisa fechar (ela volta ao LLM na nova tentativa e aparece ao dono):
# estimativa, blocos, folga e corte saem com uma casa decimal e vírgula; a estimativa e o
# corte sobem para a primeira casa (uma estimativa acima do teto nunca aparece igual ao teto
# e uma dentro da folga nunca aparece acima dela) e os blocos vão para a casa mais próxima.
# As fronteiras usam números exatos: Treino A a 59,0 min (rest da prancha a 28 s, 4 s a menos)
# e Treino A a 60,93 min (rest da prancha a 86 s, 112 s a mais).


def test_duration_message_uses_one_decimal() -> None:
    # Treino A a 59,07 min: no teto de 58 sai aviso e no de 55 sai reprovação; nos dois, a
    # estimativa, cada bloco, a folga e o corte mostram uma casa decimal com vírgula
    aviso = _full_duration(_check(example_plan(), session_minutes=58))[0].message
    assert "duração estimada de 59,1 min, acima do limite de 58 min" in aviso
    assert "dentro da folga de 5% (60,9 min)" in aviso
    assert "preparo 9,3, força 23,9, unilateral e estabilidade 20,5, prevenção 5,3" in aviso
    assert "tire pelo menos 1,1 min da versão completa" in aviso
    reprovacao = _full_duration(_check(example_plan(), session_minutes=55))[0].message
    assert "duração estimada de 59,1 min, acima do limite de 55 min" in reprovacao
    assert "da folga de 5% (57,8 min)" in reprovacao
    assert "tire pelo menos 4,1 min da versão completa" in reprovacao


def test_duration_blocks_sum_to_the_total_shown() -> None:
    # a soma dos blocos exibidos difere do total exibido em no máximo 0,1 min por bloco; no
    # Treino A com teto de 54 e no Treino B com teto de 52, o texto mostra o aviso contra blocos
    # 9,3 + 23,9 + 20,5 + 5,3 (A) e 9,3 + 11,2 + 20,0 + 13,0 (B)
    for session, day in ((54, 0), (52, 1)):
        violations = _full_duration(_check(example_plan(), session_minutes=session))
        message = next(v.message for v in violations if v.path == f"days[{day}]")
        total = float(re.search(r"estimada de ([\d,]+) min", message).group(1).replace(",", "."))
        blocks = [
            float(value.replace(",", "."))
            for value in re.findall(
                r"(?:preparo|força|unilateral e estabilidade|prevenção) ([\d,]+\d)", message
            )
        ]
        assert len(blocks) == 4
        assert abs(sum(blocks) - total) <= 0.1 * len(blocks) + 1e-9


def test_estimate_within_tolerance_never_shows_above_tolerance() -> None:
    # Treino A a 53,57 min (descansos do agachamento a 120 s, do supino a 60 s e da prancha a
    # 0: 5,5 min a menos) contra a folga de 52 + 5% (54,6): a estimativa sai 53,6, dentro da
    # folga — o texto antigo dizia «54 min, dentro da folga de 54,6 min», que parece
    # contradição
    def dentro_da_folga(d: dict[str, Any]) -> None:
        _ex(d, 0, 2)["rest_seconds"] = 120
        _ex(d, 0, 3)["rest_seconds"] = 60
        _ex(d, 0, 6)["rest_seconds"] = 0

    violations = _full_duration(_check(_plan(dentro_da_folga), session_minutes=52))
    assert _codes(violations) == {"aviso.duracao"}
    message = next(v.message for v in violations if v.code == "aviso.duracao")
    assert "duração estimada de 53,6 min" in message
    assert "duração estimada de 54 min" not in message
    assert "(54,6 min)" in message


def test_estimate_equal_to_ceiling_is_clean() -> None:
    # guarda: Treino A a 59,0 min exatos (rest da prancha a 28 s: 4 s a menos nas 2 séries)
    # contra o teto de 59 — nem aviso nem violação da versão completa; trocar `<=` por `<` na
    # comparação com o teto derruba o teste. (As versões curta e média do exemplo seguem nos
    # tetos delas.)
    def no_teto(d: dict[str, Any]) -> None:
        _ex(d, 0, 6)["rest_seconds"] = 28

    assert _full_duration(_check(_plan(no_teto), session_minutes=59)) == []
