"""Regras do preparo do dia (RF-17, spec § Regras de equilíbrio, revisão 45).

O preparo é o RAMP de Jeffreys (2007): mobilidade e ativação específicas do que o treino do dia usa.
Quatro regras, todas convenção do projeto (os números vêm de ``PlanLimits``):

- o preparo de cada treino tem de 2 a 3 exercícios (``regra.preparo_quantidade``);
- o exercício de mobilidade trabalha uma região que a força ou o unilateral do mesmo treino
  carrega (``regra.preparo_regiao``);
- o mesmo exercício de preparo entra em no máximo 2 treinos da volta (``regra.preparo_repetido``);
- a volta cobre tornozelo, quadril, coluna torácica e ombro/escápula (``regra.preparo_cobertura``).

A região que o exercício carrega (``BodyRegion``, a das restrições e da dor) e a região que o
preparo trabalha (``MobilityRegion``) são vocabulários diferentes; ``PREPARATION_FOR_LOADED`` é a
ponte, escrita à mão: o que o preparo precisa soltar ou ativar para cada região carregada.

O equilíbrio é obrigatório em todo preparo (``regra.preparo_equilibrio_mobilidade``) e não tem
``mobility_region``: ele não é cobrado da região do treino, conta para a quantidade e para o limite
de treinos por exercício, e conta como o tornozelo da volta (``BALANCE_REGION``).

Violação por treino aponta ``days[i]`` ou o exercício; a da volta, que não é de um treino só,
aponta o plano (caminho vazio). Exercício fora do catálogo fica para a camada do catálogo, que já
o reprova.
"""

from uuid import UUID

from coach.catalog.loader import Catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import DayPlan, MesocyclePlan
from coach.domain.rules import PlanLimits
from coach.domain.violations import Violation
from coach.domain.vocab import Block, BodyRegion, MobilityRegion, MovementPattern

QUANTITY = "regra.preparo_quantidade"
REGION = "regra.preparo_regiao"
REPEATED = "regra.preparo_repetido"
COVERAGE = "regra.preparo_cobertura"

PREPARATION_FOR_LOADED: dict[BodyRegion, frozenset[MobilityRegion]] = {
    BodyRegion.ANKLE_FOOT: frozenset({MobilityRegion.ANKLE}),
    BodyRegion.KNEE: frozenset({MobilityRegion.ANKLE, MobilityRegion.HIP}),
    BodyRegion.HIP: frozenset({MobilityRegion.HIP, MobilityRegion.HAMSTRING}),
    BodyRegion.LOWER_BACK: frozenset({MobilityRegion.HIP, MobilityRegion.HAMSTRING}),
    BodyRegion.THORACIC_SPINE: frozenset({MobilityRegion.THORACIC_SPINE}),
    BodyRegion.SHOULDER: frozenset(
        {MobilityRegion.SHOULDER_SCAPULA, MobilityRegion.THORACIC_SPINE}
    ),
    BodyRegion.ELBOW: frozenset({MobilityRegion.SHOULDER_SCAPULA}),
    BodyRegion.WRIST_HAND: frozenset({MobilityRegion.SHOULDER_SCAPULA}),
    BodyRegion.NECK: frozenset({MobilityRegion.THORACIC_SPINE, MobilityRegion.SHOULDER_SCAPULA}),
}
"""Para cada região que um exercício carrega, as regiões do preparo que a servem."""

REQUIRED_REGIONS = (
    MobilityRegion.ANKLE,
    MobilityRegion.HIP,
    MobilityRegion.THORACIC_SPINE,
    MobilityRegion.SHOULDER_SCAPULA,
)
"""As regiões que a volta inteira tem de cobrir, na ordem da mensagem."""

BALANCE_REGION = MobilityRegion.ANKLE
"""O equilíbrio do preparo trabalha o tornozelo."""

LABELS = {
    MobilityRegion.ANKLE: "tornozelo",
    MobilityRegion.HIP: "quadril",
    MobilityRegion.THORACIC_SPINE: "coluna torácica",
    MobilityRegion.SHOULDER_SCAPULA: "ombro e escápula",
    MobilityRegion.HAMSTRING: "posterior de coxa",
}
"""Nome de cada região do preparo na mensagem, em linguagem simples."""

_LOADING_BLOCKS = (Block.STRENGTH, Block.UNILATERAL_STABILITY)


def check(plan: MesocyclePlan, catalog: Catalog, limits: PlanLimits) -> list[Violation]:
    """Uma ``Violation`` por regra do preparo furada: da quantidade, da região e do limite de
    treinos por exercício, treino a treino; depois, a cobertura da volta."""
    entries = [_prep_entries(day, catalog) for day in plan.days]
    violations: list[Violation] = []
    for index, day in enumerate(plan.days):
        violations += _quantity(index, day, limits)
        violations += _region(index, day, entries[index], catalog)
    violations += _repeated(plan, entries, limits)
    violations += _coverage(plan, entries, catalog, limits)
    return violations


def _prep_entries(day: DayPlan, catalog: Catalog) -> list[tuple[int, CatalogEntry]]:
    """Os exercícios de preparo do treino que estão no catálogo, com a posição no treino."""
    found: list[tuple[int, CatalogEntry]] = []
    for position, exercise in enumerate(day.exercises):
        if exercise.block != Block.PREP:
            continue
        try:
            found.append((position, catalog.get(exercise.exercise_id)))
        except KeyError:
            continue
    return found


def _quantity(index: int, day: DayPlan, limits: PlanLimits) -> list[Violation]:
    count = sum(1 for exercise in day.exercises if exercise.block == Block.PREP)
    low, high = limits.prep_exercises_min, limits.prep_exercises_max
    if low <= count <= high:
        return []
    if count < low:
        fix = f"acrescente {_exercises(low - count)} de preparo"
    else:
        fix = f"tire {_exercises(count - high)} do preparo"
    return [
        Violation(
            code=QUANTITY,
            path=f"days[{index}]",
            message=f"o preparo do {day.label} tem {_exercises(count)}; o preparo do dia pede de "
            f"{low} a {high}: {fix}",
        )
    ]


def _loaded_preparation(day: DayPlan, catalog: Catalog) -> set[MobilityRegion]:
    """As regiões do preparo que a força e o unilateral do treino pedem."""
    wanted: set[MobilityRegion] = set()
    for exercise in day.exercises:
        if exercise.block not in _LOADING_BLOCKS:
            continue
        try:
            entry = catalog.get(exercise.exercise_id)
        except KeyError:
            continue
        for region in entry.loaded_regions:
            wanted |= PREPARATION_FOR_LOADED[region]
    return wanted


def _region(
    index: int, day: DayPlan, entries: list[tuple[int, CatalogEntry]], catalog: Catalog
) -> list[Violation]:
    wanted = _loaded_preparation(day, catalog)
    violations: list[Violation] = []
    for position, entry in entries:
        region = entry.mobility_region
        if region is None or region in wanted:
            continue
        options = (
            _join_regions(sorted(wanted, key=_region_order)) or "a região que o treino carrega"
        )
        violations.append(
            Violation(
                code=REGION,
                path=f"days[{index}].exercises[{position}]",
                message=f"«{entry.name}» é de {LABELS[region]}, que a força e o unilateral do "
                f"{day.label} não carregam; troque por um exercício de preparo de {options}",
            )
        )
    return violations


def _repeated(
    plan: MesocyclePlan, entries: list[list[tuple[int, CatalogEntry]]], limits: PlanLimits
) -> list[Violation]:
    limit = limits.prep_max_workouts_per_exercise
    workouts: dict[UUID, list[int]] = {}
    for index, day_entries in enumerate(entries):
        for uuid in {entry.uuid for _, entry in day_entries}:
            workouts.setdefault(uuid, []).append(index)
    violations: list[Violation] = []
    for index, day_entries in enumerate(entries):
        for position, entry in day_entries:
            days = workouts[entry.uuid]
            if len(days) <= limit or days[limit] != index:
                continue
            if any(p < position and e.uuid == entry.uuid for p, e in day_entries):
                continue
            labels = _join([plan.days[i].label for i in days])
            violations.append(
                Violation(
                    code=REPEATED,
                    path=f"days[{index}].exercises[{position}]",
                    message=f"«{entry.name}» está no preparo de {len(days)} treinos da volta "
                    f"({labels}); o limite é {limit}: troque no {plan.days[index].label} por "
                    "outro exercício da mesma região",
                )
            )
    return violations


def _regions_of(entry: CatalogEntry) -> set[MobilityRegion]:
    if entry.mobility_region is not None:
        return {entry.mobility_region}
    if entry.pattern == MovementPattern.BALANCE:
        return {BALANCE_REGION}
    return set()


def _coverage(
    plan: MesocyclePlan,
    entries: list[list[tuple[int, CatalogEntry]]],
    catalog: Catalog,
    limits: PlanLimits,
) -> list[Violation]:
    # Treino de preparo com no máximo ``prep_exercises_max`` exercícios, um deles o equilíbrio (R5):
    # volta curta demais não tem lugar para as regiões, e a regra não se aplica.
    slots = len(plan.days) * (limits.prep_exercises_max - 1)
    if slots < len(REQUIRED_REGIONS) - 1:
        return []
    covered: set[MobilityRegion] = set()
    for day_entries in entries:
        for _, entry in day_entries:
            covered |= _regions_of(entry)
    violations: list[Violation] = []
    for region in REQUIRED_REGIONS:
        if region in covered:
            continue
        target = _workout_to_change(plan, region, catalog)
        violations.append(
            Violation(
                code=COVERAGE,
                path="",
                message=f"a volta não tem preparo de {LABELS[region]} em nenhum treino; troque, "
                f"no preparo do {target.label}, um exercício por um de {LABELS[region]}",
            )
        )
    return violations


def _workout_to_change(plan: MesocyclePlan, region: MobilityRegion, catalog: Catalog) -> DayPlan:
    """O primeiro treino cuja força ou unilateral pede a região; sem ele, o último da volta."""
    for day in plan.days:
        if region in _loaded_preparation(day, catalog):
            return day
    return plan.days[-1]


# --- texto ----------------------------------------------------------------------------------------


def _exercises(count: int) -> str:
    return f"{count} exercício" if count == 1 else f"{count} exercícios"


def _region_order(region: MobilityRegion) -> int:
    return list(MobilityRegion).index(region)


def _join_regions(regions: list[MobilityRegion]) -> str:
    return _join([LABELS[region] for region in regions], last=" ou ")


def _join(items: list[str], last: str = " e ") -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])}{last}{items[-1]}"
