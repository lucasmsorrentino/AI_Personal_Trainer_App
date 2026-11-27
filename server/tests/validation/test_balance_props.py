"""Propriedades da camada 3 do validador (SPEC-002; spec § Testes › Validador de plano).

1. A partir do exemplo válido, toda mutação que fura uma regra escolhida faz o código daquela regra
   aparecer, por mais que a mutação traga outras violações junto.
2. Trocar a versão de todos os exercícios para «completa» esvazia a versão curta (RF-17, T-052).
3. Trocar os dias da semana das sessões sem juntar dias seguidos nunca cria violação nova.
4. Um plano válido de 2 ou mais dias, ao perder todas as séries de pernas, passa a violar
   `regra.pernas_dias`.
"""

import copy
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.rules import BalanceThresholds, PlanLimits
from coach.domain.vocab import (
    LEG_PATTERNS,
    PULL_PATTERNS,
    PUSH_PATTERNS,
    Block,
    MovementPattern,
)
from coach.validation import balance

Data = dict[str, Any]
Draw = Callable[[st.SearchStrategy[Any]], Any]
Spot = tuple[int, int]

SESSION_MINUTES = 70
NEUTRAL = ["core", "gluteo_medio", "manguito"]
PROPERTY_SETTINGS = settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.filter_too_much]
)


def _data() -> Data:
    return copy.deepcopy(example_plan().model_dump(mode="json"))


def _spots(d: Data, keep: Callable[[dict[str, Any]], bool]) -> list[Spot]:
    return [
        (day, index)
        for day, session in enumerate(d["days"])
        for index, exercise in enumerate(session["exercises"])
        if keep(exercise)
    ]


def _ex(d: Data, spot: Spot) -> dict[str, Any]:
    exercise: dict[str, Any] = d["days"][spot[0]]["exercises"][spot[1]]
    return exercise


def _working(patterns: frozenset[MovementPattern]) -> Callable[[dict[str, Any]], bool]:
    values = {str(p) for p in patterns}
    return lambda ex: ex["block"] != Block.PREP and ex["pattern"] in values


def _strength(ex: dict[str, Any]) -> bool:
    return bool(ex["block"] == Block.STRENGTH)


# --- mutações: cada uma fura a regra do nome e devolve os argumentos de check que mudam ----------


def _pull_push(draw: Draw, d: Data) -> Data:
    for spot in draw(st.lists(st.sampled_from(_spots(d, _working(PULL_PATTERNS))), min_size=1)):
        _ex(d, spot)["pattern"] = draw(st.sampled_from(sorted(PUSH_PATTERNS)))
    return {}


def _knee_hip(draw: Draw, d: Data) -> Data:
    source = draw(st.sampled_from(sorted(LEG_PATTERNS)))
    (target,) = LEG_PATTERNS - {source}
    spots = _spots(d, _working(frozenset({source})))
    for spot in draw(st.lists(st.sampled_from(spots), min_size=1, unique=True)):
        _ex(d, spot)["pattern"] = str(target)
    return {}


def _unilateral_legs(draw: Draw, d: Data) -> Data:
    def unilateral_leg(ex: dict[str, Any]) -> bool:
        return _working(LEG_PATTERNS)(ex) and ex["laterality"] == "unilateral"

    spots = _spots(d, unilateral_leg)
    for spot in draw(st.lists(st.sampled_from(spots), min_size=2, unique=True)):
        _ex(d, spot).update(laterality="bilateral", starting_side="ambos")
    return {}


def _leg_days(draw: Draw, d: Data) -> Data:
    for spot in _spots(d, _working(LEG_PATTERNS)):
        _ex(d, spot)["pattern"] = draw(st.sampled_from(NEUTRAL))
    return {}


def _carry(draw: Draw, d: Data) -> Data:
    day = draw(st.integers(0, len(d["days"]) - 1))
    for exercise in d["days"][day]["exercises"]:
        if exercise["pattern"] in {"carregar", "anti_rotacao"}:
            exercise["pattern"] = draw(st.sampled_from(NEUTRAL))
    return {}


def _prep(draw: Draw, d: Data) -> Data:
    day = draw(st.integers(0, len(d["days"]) - 1))
    missing = draw(st.sampled_from(["equilibrio", "mobilidade"]))
    candidates = ["equilibrio", "mobilidade", "dominante_de_quadril", *NEUTRAL]
    others = [p for p in candidates if p != missing]
    for exercise in d["days"][day]["exercises"]:
        if exercise["block"] == "preparo" and exercise["pattern"] == missing:
            exercise["pattern"] = draw(st.sampled_from(others))
    return {}


def _consecutive(draw: Draw, d: Data) -> Data:
    first, second = draw(st.permutations(range(len(d["days"]))))[:2]
    patterns = [ex["pattern"] for ex in d["days"][first]["exercises"] if _strength(ex)]
    strength = [i for i, ex in enumerate(d["days"][second]["exercises"]) if _strength(ex)]
    d["days"][second]["exercises"][draw(st.sampled_from(strength))]["pattern"] = draw(
        st.sampled_from(patterns)
    )
    # T-171: o segundo vem logo depois do primeiro na sequência; os outros, em qualquer ordem
    others = draw(st.permutations([i for i in range(len(d["days"])) if i not in (first, second)]))
    _reorder(d, [first, second, *others])
    return {}


def _reorder(d: Data, order: list[int]) -> None:
    """Os treinos nesta ordem, renumerados de 1 em diante."""
    d["days"] = [d["days"][i] for i in order]
    for position, session in enumerate(d["days"], 1):
        session["position"] = position


def _block_order(draw: Draw, d: Data) -> Data:
    day = draw(st.integers(0, len(d["days"]) - 1))
    exercises = d["days"][day]["exercises"]
    index = draw(st.integers(0, len(exercises) - 1))
    orders = [Block(ex["block"]).order for ex in exercises]
    new_block = draw(st.sampled_from(list(Block)))
    orders[index] = new_block.order
    assume(orders != sorted(orders))
    exercises[index]["block"] = str(new_block)
    return {}


def _block_missing(draw: Draw, d: Data) -> Data:
    day = draw(st.integers(0, len(d["days"]) - 1))
    block = draw(st.sampled_from(list(Block)))
    d["days"][day]["exercises"] = [ex for ex in d["days"][day]["exercises"] if ex["block"] != block]
    return {}


def _main_lifts(draw: Draw, d: Data) -> Data:
    day = draw(st.integers(0, len(d["days"]) - 1))
    exercises = d["days"][day]["exercises"]
    strength = [i for i, ex in enumerate(exercises) if _strength(ex)]
    count = draw(st.sampled_from([0, 3, 4]))
    if count == 0:
        d["days"][day]["exercises"] = [ex for ex in exercises if not _strength(ex)]
    else:
        extra = copy.deepcopy(exercises[strength[-1]])
        for _ in range(count - len(strength)):
            exercises.insert(strength[-1] + 1, copy.deepcopy(extra))
    return {}


def _strength_sets(draw: Draw, d: Data) -> Data:
    spot = draw(st.sampled_from(_spots(d, _strength)))
    _ex(d, spot)["sets"] = draw(st.sampled_from([1, 2, 6]))
    return {}


def _strength_reps(draw: Draw, d: Data) -> Data:
    exercise = _ex(d, draw(st.sampled_from(_spots(d, _strength))))
    if draw(st.booleans()):
        exercise["range_min"] = draw(st.integers(1, 2))
    else:
        exercise["range_max"] = draw(st.integers(7, 30))
    return {}


def _strength_rir(draw: Draw, d: Data) -> Data:
    spot = draw(st.sampled_from(_spots(d, _strength)))
    _ex(d, spot)["target_rir"] = draw(st.sampled_from([0, 1, 4, 5]))
    return {}


def _strength_pattern(draw: Draw, d: Data) -> Data:
    spot = draw(st.sampled_from(_spots(d, _strength)))
    _ex(d, spot)["pattern"] = draw(st.sampled_from(NEUTRAL))
    return {}


def _unilateral_reps(draw: Draw, d: Data) -> Data:
    def in_unilateral_block(ex: dict[str, Any]) -> bool:
        return bool(ex["block"] == "unilateral_estabilidade" and ex["unit"] == "repeticoes")

    exercise = _ex(d, draw(st.sampled_from(_spots(d, in_unilateral_block))))
    if draw(st.booleans()):
        exercise["range_min"] = draw(st.integers(1, 5))
    else:
        exercise["range_max"] = draw(st.integers(13, 30))
    return {}


def _weeks(draw: Draw, d: Data) -> Data:
    weeks = draw(st.integers(4, 6))
    low = draw(st.integers(4, 6))
    high = draw(st.integers(low, 6))
    assume(not low <= weeks <= high)
    d["progression_weeks"] = weeks
    limits = PlanLimits().overridden({"progression_weeks_min": low, "progression_weeks_max": high})
    return {"limits": limits}





def _duration(draw: Draw, d: Data) -> Data:
    # tetos de 0 a 56: a maior sessão do exemplo com as constantes medidas (59,1 min, T-173)
    # passa da folga de 5% até aqui (56 × 1,05 = 58,8)
    return {"session_minutes": draw(st.integers(0, 56))}


def _duration_short(draw: Draw, d: Data) -> Data:
    # o exercício 5 (anti-rotação ou glúteo, «completa») entra na curta: 31,5 a 43,5 min > 25
    day = draw(st.integers(0, len(d["days"]) - 1))
    d["days"][day]["exercises"][5]["version"] = "curta"
    return {}


def _duration_medium(draw: Draw, d: Data) -> Data:
    # os exercícios 4 e 5 (a partir de «completa») entram na média: 44,7 a 53,7 min > 40
    day = draw(st.integers(0, len(d["days"]) - 1))
    d["days"][day]["exercises"][4]["version"] = "media"
    d["days"][day]["exercises"][5]["version"] = "media"
    return {}


def _short_empty(draw: Draw, d: Data) -> Data:
    # nenhum exercício fica na curta
    later = draw(st.sampled_from(["media", "completa"]))
    for session in d["days"]:
        for exercise in session["exercises"]:
            exercise["version"] = later
    return {}


def _version_order(draw: Draw, d: Data) -> Data:
    # um exercício do fim volta a uma versão menor que a dos que vêm antes
    spot = draw(st.sampled_from([(0, 5), (0, 6), (1, 5), (1, 6), (2, 6)]))
    _ex(d, spot)["version"] = draw(st.sampled_from(["curta", "media"]))
    return {}


def _superset_split(draw: Draw, d: Data) -> Data:
    # um membro do superset muda de versão
    spot = draw(st.sampled_from([(1, 5), (1, 6), (2, 2), (2, 3)]))
    current = _ex(d, spot)["version"]
    _ex(d, spot)["version"] = draw(
        st.sampled_from([v for v in ("curta", "media", "completa") if v != current])
    )
    return {}


MUTATIONS: dict[str, Callable[[Draw, Data], Data]] = {
    "regra.puxar_empurrar": _pull_push,
    "regra.joelho_quadril": _knee_hip,
    "regra.unilateral_pernas": _unilateral_legs,
    "regra.pernas_dias": _leg_days,
    "regra.carregar_ou_antirrotacao": _carry,
    "regra.preparo_equilibrio_mobilidade": _prep,
    "regra.forca_dias_seguidos": _consecutive,
    "regra.ordem_dos_blocos": _block_order,
    "regra.bloco_ausente": _block_missing,
    "regra.forca_basicos": _main_lifts,
    "regra.forca_series": _strength_sets,
    "regra.forca_repeticoes": _strength_reps,
    "regra.forca_rir": _strength_rir,
    "regra.forca_padrao": _strength_pattern,
    "regra.unilateral_repeticoes": _unilateral_reps,
    "regra.semanas_do_mesociclo": _weeks,
    "regra.duracao": _duration,
    "regra.duracao_curta": _duration_short,
    "regra.duracao_media": _duration_medium,
    "regra.versao_curta_vazia": _short_empty,
    "regra.versao_fora_de_ordem": _version_order,
    "regra.superset_partido": _superset_split,
}


def _check_codes(plan: MesocyclePlan, args: Data) -> set[str]:
    violations = balance.check(
        plan,
        args.get("thresholds", BalanceThresholds()),
        args.get("limits", PlanLimits()),
        args.get("session_minutes", SESSION_MINUTES),
    )
    return {v.code for v in violations}


@pytest.mark.parametrize("code", sorted(MUTATIONS))
@PROPERTY_SETTINGS
@given(data=st.data())
def test_a_mutation_that_breaks_a_rule_always_reports_its_code(
    code: str, data: st.DataObject
) -> None:
    d = _data()
    args = MUTATIONS[code](data.draw, d)
    plan = MesocyclePlan.model_validate(d)
    assert code in _check_codes(plan, args)


# --- a curta vazia (RF-17) ------------------------------------------------------------------------


def test_making_every_exercise_full_empties_the_short_version() -> None:
    """Propriedade do T-052: todo exercício «completa» faz a curta ficar vazia."""
    d = _data()
    for session in d["days"]:
        for exercise in session["exercises"]:
            exercise["version"] = "completa"
    assert "regra.versao_curta_vazia" in _check_codes(MesocyclePlan.model_validate(d), {})


# --- perder todas as séries de pernas ------------------------------------------------------------


@PROPERTY_SETTINGS
@given(keep=st.sets(st.sampled_from(range(3)), min_size=2).map(sorted))
def test_removing_all_leg_sets_from_a_valid_plan_reports_leg_days(keep: list[int]) -> None:
    """Um plano válido de 2 ou mais treinos, sem todas as séries de pernas, fura
    `regra.pernas_dias`.

    Remover = trocar o padrão das séries de trabalho de pernas por core; a sessão-modelo
    (blocos, básicos, carry, preparo) fica de pé.
    """
    d = _data()
    _reorder(d, keep)
    assume(_check_codes(MesocyclePlan.model_validate(d), {}) == set())
    for spot in _spots(d, _working(LEG_PATTERNS)):
        _ex(d, spot)["pattern"] = "core"
    assert "regra.pernas_dias" in _check_codes(MesocyclePlan.model_validate(d), {})


# --- reordenar a sequência de três treinos (T-171) ----------------------------------------------


@PROPERTY_SETTINGS
@given(order=st.permutations(range(3)))
def test_reordering_three_workouts_never_adds_a_violation(order: list[int]) -> None:
    """Com três treinos, todos são seguidos (o último e o primeiro também): qualquer ordem do
    exemplo válido continua válida, porque os pares de treinos seguidos são os mesmos."""
    d = _data()
    before = _check_codes(MesocyclePlan.model_validate(d), {})
    _reorder(d, list(order))
    after = _check_codes(MesocyclePlan.model_validate(d), {})
    assert before == set()
    assert after == set()
