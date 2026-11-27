"""Camada 3 do validador: regras de equilíbrio e estrutura do mesociclo (SPEC-002).

``check`` é o oráculo do planejador: devolve uma ``Violation`` por regra furada, com código
estável ``regra.*`` e o caminho no plano. Os números vêm de ``BalanceThresholds`` e ``PlanLimits``
(já com a sobrescrita do perfil); o limite de minutos vem do perfil.

Padrão e lateralidade são lidos do plano: a camada 2 (catálogo) garante que batem com o catálogo.

Duração e joelho × quadril têm folga com aviso (T-084): passar do teto de duração por até
``duration_tolerance`` do teto e diferença de joelho × quadril entre a meta
(``max_knee_hip_imbalance``) e ``block_knee_hip_imbalance`` saem como ``aviso.duracao*`` e
``aviso.joelho_quadril``, que não barram o plano. As mensagens trazem a conta (minutos por
bloco e corte até o teto; séries por dia e o número que fecha na meta) porque voltam ao LLM
na tentativa seguinte.

Regras de equilíbrio pressupõem os dois lados (T-058): quem chama pode entregar em ``available``
o catálogo já filtrado pelo perfil (equipamento, exclusões e restrições que bloqueiam — o mesmo
filtro do contexto do planejador). Quando um padrão some do catálogo disponível, a regra que o
exige sai e entra um aviso ``aviso.padrao_indisponivel``, que não barra o plano (``aviso.*``).
Sem o parâmetro, a regra vale como antes.

Ênfase do corpo (T-189): com ``pernas`` ou ``tronco`` no perfil, as séries do lado da ênfase
precisam de ``min_emphasis_ratio`` × as do outro lado, por volta; a mensagem traz as séries
por treino e a conta que fecha no mínimo. «Equilibrado» (o padrão) não acende a regra.

Contagem do volume (P-10): séries de trabalho por semana, e o plano é uma volta (a sequência de
treinos, do primeiro ao último). Uma série
unilateral feita nos dois lados conta 1. Preparo e mobilidade não contam.

Versões do treino (RF-17): cada sessão tem curta, média e completa; a duração de cada uma é
medida com a mesma leitura (``duration.estimate``), a curta tem o preparo e um básico, a versão
não diminui ao longo do dia e o superset fica numa versão só.
"""

import math
from collections.abc import Collection, Iterable
from decimal import Decimal

from coach.domain.catalog import CatalogEntry
from coach.domain.plan import (
    DayPlan,
    ExercisePrescription,
    MesocyclePlan,
    exercises_for_version,
)
from coach.domain.rules import BalanceThresholds, BodyEmphasis, PlanLimits
from coach.domain.violations import Violation
from coach.domain.vocab import (
    BLOCK_ORDER,
    LEG_PATTERNS,
    PULL_PATTERNS,
    PUSH_PATTERNS,
    Block,
    Laterality,
    MovementPattern,
    Unit,
    WorkoutVersion,
)
from coach.validation import duration

PULL_PUSH = "regra.puxar_empurrar"
KNEE_HIP = "regra.joelho_quadril"
KNEE_HIP_WARNING = "aviso.joelho_quadril"
"""Aviso de joelho × quadril entre a meta e o bloqueio (T-084); não barra o plano."""
UNILATERAL_LEGS = "regra.unilateral_pernas"
LEG_DAYS = "regra.pernas_dias"
EMPHASIS = "regra.enfase"
"""Ênfase do corpo do perfil fora da conta: séries de pernas × de tronco (T-189)."""
PATTERN_UNAVAILABLE = "aviso.padrao_indisponivel"
"""Aviso de padrão que o catálogo disponível não oferece (T-058); não barra o plano."""
WARNING_PREFIX = "aviso."
"""Prefixo do canal de avisos: violação com código ``aviso.*`` nunca barra o plano."""
CARRY_OR_ANTI_ROTATION = "regra.carregar_ou_antirrotacao"
PREP_BALANCE_MOBILITY = "regra.preparo_equilibrio_mobilidade"
STRENGTH_CONSECUTIVE_DAYS = "regra.forca_dias_seguidos"
BLOCK_ORDER_CODE = "regra.ordem_dos_blocos"
BLOCK_MISSING = "regra.bloco_ausente"
STRENGTH_MAIN_LIFTS = "regra.forca_basicos"
STRENGTH_SETS = "regra.forca_series"
STRENGTH_REPS = "regra.forca_repeticoes"
STRENGTH_RIR = "regra.forca_rir"
STRENGTH_PATTERN = "regra.forca_padrao"
UNILATERAL_REPS = "regra.unilateral_repeticoes"
MESOCYCLE_WEEKS = "regra.semanas_do_mesociclo"
DURATION = "regra.duracao"
DURATION_SHORT = "regra.duracao_curta"
DURATION_MEDIUM = "regra.duracao_media"
DURATION_WARNING = "aviso.duracao"
"""Aviso de duração da versão completa dentro da folga do perfil (T-084); não barra o plano."""
DURATION_SHORT_WARNING = "aviso.duracao_curta"
"""Aviso da versão curta dentro da folga do teto dela (T-084); não barra o plano."""
DURATION_MEDIUM_WARNING = "aviso.duracao_media"
"""Aviso da versão média dentro da folga do teto dela (T-084); não barra o plano."""
SHORT_EMPTY = "regra.versao_curta_vazia"
VERSION_OUT_OF_ORDER = "regra.versao_fora_de_ordem"
SUPERSET_SPLIT = "regra.superset_partido"

UPPER_STRENGTH_PATTERNS = PUSH_PATTERNS | PULL_PATTERNS
"""Força de tronco: empurrar e puxar, horizontal e vertical (T-075)."""
STRENGTH_BASIC_PATTERNS = LEG_PATTERNS | PUSH_PATTERNS | PULL_PATTERNS
"""Básicos do bloco de força (T-081): joelho, quadril, empurrar e puxar."""
PREP_REQUIRED_PATTERNS = (MovementPattern.BALANCE, MovementPattern.MOBILITY)
BLOCK_LABELS = {
    Block.PREP: "preparo",
    Block.STRENGTH: "força",
    Block.UNILATERAL_STABILITY: "unilateral e estabilidade",
    Block.PREVENTION: "prevenção",
}
"""Nome de cada bloco na conta da mensagem de duração (T-084)."""


def check(
    plan: MesocyclePlan,
    thresholds: BalanceThresholds,
    limits: PlanLimits,
    session_minutes: int,
    *,
    available: Collection[CatalogEntry] | None = None,
    emphasis: BodyEmphasis | None = None,
) -> list[Violation]:
    """As violações das regras do motor; lista vazia quando o plano cumpre todas.

    A ordem é estável: regras da semana, do mesociclo, de cada sessão (na ordem de ``plan.days``)
    e, por fim, treinos seguidos.

    ``available`` é o catálogo depois do filtro do perfil — o mesmo do contexto do
    planejador. Sem um lado de uma regra de equilíbrio nele, a regra sai e entra o aviso
    ``aviso.padrao_indisponivel`` (T-058); ``None`` mantém a regra como antes.

    ``emphasis`` é a ênfase do corpo do perfil (``enfase``, T-189); ``None`` ou
    «equilibrado» deixa a regra de ênfase de fora.
    """
    violations = [
        *_weekly_balance(plan, thresholds, available, emphasis),
        *_mesocycle(plan, limits),
    ]
    for index, day in enumerate(plan.days):
        violations += _session(index, day, thresholds, limits, session_minutes)
    if thresholds.forbid_same_strength_pattern_on_consecutive_days:
        legs_as_one = thresholds.legs_count_as_one_strength_pattern
        if legs_as_one and available is not None and not _offers_upper_strength(available):
            # T-075: sem força de tronco no catálogo, perna pesada em treinos alternados não tem
            # o que pôr nos outros treinos; a regra das pernas sai com aviso e vale padrão por
            # padrão.
            legs_as_one = False
            violations.append(
                Violation(
                    code=PATTERN_UNAVAILABLE,
                    path="",
                    message="aviso: o catálogo disponível não tem exercício de empurrar nem de "
                    "puxar para o bloco de força, então a regra de perna pesada em treinos "
                    "seguidos não se aplica a este plano; vale a regra de cada padrão por vez",
                )
            )
        violations += _consecutive_days(plan, legs_as_one=legs_as_one)
    return violations


# --- contagem -------------------------------------------------------------------------------------


def _working_exercises(plan: MesocyclePlan) -> Iterable[ExercisePrescription]:
    for day in plan.days:
        for exercise in day.exercises:
            if exercise.block != Block.PREP and exercise.pattern != MovementPattern.MOBILITY:
                yield exercise


def weekly_sets(
    plan: MesocyclePlan,
    patterns: Collection[MovementPattern],
    laterality: Laterality | None = None,
) -> int:
    """Séries de trabalho por semana nos padrões dados (fora do preparo e da mobilidade).

    Uma série unilateral conta 1, embora seja feita nos dois lados.
    """
    return sum(
        exercise.sets
        for exercise in _working_exercises(plan)
        if exercise.pattern in patterns
        and (laterality is None or exercise.laterality == laterality)
    )


# --- semana ---------------------------------------------------------------------------------------


def _offers_pattern(available: Collection[CatalogEntry], pattern: MovementPattern) -> bool:
    return any(entry.pattern == pattern for entry in available)


def _offers_upper_strength(available: Collection[CatalogEntry]) -> bool:
    return any(entry.pattern in UPPER_STRENGTH_PATTERNS for entry in available)


def _offers_unilateral_legs(available: Collection[CatalogEntry]) -> bool:
    return any(
        entry.pattern in LEG_PATTERNS and entry.laterality == Laterality.UNILATERAL
        for entry in available
    )


def _weekly_balance(
    plan: MesocyclePlan,
    thresholds: BalanceThresholds,
    available: Collection[CatalogEntry] | None,
    emphasis: BodyEmphasis | None,
) -> list[Violation]:
    violations: list[Violation] = []

    pull = weekly_sets(plan, PULL_PATTERNS)
    push = weekly_sets(plan, PUSH_PATTERNS)
    if pull < thresholds.min_pull_to_push_ratio * push:
        violations.append(
            Violation(
                code=PULL_PUSH,
                path="",
                message=f"séries de puxar por semana ({pull}) abaixo de "
                f"{_number(thresholds.min_pull_to_push_ratio)} × as de empurrar ({push}); "
                "some horizontal e vertical",
            )
        )

    knee = weekly_sets(plan, {MovementPattern.KNEE_DOMINANT})
    hip = weekly_sets(plan, {MovementPattern.HIP_DOMINANT})
    knee_available = available is None or _offers_pattern(available, MovementPattern.KNEE_DOMINANT)
    hip_available = available is None or _offers_pattern(available, MovementPattern.HIP_DOMINANT)
    if not (knee_available and hip_available):
        # T-058: a regra pressupõe os dois lados treináveis; sem um deles no catálogo
        # disponível, ela sai com aviso (não barra) e não diz o motivo da falta (T-018).
        if not knee_available and not hip_available:
            missing = "dominante de joelho nem de quadril"
        elif not knee_available:
            missing = "dominante de joelho"
        else:
            missing = "dominante de quadril"
        violations.append(
            Violation(
                code=PATTERN_UNAVAILABLE,
                path="",
                message=f"aviso: o catálogo disponível não tem exercício {missing}, então a "
                "regra de equilíbrio joelho × quadril não se aplica a este plano",
            )
        )
    else:
        larger = max(knee, hip)
        smaller = min(knee, hip)
        if larger:
            imbalance = (larger - smaller) / larger
            if imbalance > thresholds.block_knee_hip_imbalance:
                violations.append(
                    Violation(
                        code=KNEE_HIP,
                        path="",
                        message=_knee_hip_message(plan, knee, hip, thresholds, blocked=True),
                    )
                )
            elif imbalance > thresholds.max_knee_hip_imbalance:
                violations.append(
                    Violation(
                        code=KNEE_HIP_WARNING,
                        path="",
                        message=_knee_hip_message(plan, knee, hip, thresholds, blocked=False),
                    )
                )

    legs = weekly_sets(plan, LEG_PATTERNS)
    unilateral = weekly_sets(plan, LEG_PATTERNS, Laterality.UNILATERAL)
    if available is not None and not _offers_unilateral_legs(available):
        violations.append(
            Violation(
                code=PATTERN_UNAVAILABLE,
                path="",
                message="aviso: o catálogo disponível não tem exercício unilateral de pernas "
                "(dominante de joelho ou de quadril), então a regra de séries unilaterais de "
                "pernas não se aplica a este plano",
            )
        )
    elif legs and unilateral / legs < thresholds.min_unilateral_leg_share:
        violations.append(
            Violation(
                code=UNILATERAL_LEGS,
                path="",
                message=f"séries unilaterais de pernas por semana ({unilateral} de {legs}) abaixo "
                f"de {_percent(thresholds.min_unilateral_leg_share)}; pernas = dominante de "
                "joelho + de quadril, e a série unilateral conta 1",
            )
        )

    total_days = len(plan.days)
    leg_days = sum(
        any(
            exercise.pattern in LEG_PATTERNS
            for exercise in day.exercises
            if exercise.block != Block.PREP
        )
        for day in plan.days
    )
    if leg_days < min(thresholds.min_leg_days_per_week, total_days):
        if total_days < thresholds.min_leg_days_per_week:
            detail = (
                f"o plano tem menos dias de treino que o limiar de "
                f"{thresholds.min_leg_days_per_week}, então a regra pede pernas em todos os dias"
            )
        else:
            detail = f"o perfil pede pelo menos {thresholds.min_leg_days_per_week}"
        violations.append(
            Violation(
                code=LEG_DAYS,
                path="",
                message=f"dias de treino com pernas (dominante de joelho ou de quadril) fora "
                f"do preparo na semana: {leg_days} de {total_days}; {detail}",
            )
        )

    emphasis_violation = _emphasis_violation(plan, thresholds, emphasis)
    if emphasis_violation is not None:
        violations.append(emphasis_violation)
    return violations


# --- mesociclo e perfil ---------------------------------------------------------------------------


def _working_sets_in_day(day: DayPlan, patterns: Collection[MovementPattern]) -> int:
    return sum(
        exercise.sets
        for exercise in day.exercises
        if exercise.block != Block.PREP and exercise.pattern in patterns
    )


def _sets_by_day(plan: MesocyclePlan, pattern: MovementPattern) -> str:
    """«segunda 4, quarta 6» com as séries de trabalho do padrão; vazio quando não há."""
    return _sets_by_patterns_day(plan, {pattern})


def _sets_by_patterns_day(plan: MesocyclePlan, patterns: Collection[MovementPattern]) -> str:
    """«Treino A 4, Treino B 6» com as séries de trabalho dos padrões; vazio quando não há."""
    days = [
        f"{day.label} {sets}"
        for day in plan.days
        if (sets := _working_sets_in_day(day, patterns))
    ]
    return f" ({', '.join(days)})" if days else ""


def _knee_hip_message(
    plan: MesocyclePlan,
    knee: int,
    hip: int,
    thresholds: BalanceThresholds,
    *,
    blocked: bool,
) -> str:
    """A conta da R2: séries por dia e o número que fecha na META, não no bloqueio (T-084)."""
    larger = max(knee, hip)
    smaller = min(knee, hip)
    knee_side: tuple[str, str, str] = (
        "dominante de joelho",
        "joelho",
        _sets_by_day(plan, MovementPattern.KNEE_DOMINANT),
    )
    hip_side: tuple[str, str, str] = (
        "dominante de quadril",
        "quadril",
        _sets_by_day(plan, MovementPattern.HIP_DOMINANT),
    )
    larger_side, smaller_side = (knee_side, hip_side) if knee >= hip else (hip_side, knee_side)
    target = thresholds.max_knee_hip_imbalance
    needed = math.ceil(larger * (1 - target))
    capped = math.floor(smaller / (1 - target))
    listing = (
        f"séries por semana: {knee_side[0]} {knee}{knee_side[2]} e {hip_side[0]} {hip}"
        f"{hip_side[2]}"
    )
    fix = (
        f"para ficar em até {_percent(target)}, {smaller_side[1]} precisa de pelo menos "
        f"{needed} séries ou {larger_side[1]} de no máximo {capped}"
    )
    difference = _percent((larger - smaller) / larger)
    if blocked:
        return (
            f"{listing}; diferença de {difference}, acima do bloqueio de "
            f"{_percent(thresholds.block_knee_hip_imbalance)}; {fix}"
        )
    return (
        f"aviso: {listing}; diferença de {difference}, acima da meta de {_percent(target)} e "
        f"dentro do bloqueio de {_percent(thresholds.block_knee_hip_imbalance)}; {fix}"
    )


def _emphasis_violation(
    plan: MesocyclePlan,
    thresholds: BalanceThresholds,
    emphasis: BodyEmphasis | None,
) -> Violation | None:
    """A violação da ênfase do corpo (T-189), ou ``None`` quando o plano cumpre.

    Pernas = dominante de joelho + de quadril; tronco = empurrar e puxar, horizontal e
    vertical — as séries contam como em :func:`weekly_sets`. Com «pernas», as de pernas
    precisam de ``min_emphasis_ratio`` × as de tronco; com «tronco», o espelho; com
    «equilibrado» (ou ``None``), sem regra. A mensagem traz as séries por treino e a
    conta que fecha no mínimo, porque volta ao LLM na tentativa seguinte.
    """
    if emphasis is None or emphasis is BodyEmphasis.BALANCED:
        return None
    legs = weekly_sets(plan, LEG_PATTERNS)
    trunk = weekly_sets(plan, UPPER_STRENGTH_PATTERNS)
    favored_is_legs = emphasis is BodyEmphasis.LEGS
    favored, other = (legs, trunk) if favored_is_legs else (trunk, legs)
    # Decimal pelo texto do número: 1,12 × 25 dá 28 exatos, não 28,000000000000004 do float.
    exact_ratio = Decimal(str(thresholds.min_emphasis_ratio))
    if favored >= exact_ratio * other:
        return None
    # a proporção inteira, com vírgula: com seis algarismos a conta da mensagem não fecharia
    ratio = format(exact_ratio.normalize(), "f").replace(".", ",")
    needed = math.ceil(exact_ratio * other)
    capped = math.floor(favored / exact_ratio)
    legs_days = _sets_by_patterns_day(plan, LEG_PATTERNS)
    trunk_days = _sets_by_patterns_day(plan, UPPER_STRENGTH_PATTERNS)
    if favored_is_legs:
        head = f"pernas somam {legs} séries{legs_days} e tronco {trunk}{trunk_days}"
        fix = (
            f"com ênfase nas pernas, as pernas precisam de pelo menos {needed} séries "
            f"({ratio} × {trunk}) ou o tronco de no máximo {capped}"
        )
    else:
        head = f"tronco soma {trunk} séries{trunk_days} e pernas {legs}{legs_days}"
        fix = (
            f"com ênfase no tronco, o tronco precisa de pelo menos {needed} séries "
            f"({ratio} × {legs}) ou as pernas de no máximo {capped}"
        )
    return Violation(code=EMPHASIS, path="", message=f"{head}; {fix}")


def _mesocycle(plan: MesocyclePlan, limits: PlanLimits) -> list[Violation]:
    violations: list[Violation] = []
    weeks = plan.progression_weeks
    if not limits.progression_weeks_min <= weeks <= limits.progression_weeks_max:
        violations.append(
            Violation(
                code=MESOCYCLE_WEEKS,
                path="progression_weeks",
                message=f"mesociclo com {weeks} semanas de progressão; o perfil pede de "
                f"{limits.progression_weeks_min} a {limits.progression_weeks_max}",
            )
        )
    return violations


# --- sessão ---------------------------------------------------------------------------------------


def _session(
    index: int,
    day: DayPlan,
    thresholds: BalanceThresholds,
    limits: PlanLimits,
    session_minutes: int,
) -> list[Violation]:
    path = f"days[{index}]"
    violations: list[Violation] = []
    patterns = {exercise.pattern for exercise in day.exercises}
    prep = {exercise.pattern for exercise in day.exercises if exercise.block == Block.PREP}

    if (
        thresholds.carry_or_anti_rotation_every_session
        and MovementPattern.ANTI_ROTATION not in patterns
    ):
        violations.append(
            Violation(
                code=CARRY_OR_ANTI_ROTATION,
                path=path,
                message=f"a sessão do {day.label} não tem anti-rotação",
            )
        )
    if thresholds.balance_and_mobility_in_prep:
        missing = [str(p) for p in PREP_REQUIRED_PATTERNS if p not in prep]
        if missing:
            violations.append(
                Violation(
                    code=PREP_BALANCE_MOBILITY,
                    path=path,
                    message=f"o preparo do {day.label} não tem {' nem '.join(missing)}",
                )
            )

    violations += _block_structure(path, day)
    violations += _strength_block(path, day, limits)
    violations += _unilateral_block(path, day, limits)

    violations += _duration_violations(path, day, limits, session_minutes)
    violations += _short_version(path, day)
    violations += _version_order(path, day)
    violations += _superset_versions(path, day)
    return violations


def _block_structure(path: str, day: DayPlan) -> list[Violation]:
    violations: list[Violation] = []
    highest = 0
    for position, exercise in enumerate(day.exercises):
        if exercise.block.order < highest:
            violations.append(
                Violation(
                    code=BLOCK_ORDER_CODE,
                    path=f"{path}.exercises[{position}]",
                    message=f"exercício do bloco «{exercise.block}» depois de um bloco posterior; "
                    f"a ordem é {' → '.join(BLOCK_ORDER)}",
                )
            )
            break
        highest = exercise.block.order
    present = {exercise.block for exercise in day.exercises}
    missing = [block for block in BLOCK_ORDER if block not in present]
    if missing:
        violations.append(
            Violation(
                code=BLOCK_MISSING,
                path=path,
                message=f"a sessão do {day.label} não tem o bloco {', '.join(missing)}; "
                f"a sessão-modelo é {' → '.join(BLOCK_ORDER)}",
            )
        )
    return violations


def _strength_block(path: str, day: DayPlan, limits: PlanLimits) -> list[Violation]:
    violations: list[Violation] = []
    strength = [
        (position, exercise)
        for position, exercise in enumerate(day.exercises)
        if exercise.block == Block.STRENGTH
    ]
    if not limits.strength_main_lifts_min <= len(strength) <= limits.strength_main_lifts_max:
        violations.append(
            Violation(
                code=STRENGTH_MAIN_LIFTS,
                path=path,
                message=f"o bloco de força do {day.label} tem {len(strength)} básicos; o "
                f"limite é de {limits.strength_main_lifts_min} a {limits.strength_main_lifts_max}",
            )
        )
    for position, exercise in strength:
        at = f"{path}.exercises[{position}]"
        if exercise.pattern not in STRENGTH_BASIC_PATTERNS:
            violations.append(
                Violation(
                    code=STRENGTH_PATTERN,
                    path=f"{at}.pattern",
                    message=(
                        f"{exercise.pattern} não é básico do bloco de força; o bloco de força "
                        "leva dominante de joelho, dominante de quadril, empurrar ou puxar; "
                        "anti-rotação vai no bloco unilateral e de estabilidade, "
                        "panturrilha e tibial, core, glúteo médio e manguito vão no bloco de "
                        "prevenção, e equilíbrio e mobilidade no preparo"
                    ),
                )
            )
        if not limits.strength_sets_min <= exercise.sets <= limits.strength_sets_max:
            violations.append(
                Violation(
                    code=STRENGTH_SETS,
                    path=f"{at}.sets",
                    message=f"básico com {exercise.sets} séries; o bloco de força pede de "
                    f"{limits.strength_sets_min} a {limits.strength_sets_max}",
                )
            )
        violations += _range(
            at,
            exercise,
            STRENGTH_REPS,
            limits.strength_reps_min,
            limits.strength_reps_max,
            "o bloco de força",
            require_repetitions=True,
        )
        if not limits.strength_rir_min <= exercise.target_rir <= limits.strength_rir_max:
            violations.append(
                Violation(
                    code=STRENGTH_RIR,
                    path=f"{at}.target_rir",
                    message=f"básico com RIR {exercise.target_rir}; o bloco de força pede de "
                    f"{limits.strength_rir_min} a {limits.strength_rir_max} repetições na reserva",
                )
            )
    return violations


def _unilateral_block(path: str, day: DayPlan, limits: PlanLimits) -> list[Violation]:
    violations: list[Violation] = []
    for position, exercise in enumerate(day.exercises):
        if exercise.block == Block.UNILATERAL_STABILITY and exercise.unit == Unit.REPETITIONS:
            violations += _range(
                f"{path}.exercises[{position}]",
                exercise,
                UNILATERAL_REPS,
                limits.unilateral_reps_min,
                limits.unilateral_reps_max,
                "o bloco unilateral e de estabilidade",
                require_repetitions=False,
            )
    return violations


def _range(
    at: str,
    exercise: ExercisePrescription,
    code: str,
    low: int,
    high: int,
    where: str,
    *,
    require_repetitions: bool,
) -> list[Violation]:
    wanted = f"{where} pede de {low} a {high} repetições"
    if require_repetitions and exercise.unit != Unit.REPETITIONS:
        return [
            Violation(code=code, path=f"{at}.unit", message=f"faixa em {exercise.unit}; {wanted}")
        ]
    violations: list[Violation] = []
    if exercise.range_min < low:
        violations.append(
            Violation(
                code=code,
                path=f"{at}.range_min",
                message=f"piso da faixa em {exercise.range_min}; {wanted}",
            )
        )
    if exercise.range_max > high:
        violations.append(
            Violation(
                code=code,
                path=f"{at}.range_max",
                message=f"teto da faixa em {exercise.range_max}; {wanted}",
            )
        )
    return violations


# --- versões do treino (RF-17) --------------------------------------------------------------------


def _duration_violations(
    path: str, day: DayPlan, limits: PlanLimits, session_minutes: int
) -> list[Violation]:
    """R16, R18 e R19 com a folga do perfil (T-084).

    A duração é estimativa, não medida: passar do teto por até ``duration_tolerance`` do teto
    sai aviso ``aviso.duracao*``, que não reprova. A mensagem traz a conta por bloco e o corte
    que traz a sessão de volta **ao teto**, porque a nova tentativa mira o teto — os minutos
    saem com uma casa decimal e vírgula, e a estimativa e o corte sobem para a primeira casa,
    para nunca dizer «50 min acima do limite de 50 min» (T-089).
    """
    checks = (
        (
            WorkoutVersion.SHORT,
            DURATION_SHORT,
            DURATION_SHORT_WARNING,
            limits.short_version_minutes_max,
            f"a versão {WorkoutVersion.SHORT} do {day.label}",
            "teto",
        ),
        (
            WorkoutVersion.MEDIUM,
            DURATION_MEDIUM,
            DURATION_MEDIUM_WARNING,
            limits.medium_version_minutes_max,
            f"a versão {WorkoutVersion.MEDIUM} do {day.label}",
            "teto",
        ),
        (
            WorkoutVersion.FULL,
            DURATION,
            DURATION_WARNING,
            session_minutes,
            f"a sessão do {day.label}",
            "limite",
        ),
    )
    return [
        violation
        for version, code, warning, ceiling, subject, ceiling_word in checks
        if (
            violation := _duration_violation(
                path, day, limits, version, code, warning, ceiling, subject, ceiling_word
            )
        )
        is not None
    ]


def _duration_violation(
    path: str,
    day: DayPlan,
    limits: PlanLimits,
    version: WorkoutVersion,
    code: str,
    warning: str,
    ceiling: int,
    subject: str,
    ceiling_word: str,
) -> Violation | None:
    minutes = duration.estimate(day, limits, version)
    if minutes <= ceiling:
        return None
    tolerance_cap = ceiling * (1 + limits.duration_tolerance)
    blocks = duration.minutes_by_block(day, limits, version)
    breakdown = ", ".join(
        f"{BLOCK_LABELS[block]} {_minutes(blocks[block])}" for block in BLOCK_ORDER
    )
    head = (
        f"{subject} tem duração estimada de {duration.format_minutes_up(minutes)} min, acima do "
        f"{ceiling_word} de {ceiling} min e "
    )
    tail = (
        f": {breakdown}; tire pelo menos {duration.format_minutes_up(minutes - ceiling)} min da "
        f"versão {version} (um exercício ou uma série)"
    )
    if minutes <= tolerance_cap:
        return Violation(
            code=warning,
            path=path,
            message=(
                f"aviso: {head}dentro da folga de {_percent(limits.duration_tolerance)} "
                f"({duration.format_minutes_up(tolerance_cap)} min){tail} para voltar ao "
                f"{ceiling_word}"
            ),
        )
    return Violation(
        code=code,
        path=path,
        message=(
            f"{head}da folga de {_percent(limits.duration_tolerance)} "
            f"({duration.format_minutes_up(tolerance_cap)} min){tail}"
        ),
    )


def _short_version(path: str, day: DayPlan) -> list[Violation]:
    """A curta de todo dia tem o preparo e um exercício do bloco de força."""
    chosen = exercises_for_version(day, WorkoutVersion.SHORT)
    has_prep = any(exercise.block == Block.PREP for exercise in chosen)
    has_strength = any(exercise.block == Block.STRENGTH for exercise in chosen)
    if has_prep and has_strength:
        return []
    if not has_prep and not has_strength:
        missing = "não tem nem o preparo nem exercício do bloco de força"
    elif not has_prep:
        missing = "não tem o preparo"
    else:
        missing = "não tem exercício do bloco de força"
    return [
        Violation(
            code=SHORT_EMPTY,
            path=path,
            message=f"a versão curta do {day.label} {missing}",
        )
    ]


def _version_order(path: str, day: DayPlan) -> list[Violation]:
    """A versão não diminui ao longo do dia; a curta é um começo da completa."""
    highest: WorkoutVersion | None = None
    for position, exercise in enumerate(day.exercises):
        if highest is not None and exercise.version.order < highest.order:
            return [
                Violation(
                    code=VERSION_OUT_OF_ORDER,
                    path=f"{path}.exercises[{position}]",
                    message=f"exercício da versão «{exercise.version}» depois da versão "
                    f"«{highest}»; a versão não diminui ao longo do dia, de modo que a curta "
                    "é um começo da completa",
                )
            ]
        if highest is None or exercise.version.order > highest.order:
            highest = exercise.version
    return []


def _superset_versions(path: str, day: DayPlan) -> list[Violation]:
    """Exercícios de um mesmo superset têm a mesma versão: ele acontece por inteiro."""
    violations: list[Violation] = []
    first_seen: dict[str, WorkoutVersion] = {}
    reported: set[str] = set()
    for position, exercise in enumerate(day.exercises):
        if not exercise.superset_group:
            continue
        first = first_seen.get(exercise.superset_group)
        if first is None:
            first_seen[exercise.superset_group] = exercise.version
        elif first != exercise.version and exercise.superset_group not in reported:
            reported.add(exercise.superset_group)
            violations.append(
                Violation(
                    code=SUPERSET_SPLIT,
                    path=f"{path}.exercises[{position}]",
                    message=f"o superset «{exercise.superset_group}» do {day.label} mistura as "
                    f"versões «{first}» e «{exercise.version}»; exercícios lado a lado entram "
                    "na mesma versão",
                )
            )
    return violations


# --- treinos seguidos ---------------------------------------------------------------------------


def _consecutive_days(plan: MesocyclePlan, *, legs_as_one: bool) -> list[Violation]:
    """Mesmo padrão no bloco de força em treinos seguidos na sequência (spec rev. 45).

    Com ``legs_as_one`` (T-075), dominante de joelho e de quadril contam como um grupo só, as
    «pernas»: joelho num treino e quadril no seguinte já é perna pesada em treinos seguidos, porque
    os dois dividem glúteos e eretores da coluna. Os outros padrões seguem um por um.

    Depois do último treino vem o primeiro, numa volta nova, então o último e o primeiro também
    são seguidos. Um plano de um treino só não tem treino seguido. A violação aponta o segundo dos
    dois treinos.
    """
    if len(plan.days) < 2:
        return []
    heavy = [
        {ex.pattern for ex in day.exercises if ex.block == Block.STRENGTH} for day in plan.days
    ]
    violations: list[Violation] = []
    for index, day in enumerate(plan.days):
        previous_index = index - 1 if index > 0 else len(plan.days) - 1
        previous = plan.days[previous_index]
        shared = heavy[previous_index] & heavy[index]
        heavy_legs = False
        if legs_as_one:
            heavy_legs = bool(LEG_PATTERNS & heavy[previous_index]) and bool(
                LEG_PATTERNS & heavy[index]
            )
            shared -= LEG_PATTERNS
        if not (shared or heavy_legs):
            continue
        where = f"no bloco de força em {previous.label} e {day.label}, treinos seguidos"
        reasons: list[str] = []
        if heavy_legs:
            reasons.append(f"perna pesada (dominante de joelho ou de quadril) {where}")
        if shared:
            reasons.append(f"{', '.join(sorted(shared))} {where}")
        violations.append(
            Violation(
                code=STRENGTH_CONSECUTIVE_DAYS,
                path=f"days[{index}]",
                message="; ".join(reasons),
            )
        )
    return violations


# --- texto ----------------------------------------------------------------------------------------


def _number(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _percent(value: float) -> str:
    return f"{value * 100:.0f}%"


def _minutes(value: float) -> str:
    """Minutos com uma casa decimal e vírgula (T-089): 52,4; 63 sai 63,0."""
    return f"{value:.1f}".replace(".", ",")
