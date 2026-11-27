"""O conserto do plano entre as camadas 1 e 2 (T-082; SPEC-003-conserto).

O que o código sabe conferir, o código conserta (decisão do dono, 13/11/2026):
o LLM continua escolhendo os exercícios principais e as alternativas que acertar,
e o conserto resolve, antes de validar, alternativas (RF-18), método de
progressão com catálogo de método único e observações com algarismos (T-132):

- **alternativa inválida sai**: em cada exercício que existe no catálogo e não foi
  excluído, toda alternativa que geraria um ``catalogo.alternativa_*`` é retirada;
  as válidas ficam, na mesma ordem;
- **alternativa obrigatória que falta é preenchida**: equipamento disputado (barra,
  polia, rack ou banco) sem alternativa de outro equipamento ganha **uma** do
  catálogo disponível, na ordem de preferência de ``_choose_alternative``;
- **método único é corrigido**: método fora dos permitidos, com um só permitido no
  catálogo, é trocado por esse; com dois ou mais, nada muda.
- **observação com algarismo sai inteira**: qualquer caractere com ``str.isdigit()``
  verdadeiro esvazia ``notes``, inclusive em principal desconhecido ou excluído;
  séries, repetições e descanso vêm só da prescrição.

Cada mudança vira um aviso ``aviso.*`` (``WARNING_PREFIX``), que não reprova. As
camadas 2 e 3 conferem **o plano consertado**: o conserto roda antes delas e não
as substitui (AGENTS.md: nenhum número do LLM chega ao wger sem passar pelo
validador). Sem candidata no catálogo disponível, o exercício fica sem
alternativa e o ``regra.sem_alternativa`` continua reprovando, como antes.

Fora do conserto (continua voltando ao LLM): corrigir a seleção de um principal
inexistente ou excluído, padrão, lateralidade, unidade, faixa, séries e método quando o catálogo
aceita dois ou mais. A regra de «alternativa válida» é a mesma da camada 2
(``catalog_check.alternative_violations``), e as mensagens dos avisos citam só o
plano e o catálogo — nunca equipamento disponível, região restrita nem exclusão
(spec § Privacidade).

O conserto nunca levanta exceção para plano nenhum, não muda o plano de entrada
(os modelos são congelados: devolve cópia) e é idempotente: aplicado sobre o
próprio resultado, devolve o mesmo plano e nenhuma mudança.
"""

from collections.abc import Collection
from dataclasses import dataclass
from uuid import UUID

from coach.catalog.loader import Catalog
from coach.domain.catalog import CatalogEntry
from coach.domain.plan import DayPlan, ExercisePrescription, MesocyclePlan
from coach.domain.violations import Violation
from coach.domain.vocab import BodyRegion, Equipment, ProgressionMethod
from coach.validation.catalog_check import (
    ALTERNATIVE_REQUIRED_EQUIPMENT,
    alternative_violations,
    has_alternative_with_other_equipment,
    requires_alternative,
)

ALTERNATIVE_REMOVED = "aviso.alternativa_retirada"
ALTERNATIVE_ADDED = "aviso.alternativa_incluida"
METHOD_FIXED = "aviso.metodo_corrigido"
NOTE_REMOVED = "aviso.nota_com_numero"


@dataclass(frozen=True)
class RepairResult:
    """O conserto de um plano: o plano consertado e o que mudou (avisos ``aviso.*``)."""

    plan: MesocyclePlan
    changes: list[Violation]


def repair_plan(
    plan: MesocyclePlan,
    catalog: Catalog,
    equipment: Collection[Equipment | str] = (),
    restricted_regions: Collection[BodyRegion | str] = (),
    excluded: Collection[UUID | str] = (),
) -> RepairResult:
    """Conserta alternativas, método e observações com algarismos do plano.

    ``equipment``, ``restricted_regions`` e ``excluded`` são o mesmo filtro do
    perfil que a camada 2 recebe. Devolve o plano consertado e a lista do que
    mudou; o plano de entrada permanece intacto (devolve cópia quando muda algo).
    A limpeza de ``notes`` independe do catálogo e do perfil e gera ``NOTE_REMOVED``.
    """
    changes: list[Violation] = []
    days: list[DayPlan] = []
    for day_index, day in enumerate(plan.days):
        days.append(
            _repair_day(day, day_index, catalog, equipment, restricted_regions, excluded, changes)
        )
    repaired = plan if tuple(days) == plan.days else plan.model_copy(update={"days": tuple(days)})
    return RepairResult(plan=repaired, changes=changes)


def _repair_day(
    day: DayPlan,
    day_index: int,
    catalog: Catalog,
    equipment: Collection[Equipment | str],
    restricted_regions: Collection[BodyRegion | str],
    excluded: Collection[UUID | str],
    changes: list[Violation],
) -> DayPlan:
    exercises: list[ExercisePrescription] = []
    for exercise_index, exercise in enumerate(day.exercises):
        exercises.append(
            _repair_exercise(
                exercise,
                day,
                f"days[{day_index}].exercises[{exercise_index}]",
                catalog,
                equipment,
                restricted_regions,
                excluded,
                changes,
            )
        )
    if tuple(exercises) == day.exercises:
        return day
    return day.model_copy(update={"exercises": tuple(exercises)})


def _repair_exercise(
    exercise: ExercisePrescription,
    day: DayPlan,
    base: str,
    catalog: Catalog,
    equipment: Collection[Equipment | str],
    restricted_regions: Collection[BodyRegion | str],
    excluded: Collection[UUID | str],
    changes: list[Violation],
) -> ExercisePrescription:
    if any(character.isdigit() for character in exercise.notes):
        try:
            name = catalog.get(exercise.exercise_id).name
        except KeyError:
            name = str(exercise.exercise_id)
        changes.append(
            Violation(
                code=NOTE_REMOVED,
                path=f"{base}.notes",
                message=f"a observação de «{name}» trazia número e foi retirada: "
                "séries, repetições e descanso saem só da prescrição",
            )
        )
        exercise = exercise.model_copy(update={"notes": ""})
    try:
        entry = catalog.get(exercise.exercise_id)
    except KeyError:
        return exercise  # principal fora do catálogo: volta ao LLM (fora do conserto)
    if entry.uuid in _uuid_set(excluded):
        return exercise  # principal excluído: volta ao LLM (fora do conserto)
    kept = _keep_valid_alternatives(
        exercise, entry, base, catalog, equipment, restricted_regions, excluded, changes
    )
    kept = _fill_missing_alternative(
        kept, entry, day, base, catalog, equipment, restricted_regions, excluded, changes
    )
    method = _fix_method(exercise, entry, base, changes)
    if tuple(kept) == exercise.alternatives and method == exercise.method:
        return exercise
    return exercise.model_copy(update={"alternatives": tuple(kept), "method": method})


def _keep_valid_alternatives(
    exercise: ExercisePrescription,
    entry: CatalogEntry,
    base: str,
    catalog: Catalog,
    equipment: Collection[Equipment | str],
    restricted_regions: Collection[BodyRegion | str],
    excluded: Collection[UUID | str],
    changes: list[Violation],
) -> list[UUID]:
    """As alternativas válidas do exercício, na ordem; as inválidas saem com aviso."""
    kept: list[UUID] = []
    for position, alternative_id in enumerate(exercise.alternatives):
        broken = alternative_violations(
            alternative_id,
            entry,
            catalog,
            equipment,
            restricted_regions,
            excluded,
            at=f"{base}.alternatives[{position}]",
        )
        if broken:
            changes.append(
                Violation(
                    code=ALTERNATIVE_REMOVED,
                    path=f"{base}.alternatives",
                    message=f"a alternativa {_alternative_label(alternative_id, catalog)} de "
                    f"«{entry.name}» foi retirada do plano",
                )
            )
        else:
            kept.append(alternative_id)
    return kept


def _fill_missing_alternative(
    kept: list[UUID],
    entry: CatalogEntry,
    day: DayPlan,
    base: str,
    catalog: Catalog,
    equipment: Collection[Equipment | str],
    restricted_regions: Collection[BodyRegion | str],
    excluded: Collection[UUID | str],
    changes: list[Violation],
) -> list[UUID]:
    """Inclui UMA alternativa quando o equipamento disputado ficou sem nenhuma válida."""
    if not requires_alternative(entry) or has_alternative_with_other_equipment(
        kept, entry, catalog
    ):
        return kept
    candidate = _choose_alternative(entry, day, catalog, equipment, restricted_regions, excluded)
    if candidate is None:
        return kept  # sem candidata: a camada 2 continua reprovando (regra.sem_alternativa)
    changes.append(
        Violation(
            code=ALTERNATIVE_ADDED,
            path=f"{base}.alternatives",
            message=f"«{entry.name}» ganhou «{candidate.name}» como alternativa",
        )
    )
    return [*kept, candidate.uuid]


def _choose_alternative(
    entry: CatalogEntry,
    day: DayPlan,
    catalog: Catalog,
    equipment: Collection[Equipment | str],
    restricted_regions: Collection[BodyRegion | str],
    excluded: Collection[UUID | str],
) -> CatalogEntry | None:
    """A alternativa do catálogo disponível, na ordem de preferência (T-082).

    Mesmo padrão, mesma unidade, mesma lateralidade, o mesmo valor de «alternado»,
    conjunto de equipamento diferente do principal e não o próprio exercício
    (T-161: a alternativa é feita do mesmo jeito); entre as candidatas, ganha a de
    (1) equipamento sem barra, polia, rack nem banco, (2) que não é o principal de
    outro exercício do mesmo dia, (3) nome do catálogo em ordem alfabética e, por
    fim, a UUID. Sem candidata, ``None``.
    """
    other_mains = {
        other.exercise_id for other in day.exercises if other.exercise_id != entry.uuid
    }
    candidates = [
        candidate
        for candidate in catalog.available(equipment, restricted_regions, excluded)
        if candidate.uuid != entry.uuid
        and candidate.pattern == entry.pattern
        and candidate.unit == entry.unit
        and candidate.laterality == entry.laterality
        and candidate.alternating == entry.alternating
        and set(candidate.equipment) != set(entry.equipment)
    ]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda candidate: (
            not set(candidate.equipment).isdisjoint(ALTERNATIVE_REQUIRED_EQUIPMENT),
            candidate.uuid in other_mains,
            candidate.name,
            candidate.uuid,
        ),
    )


def _fix_method(
    exercise: ExercisePrescription, entry: CatalogEntry, base: str, changes: list[Violation]
) -> ProgressionMethod:
    """O método do exercício; trocado (com aviso) quando o catálogo permite um só."""
    if exercise.method in entry.allowed_methods or len(entry.allowed_methods) != 1:
        return exercise.method
    fixed = entry.allowed_methods[0]
    changes.append(
        Violation(
            code=METHOD_FIXED,
            path=f"{base}.method",
            message=f"o método de «{entry.name}» mudou para «{fixed}»",
        )
    )
    return fixed


def _alternative_label(alternative_id: UUID, catalog: Catalog) -> str:
    """O nome da alternativa no catálogo, entre «»; a UUID quando não existe."""
    try:
        return f"«{catalog.get(alternative_id).name}»"
    except KeyError:
        return str(alternative_id)


def _uuid_set(keys: Collection[UUID | str]) -> frozenset[UUID]:
    return frozenset(key if isinstance(key, UUID) else UUID(key) for key in keys)
