"""A regra de ênfase do corpo no validador (T-189): ``regra.enfase``.

Costura: ``validate_with_warnings`` com o ``ValidationContext`` de
``validation_context(profile, catalog)``, como o planejador monta. Os planos são
escritos à mão sobre o ``catalog_mini`` e passam em TODAS as outras regras — só a
ênfase os separa — com a mesma divisão de séries das versões reais da proposta de
25/11/2026: ``ccd9f8ce`` (pernas 24: joelho 13, quadril 11; tronco 18: puxar 12,
empurrar 6) e ``efd5aa71`` (pernas 22, tronco 21).

Oráculo, contado à mão (séries de trabalho, fora do preparo e da mobilidade):

- **plano no teto** (o ``ccd9f8ce``): pernas 24 — Treino A 7 (agachamento 4 +
  afundo 3), Treino B 4 (terra unilateral), Treino C 7 (terra romeno 4 + búlgaro 3),
  Treino D 6 (afundo 3 + terra unilateral 3); joelho 13 e quadril 11 (diferença de
  15,4%, dentro da meta de 20%). Tronco 18 — Treino A 3, B 6, C 3, D 6; puxar 12
  (barra fixa 3, gorila 3 + 3, remada curvada 3) e empurrar 6 (supino 3,
  desenvolvimento 3), puxar ≥ empurrar.
- **plano fora da ênfase** (o ``efd5aa71``): pernas 22 (agachamento e terra romeno
  caem para 3 séries: A 6, B 4, C 6, D 6) e tronco 21 (entra a remada gorila no
  Treino C: A 3, B 6, C 6, D 6).

Com ênfase em pernas e ``min_emphasis_ratio`` 1,2 (o padrão): 24 ≥ 1,2 × 18 passa;
22 < 1,2 × 21 reprova, e a mensagem pede 26 séries de pernas (teto de 25,2) ou no
máximo 18 de tronco (22 ÷ 1,2 = 18,33).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from coach.catalog.loader import load_catalog
from coach.planner.planner import validation_context
from coach.profile.model import AthleteProfile
from coach.validation.pipeline import validate_with_warnings

CATALOG_MINI = Path(__file__).resolve().parents[1] / "fixtures" / "catalog_mini.yaml"
ENFASE = "regra.enfase"

PERFIL: dict[str, Any] = {
    "idade": 41,
    "altura_cm": 183,
    "experiencia": "intermediario",
    "objetivos": {"forca_geral": 5, "equilibrio": 4},
    "treinos_por_semana": 4,
    "minutos_por_sessao": 80,
    "equipamentos": [
        "barra",
        "anilhas",
        "rack",
        "banco",
        "halteres",
        "barra_fixa",
        "elastico",
        "polia",
    ],
    "incremento_anilha_kg": 1.25,
    "incremento_halter_kg": 2.0,
}


def _perfil(**substituir: Any) -> AthleteProfile:
    return AthleteProfile.model_validate({**PERFIL, **substituir})


def _outcome(texto: str, perfil: AthleteProfile) -> tuple[Any, list[Any], list[Any]]:
    ctx = validation_context(perfil, load_catalog(CATALOG_MINI))
    outcome = validate_with_warnings(texto, ctx)
    return outcome.plan, outcome.violations, outcome.warnings


# --- os planos, escritos à mão sobre o catalog_mini ----------------------------------------------


def _ex(
    uuid: str,
    block: str,
    pattern: str,
    laterality: str,
    method: str,
    unit: str,
    sets: int,
    rmin: int,
    rmax: int,
    rir: int,
    rest: int,
    version: str,
    alternatives: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "exercise_id": uuid,
        "block": block,
        "pattern": pattern,
        "laterality": laterality,
        "starting_side": "ambos" if laterality == "bilateral" else "esquerdo",
        "method": method,
        "unit": unit,
        "sets": sets,
        "range_min": rmin,
        "range_max": rmax,
        "target_rir": rir,
        "rest_seconds": rest,
        "superset_group": "",
        "notes": "",
        "version": version,
        "alternatives": alternatives or [],
    }


EQUILIBRIO_A = "25f682f0-6148-49da-83d5-6bd340e4c8de"
EQUILIBRIO_B = "f9880802-e5bd-4143-97f6-d0ee82ba9dd2"
MOB_TORNOZELO = "60ae88f3-581a-40cc-aa41-da7cf52cab1a"
MOB_QUADRIL = "95829678-c0bc-4e40-a52a-c2f9a307b7c7"
MOB_TORACICA = "823eb01b-5d5b-4d6b-b930-8027d4d5586e"
MOB_OMBRO = "18222eda-70df-4019-a06c-3959dd9090ba"
AGACHAMENTO = "ba481fe3-f2f7-4165-979f-c7d6bddd3c61"
SUPINO = "030a1214-7efe-4c48-9441-208a452b77cd"
AFUNDO = "9c4bec57-8cc2-41b7-99db-4b023aad485c"
PALLOF = "c7f55ab9-915d-4edc-afb1-d09dbe5e5a2c"
PRANCHA = "b43d6239-db1e-42e2-9506-70af449fa356"
BARRA_FIXA = "16a40257-71f2-400e-a414-34b5f0346328"
TERRA_UNI = "bbccff1d-d6e2-4615-9990-f85116a917f2"
GORILA = "81015468-545f-4170-9b46-701afe77848e"
MANGUITO = "1a1397d4-a7e2-498d-818c-16cf5d161041"
TERRA_ROMENO = "c38c6191-de07-4038-a12c-89ac7736b0c3"
REMADA_CURVADA = "09985320-0f02-45df-a497-a0614d81c9a5"
BULGARO = "a3f53507-f032-406d-a75f-e1b06a31901e"
CONCHA = "ca3ca5d0-5231-4420-ad06-fa3d32693a1b"
DESENVOLVIMENTO = "fe79653b-7241-43f4-859f-3efe0bf4d761"
PANTURRILHA = "58ca3e51-ea64-4771-a74a-a74d29f5c40c"


def _treino_a(agach_sets: int) -> dict[str, Any]:
    return {
        "position": 1,
        "exercises": [
            _ex(
                EQUILIBRIO_A,
                "preparo",
                "equilibrio",
                "unilateral",
                "por_dificuldade",
                "segundos",
                2,
                20,
                30,
                4,
                15,
                "curta",
            ),
            _ex(
                MOB_TORNOZELO,
                "preparo",
                "mobilidade",
                "unilateral",
                "por_amplitude",
                "repeticoes",
                2,
                5,
                6,
                4,
                0,
                "curta",
            ),
            _ex(
                AGACHAMENTO,
                "forca",
                "dominante_de_joelho",
                "bilateral",
                "carga_por_esforco",
                "repeticoes",
                agach_sets,
                4,
                6,
                2,
                120,
                "curta",
                ["b7c6a444-90ea-4f5b-9fea-748311606eaa"],
            ),
            _ex(
                SUPINO,
                "forca",
                "empurrar_horizontal",
                "bilateral",
                "carga_por_esforco",
                "repeticoes",
                3,
                4,
                6,
                2,
                120,
                "media",
                ["3717d144-7815-4a97-9a56-956fb889c996", "e4966cb8-9089-4595-9c78-99a27821e6ff"],
            ),
            _ex(
                AFUNDO,
                "unilateral_estabilidade",
                "dominante_de_joelho",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                3,
                8,
                10,
                2,
                60,
                "completa",
            ),
            _ex(
                PALLOF,
                "unilateral_estabilidade",
                "anti_rotacao",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                3,
                8,
                10,
                2,
                30,
                "completa",
                ["6349365e-e901-4280-a1b7-65734986f47d"],
            ),
            _ex(
                PRANCHA,
                "prevencao",
                "core",
                "bilateral",
                "por_tempo",
                "segundos",
                2,
                30,
                40,
                3,
                30,
                "completa",
                ["d059c63d-0a81-48a3-912a-44070c0def2e"],
            ),
        ],
    }


def _treino_b(terra_uni_sets: int) -> dict[str, Any]:
    return {
        "position": 2,
        "exercises": [
            _ex(
                EQUILIBRIO_B,
                "preparo",
                "equilibrio",
                "unilateral",
                "por_dificuldade",
                "segundos",
                2,
                20,
                30,
                4,
                15,
                "curta",
            ),
            _ex(
                MOB_QUADRIL,
                "preparo",
                "mobilidade",
                "unilateral",
                "por_amplitude",
                "repeticoes",
                2,
                5,
                6,
                4,
                0,
                "curta",
            ),
            _ex(
                BARRA_FIXA,
                "forca",
                "puxar_vertical",
                "bilateral",
                "carga_por_esforco",
                "repeticoes",
                3,
                4,
                6,
                2,
                120,
                "curta",
                ["55b9d286-c4cc-4a29-97ad-58cb13c2bb7e"],
            ),
            _ex(
                TERRA_UNI,
                "unilateral_estabilidade",
                "dominante_de_quadril",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                terra_uni_sets,
                8,
                10,
                2,
                60,
                "completa",
                ["957ca37c-b6d7-4c30-8ba9-9512b0fa2659"],
            ),
            _ex(
                GORILA,
                "unilateral_estabilidade",
                "puxar_horizontal",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                3,
                8,
                10,
                2,
                60,
                "completa",
            ),
            _ex(
                PALLOF,
                "unilateral_estabilidade",
                "anti_rotacao",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                3,
                8,
                10,
                2,
                30,
                "completa",
                ["6349365e-e901-4280-a1b7-65734986f47d"],
            ),
            _ex(
                MANGUITO,
                "prevencao",
                "manguito",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                2,
                10,
                12,
                3,
                30,
                "completa",
                ["aa3b4ebe-6dee-45ad-a345-cf2acebf4159", "dc3a2072-abc3-4ef9-b8e6-f5ae6b11bc7f"],
            ),
        ],
    }


def _treino_c(terra_romeno_sets: int, gorila: bool) -> dict[str, Any]:
    exercises = [
        _ex(
            EQUILIBRIO_A,
            "preparo",
            "equilibrio",
            "unilateral",
            "por_dificuldade",
            "segundos",
            2,
            20,
            30,
            4,
            15,
            "curta",
        ),
        _ex(
            MOB_TORACICA,
            "preparo",
            "mobilidade",
            "unilateral",
            "por_amplitude",
            "repeticoes",
            2,
            6,
            8,
            4,
            0,
            "curta",
        ),
        _ex(
            TERRA_ROMENO,
            "forca",
            "dominante_de_quadril",
            "bilateral",
            "carga_por_esforco",
            "repeticoes",
            terra_romeno_sets,
            4,
            6,
            2,
            120,
            "curta",
            ["65d12ecf-54b8-466d-a412-e55c396cad69"],
        ),
        _ex(
            REMADA_CURVADA,
            "forca",
            "puxar_horizontal",
            "bilateral",
            "carga_por_esforco",
            "repeticoes",
            3,
            4,
            6,
            2,
            120,
            "media",
            ["0ecfec6f-5d0f-4e8a-8d37-f6203a8923b8", "8d56eb18-b000-41ff-8b31-c74df3a4b34b"],
        ),
        _ex(
            BULGARO,
            "unilateral_estabilidade",
            "dominante_de_joelho",
            "unilateral",
            "dupla_progressao",
            "repeticoes",
            3,
            8,
            10,
            2,
            60,
            "completa",
            [AFUNDO],
        ),
    ]
    if gorila:
        exercises.append(
            _ex(
                GORILA,
                "unilateral_estabilidade",
                "puxar_horizontal",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                3,
                8,
                10,
                2,
                60,
                "completa",
            )
        )
    exercises += [
        _ex(
            PALLOF,
            "unilateral_estabilidade",
            "anti_rotacao",
            "unilateral",
            "dupla_progressao",
            "repeticoes",
            3,
            8,
            10,
            2,
            30,
            "completa",
            ["6349365e-e901-4280-a1b7-65734986f47d"],
        ),
        _ex(
            CONCHA,
            "prevencao",
            "gluteo_medio",
            "unilateral",
            "dupla_progressao",
            "repeticoes",
            2,
            12,
            15,
            3,
            30,
            "completa",
        ),
    ]
    return {"position": 3, "exercises": exercises}


def _treino_d() -> dict[str, Any]:
    return {
        "position": 4,
        "exercises": [
            _ex(
                EQUILIBRIO_B,
                "preparo",
                "equilibrio",
                "unilateral",
                "por_dificuldade",
                "segundos",
                2,
                20,
                30,
                4,
                15,
                "curta",
            ),
            _ex(
                MOB_OMBRO,
                "preparo",
                "mobilidade",
                "bilateral",
                "por_amplitude",
                "repeticoes",
                2,
                8,
                10,
                4,
                0,
                "curta",
            ),
            _ex(
                DESENVOLVIMENTO,
                "forca",
                "empurrar_vertical",
                "bilateral",
                "carga_por_esforco",
                "repeticoes",
                3,
                4,
                6,
                2,
                120,
                "curta",
                ["f4467e9a-9bb1-4e93-bec6-10a5d7738ffb"],
            ),
            _ex(
                AFUNDO,
                "unilateral_estabilidade",
                "dominante_de_joelho",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                3,
                8,
                10,
                2,
                60,
                "completa",
            ),
            _ex(
                TERRA_UNI,
                "unilateral_estabilidade",
                "dominante_de_quadril",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                3,
                8,
                10,
                2,
                60,
                "completa",
                ["957ca37c-b6d7-4c30-8ba9-9512b0fa2659"],
            ),
            _ex(
                GORILA,
                "unilateral_estabilidade",
                "puxar_horizontal",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                3,
                8,
                10,
                2,
                60,
                "completa",
            ),
            _ex(
                PALLOF,
                "unilateral_estabilidade",
                "anti_rotacao",
                "unilateral",
                "dupla_progressao",
                "repeticoes",
                3,
                8,
                10,
                2,
                30,
                "completa",
                ["6349365e-e901-4280-a1b7-65734986f47d"],
            ),
            _ex(
                PANTURRILHA,
                "prevencao",
                "panturrilha_tibial",
                "bilateral",
                "dupla_progressao",
                "repeticoes",
                2,
                12,
                15,
                3,
                30,
                "completa",
            ),
        ],
    }


_RACIONAL = (
    "Quatro treinos de corpo inteiro em sequência (Treino A a D): o próximo é sempre o "
    "seguinte ao último feito, no dia em que você puder treinar, e depois do D vem o A, "
    "numa volta nova. Cada treino abre com equilíbrio e uma mobilidade da região que a "
    "força do dia carrega, segue com um ou dois básicos em 3 ou 4 séries de 4 a 6 "
    "repetições com 2 na reserva e fecha com unilateral, anti-rotação e prevenção. Perna "
    "pesada só nos treinos alternados (A e C), porque perna pesada em treinos seguidos é "
    "proibida; nos outros, o bloco de força traz um básico de tronco, sem repetir o mesmo "
    "em treinos vizinhos. Unilaterais começam pelo lado mais fraco indicado no perfil. "
    "Escolha a carga da volta 1 pelo RIR alvo; quando bater o topo da faixa em todas as "
    "séries, suba o menor incremento."
)


def plano_no_teto() -> dict[str, Any]:
    """Pernas 24 (joelho 13, quadril 11) e tronco 18 (puxar 12, empurrar 6)."""
    return {
        "progression_weeks": 5,
        "days": [_treino_a(4), _treino_b(4), _treino_c(4, gorila=False), _treino_d()],
        "rationale": _RACIONAL,
    }


def plano_fora_da_enfase() -> dict[str, Any]:
    """Pernas 22 e tronco 21."""
    return {
        "progression_weeks": 5,
        "days": [_treino_a(3), _treino_b(4), _treino_c(3, gorila=True), _treino_d()],
        "rationale": _RACIONAL,
    }


# --- a regra ------------------------------------------------------------------------------


def test_with_leg_emphasis_a_plan_with_22_leg_sets_and_21_trunk_sets_is_a_violation() -> None:
    plan_, violations, _ = _outcome(json.dumps(plano_fora_da_enfase()), _perfil(enfase="pernas"))
    assert plan_ is None
    assert [v.code for v in violations] == [ENFASE]
    message = violations[0].message
    # os números da mensagem, contados à mão: 22 pernas, 21 de tronco, teto de 25,2 → 26,
    # e 22 ÷ 1,2 = 18,33 → 18; por treino, pernas (A 6, B 4, C 6, D 6) e tronco (A 3, B 6, C 6, D 6)
    assert "pernas somam 22 séries (Treino A 6, Treino B 4, Treino C 6, Treino D 6)" in message
    assert "e tronco 21 (Treino A 3, Treino B 6, Treino C 6, Treino D 6)" in message
    assert "pelo menos 26 séries (1,2 × 21)" in message
    assert "o tronco de no máximo 18" in message


def test_with_leg_emphasis_a_plan_with_24_leg_sets_and_18_trunk_sets_passes() -> None:
    plan_, violations, _ = _outcome(json.dumps(plano_no_teto()), _perfil(enfase="pernas"))
    assert plan_ is not None
    assert violations == []


def test_with_trunk_emphasis_the_rule_is_the_mirror() -> None:
    # o mesmo plano no teto das pernas (24 × 18) vira violação com ênfase no tronco:
    # 18 < 1,2 × 24 (teto de 28,8 → 29) e 18 ÷ 1,2 = 15
    plan_, violations, _ = _outcome(json.dumps(plano_no_teto()), _perfil(enfase="tronco"))
    assert plan_ is None
    assert [v.code for v in violations] == [ENFASE]
    message = violations[0].message
    assert "com ênfase no tronco" in message
    assert "o tronco precisa de pelo menos 29 séries (1,2 × 24)" in message
    assert "as pernas de no máximo 15" in message


def test_with_balanced_emphasis_there_is_no_emphasis_rule() -> None:
    plan_, violations, warnings = _outcome(
        json.dumps(plano_fora_da_enfase()), _perfil(enfase="equilibrado")
    )
    assert plan_ is not None
    assert violations == []
    assert all(v.code != ENFASE for v in warnings)


def test_the_profile_can_tighten_the_emphasis_ratio() -> None:
    # 24 ≥ 1,2 × 18 passa no padrão; com 1,5, o teto sobe para 27 séries (24 ÷ 1,5 = 16)
    perfil = _perfil(enfase="pernas", balance_thresholds={"min_emphasis_ratio": 1.5})
    plan_, violations, _ = _outcome(json.dumps(plano_no_teto()), perfil)
    assert plan_ is None
    assert [v.code for v in violations] == [ENFASE]
    message = violations[0].message
    assert "pelo menos 27 séries (1,5 × 18)" in message
    assert "o tronco de no máximo 16" in message


def _plano_com_series(joelho_a_mais_no_d: bool) -> dict[str, Any]:
    """Pernas 28 (ou 27) e tronco 25, subindo séries do plano fora da ênfase (22 × 21).

    Pernas: +2 no A (agachamento e unilateral), +1 no B (terra unilateral), +1 no C
    (unilateral), +1 no quadril do D e, com ``joelho_a_mais_no_d``, +1 no joelho do D:
    22 + 6 = 28 (ou 27). Tronco: +2 no B (barra e remada), +1 no C e +1 no D: 21 + 4 = 25.
    """
    plano = plano_fora_da_enfase()
    mudancas = [(0, 4, 4), (2, 4, 4), (3, 4, 4), (1, 3, 5), (0, 2, 4)]
    mudancas += [(1, 4, 4), (2, 5, 4), (3, 5, 4), (1, 2, 4)]
    if joelho_a_mais_no_d:
        mudancas.append((3, 3, 4))
    for dia, exercicio, series in mudancas:
        plano["days"][dia]["exercises"][exercicio]["sets"] = series
    return plano


def test_a_custom_ratio_at_the_exact_boundary_passes() -> None:
    # 28 = 1,12 × 25 exatamente: a regra pede «maior ou igual», então passa.
    perfil = _perfil(enfase="pernas", balance_thresholds={"min_emphasis_ratio": 1.12})
    plan_, violations, _ = _outcome(json.dumps(_plano_com_series(True)), perfil)
    assert [v.code for v in violations] == []
    assert plan_ is not None


def test_the_message_of_a_custom_ratio_rounds_the_exact_product() -> None:
    # 27 < 1,12 × 25 = 28: o mínimo é 28 (não 29) e 27 ÷ 1,12 = 24,1 → 24.
    perfil = _perfil(enfase="pernas", balance_thresholds={"min_emphasis_ratio": 1.12})
    plan_, violations, _ = _outcome(json.dumps(_plano_com_series(False)), perfil)
    assert plan_ is None
    assert [v.code for v in violations] == [ENFASE]
    message = violations[0].message
    assert "pernas somam 27 séries" in message
    assert "pelo menos 28 séries (1,12 × 25)" in message
    assert "o tronco de no máximo 24" in message


def test_the_message_shows_the_exact_custom_ratio() -> None:
    # 1,333333334 × 18 = 24,000000012 → mínimo 25; 24 ÷ 1,333333334 = 17,99… → 17.
    # A mensagem mostra a proporção inteira, para a conta dela fechar com o mínimo.
    perfil = _perfil(enfase="pernas", balance_thresholds={"min_emphasis_ratio": 1.333333334})
    plan_, violations, _ = _outcome(json.dumps(plano_no_teto()), perfil)
    assert plan_ is None
    assert [v.code for v in violations] == [ENFASE]
    message = violations[0].message
    assert "pelo menos 25 séries (1,333333334 × 18)" in message
    assert "o tronco de no máximo 17" in message
