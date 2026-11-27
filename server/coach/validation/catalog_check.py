"""Camada 2 do validador: o plano contra o catálogo e as restrições do perfil (T-018).

Recebe o plano que passou pela camada 1 e confere cada exercício: existe no catálogo e não saiu
do catálogo do planejador (``planner: false``, T-187: o exercício retirado continua legível no plano
em vigor, mas o plano novo não o usa, nem como alternativa); padrão,
lateralidade e unidade batem com a entrada; o método está entre os permitidos; o perfil tem o
equipamento pedido; a região carregada não é restrita; o exercício não foi excluído. Com isso,
a camada 3 (T-019) pode confiar nos campos do plano que espelham o catálogo.

As alternativas de máquina ocupada (RF-18, T-052) passam pelas mesmas conferências: existem no
catálogo, são feitas do mesmo jeito que o principal — mesmo padrão, mesma unidade, mesma
lateralidade e o mesmo valor de «alternado» (T-161); o método de progressão não é conferido,
porque a alternativa segue a prescrição do principal — e cabem no
equipamento e nas restrições que bloqueiam. O principal cujo equipamento inclui barra, polia,
rack ou banco ainda precisa de ao menos uma alternativa **com outro equipamento**
(``regra.sem_alternativa``) — conferida aqui porque o equipamento vem do catálogo. A regra de
«alternativa válida» mora em ``alternative_violations`` e é a mesma que o conserto do plano usa
para retirar alternativa inválida antes de validar (T-082, ``repair``): uma regra, dois usos.

Cada regra tem código estável (``catalogo.…``) e a mensagem cita só o plano e o catálogo:
equipamento disponível, região restrita e excluídos são dado do perfil e não aparecem nas
mensagens (spec § Privacidade; as violações voltam ao LLM).
"""

from collections.abc import Collection
from uuid import UUID

from coach.catalog.loader import Catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import ExercisePrescription, MesocyclePlan
from coach.domain.violations import Violation
from coach.domain.vocab import BodyRegion, Equipment
from coach.profile.model import Restricao

EXERCISE_NOT_IN_CATALOG = "catalogo.exercicio_inexistente"
PATTERN_MISMATCH = "catalogo.padrao_divergente"
LATERALITY_MISMATCH = "catalogo.lateralidade_divergente"
UNIT_MISMATCH = "catalogo.unidade_divergente"
EQUIPMENT_UNAVAILABLE = "catalogo.equipamento_indisponivel"
RESTRICTED_REGION = "catalogo.regiao_restrita"
EXCLUDED_EXERCISE = "catalogo.exercicio_excluido"
RETIRED_EXERCISE = "catalogo.exercicio_fora_do_catalogo_do_planejador"
METHOD_NOT_ALLOWED = "catalogo.metodo_nao_permitido"

ALTERNATIVE_NOT_IN_CATALOG = "catalogo.alternativa_inexistente"
ALTERNATIVE_PATTERN_MISMATCH = "catalogo.alternativa_padrao_divergente"
ALTERNATIVE_UNIT_MISMATCH = "catalogo.alternativa_unidade"
ALTERNATIVE_LATERALITY_MISMATCH = "catalogo.alternativa_lateralidade"
ALTERNATIVE_SAME_EQUIPMENT = "catalogo.alternativa_mesmo_equipamento"
ALTERNATIVE_EQUIPMENT_UNAVAILABLE = "catalogo.alternativa_equipamento_indisponivel"
ALTERNATIVE_RESTRICTED_REGION = "catalogo.alternativa_regiao_restrita"
ALTERNATIVE_EXCLUDED = "catalogo.alternativa_excluida"
ALTERNATIVE_RETIRED = "catalogo.alternativa_fora_do_catalogo_do_planejador"
NO_ALTERNATIVE = "regra.sem_alternativa"

ALTERNATIVE_REQUIRED_EQUIPMENT = frozenset(
    {Equipment.BARBELL, Equipment.CABLE, Equipment.RACK, Equipment.BENCH}
)
"""Equipamento que pode estar ocupado e pede alternativa com outro equipamento (RF-18).

«Máquina», na spec, é a polia: o enum de equipamento não tem valor «maquina».
"""


def blocking_regions(restricoes: Collection[Restricao]) -> tuple[BodyRegion, ...]:
    """As regiões das restrições que bloqueiam (``bloqueia=True``, o padrão).

    A restrição que só avisa (``bloqueia=False``) não proíbe exercício nenhum: a
    região dela fica de fora e o cuidado com ela — execução e prevenção — é assunto
    do prompt do planejador (T-050). É isto que o validador e o catálogo do prompt
    recebem como região restrita.
    """
    return tuple(restricao.regiao for restricao in restricoes if restricao.bloqueia)


def requires_alternative(entry: CatalogEntry) -> bool:
    """Se o equipamento do exercício pode estar ocupado e pede alternativa (RF-18)."""
    return not set(entry.equipment).isdisjoint(ALTERNATIVE_REQUIRED_EQUIPMENT)


def alternative_violations(
    alternative_id: UUID,
    main: CatalogEntry,
    catalog: Catalog,
    equipment: Collection[Equipment | str] = (),
    restricted_regions: Collection[BodyRegion | str] = (),
    excluded: Collection[UUID | str] = (),
    at: str = "",
) -> list[Violation]:
    """As violações de UMA alternativa do exercício ``main``, contra catálogo e perfil.

    É a regra única de alternativa válida (RF-18), usada nos dois lugares que
    precisam dela: a camada 2 reporta cada violação (``check``) e o conserto
    (T-082, ``repair``) retira a alternativa que gera alguma — lista vazia =
    alternativa válida. ``at`` é o caminho da alternativa no plano. As mensagens
    citam só o plano e o catálogo: equipamento disponível, região restrita e
    excluídos são dado do perfil e não aparecem (spec § Privacidade).
    """
    have = frozenset(equipment)
    restricted = frozenset(restricted_regions)
    left_out = frozenset(key if isinstance(key, UUID) else UUID(key) for key in excluded)
    main_equipment = set(main.equipment)
    try:
        alternative = catalog.get(alternative_id)
    except KeyError:
        return [
            Violation(
                code=ALTERNATIVE_NOT_IN_CATALOG,
                path=at,
                message=f"a alternativa {alternative_id} de «{main.name}» não está no catálogo; "
                "use a UUID de um exercício do catálogo",
            )
        ]
    if not alternative.planner:
        return [
            Violation(
                code=ALTERNATIVE_RETIRED,
                path=at,
                message=f"a alternativa «{alternative.name}» saiu do catálogo do planejador; "
                "escolha outra alternativa",
            )
        ]
    if alternative.uuid in left_out:
        return [
            Violation(
                code=ALTERNATIVE_EXCLUDED,
                path=at,
                message=f"a alternativa «{alternative.name}» foi excluída do "
                "planejamento; escolha outra alternativa",
            )
        ]
    violations: list[Violation] = []
    if alternative.pattern != main.pattern:
        violations.append(
            Violation(
                code=ALTERNATIVE_PATTERN_MISMATCH,
                path=at,
                message=f"a alternativa «{alternative.name}» é «{alternative.pattern}» no "
                f"catálogo; o exercício é «{main.pattern}»",
            )
        )
    if alternative.unit != main.unit:
        violations.append(
            Violation(
                code=ALTERNATIVE_UNIT_MISMATCH,
                path=at,
                message=f"a alternativa «{alternative.name}» usa «{alternative.unit}» no "
                f"catálogo e o exercício é prescrito em «{main.unit}»; a alternativa "
                "segue a prescrição do principal",
            )
        )
    if (alternative.laterality, alternative.alternating) != (main.laterality, main.alternating):
        violations.append(
            Violation(
                code=ALTERNATIVE_LATERALITY_MISMATCH,
                path=at,
                message=f"a alternativa «{alternative.name}» é {_way(alternative)} no "
                f"catálogo e o exercício é {_way(main)}; a alternativa é feita do mesmo "
                "jeito que o principal",
            )
        )
    if requires_alternative(main) and set(alternative.equipment) == main_equipment:
        violations.append(
            Violation(
                code=ALTERNATIVE_SAME_EQUIPMENT,
                path=at,
                message=f"a alternativa «{alternative.name}» usa o mesmo equipamento de "
                f"«{main.name}»; escolha uma alternativa com outro equipamento",
            )
        )
    if not set(alternative.equipment).issubset(have):
        violations.append(
            Violation(
                code=ALTERNATIVE_EQUIPMENT_UNAVAILABLE,
                path=at,
                message="a alternativa pede equipamento que não está disponível; "
                "escolha outra alternativa",
            )
        )
    if not set(alternative.loaded_regions).isdisjoint(restricted):
        violations.append(
            Violation(
                code=ALTERNATIVE_RESTRICTED_REGION,
                path=at,
                message="a alternativa carrega região restrita; escolha outra alternativa",
            )
        )
    return violations


def _way(entry: CatalogEntry) -> str:
    """Como o exercício é feito: a lateralidade, com «alternado» quando troca de lado."""
    return f"{entry.laterality} alternado" if entry.alternating else str(entry.laterality)


def has_alternative_with_other_equipment(
    alternatives: Collection[UUID], entry: CatalogEntry, catalog: Catalog
) -> bool:
    """Se alguma alternativa existe no catálogo com equipamento diferente do principal."""
    main = set(entry.equipment)
    for uuid in alternatives:
        try:
            alternative = catalog.get(uuid)
        except KeyError:
            continue
        if set(alternative.equipment) != main:
            return True
    return False


def check(
    plan: MesocyclePlan,
    catalog: Catalog,
    equipment: Collection[Equipment | str] = (),
    restricted_regions: Collection[BodyRegion | str] = (),
    excluded: Collection[UUID | str] = (),
) -> list[Violation]:
    """As violações de catálogo do plano inteiro, na ordem dos dias e dos exercícios.

    ``equipment``, ``restricted_regions`` e ``excluded`` vêm do perfil (T-015) e nunca
    aparecem nas mensagens. O default vazio de ``equipment`` significa só o peso do corpo.
    """
    have = frozenset(equipment)
    restricted = frozenset(restricted_regions)
    left_out = frozenset(
        key if isinstance(key, UUID) else UUID(key) for key in excluded
    )
    violations: list[Violation] = []
    for day_index, day in enumerate(plan.days):
        for exercise_index, exercise in enumerate(day.exercises):
            base = f"days[{day_index}].exercises[{exercise_index}]"
            try:
                entry = catalog.get(exercise.exercise_id)
            except KeyError:
                violations.append(
                    Violation(
                        code=EXERCISE_NOT_IN_CATALOG,
                        path=f"{base}.exercise_id",
                        message=f"o exercício {exercise.exercise_id} não está no catálogo; "
                        "use a UUID de um exercício do catálogo",
                    )
                )
                continue
            if not entry.planner:
                violations.append(
                    Violation(
                        code=RETIRED_EXERCISE,
                        path=f"{base}.exercise_id",
                        message=f"«{entry.name}» saiu do catálogo do planejador; "
                        "escolha outro exercício",
                    )
                )
                continue
            if entry.uuid in left_out:
                violations.append(
                    Violation(
                        code=EXCLUDED_EXERCISE,
                        path=f"{base}.exercise_id",
                        message=f"«{entry.name}» foi excluído do planejamento; "
                        "escolha outro exercício",
                    )
                )
                continue
            violations.extend(_violations_of(exercise, entry, have, restricted, base))
            for position, uuid in enumerate(exercise.alternatives):
                violations.extend(
                    alternative_violations(
                        uuid,
                        entry,
                        catalog,
                        have,
                        restricted,
                        left_out,
                        at=f"{base}.alternatives[{position}]",
                    )
                )
            if requires_alternative(entry) and not has_alternative_with_other_equipment(
                exercise.alternatives, entry, catalog
            ):
                violations.append(
                    Violation(
                        code=NO_ALTERNATIVE,
                        path=f"{base}.alternatives",
                        message=f"«{entry.name}» usa barra, polia, rack ou banco e pode estar "
                        "ocupado; traga 1 ou 2 alternativas do mesmo padrão com outro "
                        "equipamento",
                    )
                )
    return violations


def _violations_of(
    exercise: ExercisePrescription,
    entry: CatalogEntry,
    have: frozenset[Equipment | str],
    restricted: frozenset[BodyRegion | str],
    base: str,
) -> list[Violation]:
    """As violações de um exercício do plano contra a entrada dele no catálogo."""
    violations: list[Violation] = []
    if exercise.pattern != entry.pattern:
        violations.append(
            Violation(
                code=PATTERN_MISMATCH,
                path=f"{base}.pattern",
                message=f"«{entry.name}» é «{entry.pattern}» no catálogo; "
                f"o plano traz «{exercise.pattern}»",
            )
        )
    if exercise.laterality != entry.laterality:
        violations.append(
            Violation(
                code=LATERALITY_MISMATCH,
                path=f"{base}.laterality",
                message=f"«{entry.name}» é {entry.laterality} no catálogo; "
                f"o plano traz {exercise.laterality}",
            )
        )
    if exercise.unit != entry.unit:
        violations.append(
            Violation(
                code=UNIT_MISMATCH,
                path=f"{base}.unit",
                message=f"«{entry.name}» usa «{entry.unit}» no catálogo; "
                f"o plano traz «{exercise.unit}»",
            )
        )
    if exercise.method not in entry.allowed_methods:
        allowed = " ou ".join(entry.allowed_methods)
        violations.append(
            Violation(
                code=METHOD_NOT_ALLOWED,
                path=f"{base}.method",
                message=f"«{entry.name}» aceita só {allowed}; "
                f"o plano traz «{exercise.method}»",
            )
        )
    if not set(entry.equipment).issubset(have):
        violations.append(
            Violation(
                code=EQUIPMENT_UNAVAILABLE,
                path=f"{base}.exercise_id",
                message=f"«{entry.name}» pede equipamento que não está disponível; "
                "escolha outro exercício",
            )
        )
    if not set(entry.loaded_regions).isdisjoint(restricted):
        violations.append(
            Violation(
                code=RESTRICTED_REGION,
                path=f"{base}.exercise_id",
                message=f"«{entry.name}» carrega região restrita; escolha outro exercício",
            )
        )
    return violations
