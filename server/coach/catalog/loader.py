"""Carregador do catálogo de exercícios: leitura do YAML, coerência e buscas (T-016).

O catálogo (`catalog/exercises.yaml`, spec § Catálogo de exercícios) referencia cada
exercício pela **UUID** do wger (P-11). Cada entrada é validada pelo contrato
``CatalogEntry`` do T-014; o carregador ainda chega à coerência do conjunto:

- UUID e nome únicos no arquivo inteiro;
- método sugerido entre os permitidos (contrato da entrada, reportado aqui com posição);
- isometria só com unidade em segundos e método por tempo;
- mobilidade só com método por amplitude.

Isometria, aqui, é o exercício que progride «por_tempo» (spec § Progressão): nem todo
exercício em segundos é isometria — equilíbrio usa «segundos» + «por_dificuldade»
(SPEC-001, questão 3). Todo erro cita a posição da entrada (``exercises[N] («nome»)``)
para quem cuida do catálogo achar a linha no YAML.
"""

from collections.abc import Collection, Iterator, Sequence
from pathlib import Path
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from coach.domain.catalog import CatalogEntry
from coach.domain.violations import json_path
from coach.domain.vocab import (
    BodyRegion,
    Equipment,
    Laterality,
    Level,
    MobilityRegion,
    MovementPattern,
    ProgressionMethod,
    Unit,
)

EXERCISES_KEY = "exercises"


class CatalogError(ValueError):
    """Erro de leitura ou de coerência do catálogo; a mensagem traz a posição da entrada."""


class CompactEntry(BaseModel):
    """A entrada enxuta que vai no prompt do planejador (T-022), sem dados a mais."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    uuid: UUID = Field(description="UUID do exercício no wger.")
    name: str = Field(description="Nome em PT-BR.")
    pattern: MovementPattern = Field(description="Padrão de movimento.")
    laterality: Laterality = Field(description="Bilateral ou unilateral.")
    unit: Unit = Field(description="Unidade da faixa: repetições ou segundos.")
    level: Level = Field(description="Nível técnico mínimo (a regra do nível do exercício, T-176).")
    mobility_region: MobilityRegion | None = Field(
        description="Região do preparo que o exercício trabalha; vazio fora da mobilidade (T-176)."
    )
    allowed_methods: tuple[ProgressionMethod, ...] = Field(
        description="Métodos de progressão que o planejador pode escolher."
    )


class Catalog:
    """Conjunto imutável dos exercícios do catálogo, indexado por UUID.

    A ordem interna é a do arquivo YAML e nunca muda: é a ordem estável de ``entries``,
    ``by_pattern``, ``available`` e ``compact_for_prompt``.

    O exercício retirado (``planner: false``, T-187) fica em ``entries`` e em ``get``, para o
    Coach ler o plano em vigor que ainda o usa; ``by_pattern``, ``available`` e
    ``compact_for_prompt`` são a visão do planejador e não o trazem.
    """

    __slots__ = ("_entries", "_by_uuid", "_by_pattern")

    _entries: tuple[CatalogEntry, ...]
    _by_uuid: dict[UUID, CatalogEntry]
    _by_pattern: dict[MovementPattern, tuple[CatalogEntry, ...]]

    def __init__(self, entries: Sequence[CatalogEntry] = ()) -> None:
        listed = tuple(entries)
        object.__setattr__(self, "_entries", listed)
        object.__setattr__(self, "_by_uuid", {entry.uuid: entry for entry in listed})
        object.__setattr__(
            self,
            "_by_pattern",
            {
                pattern: tuple(
                    entry for entry in listed if entry.planner and entry.pattern == pattern
                )
                for pattern in MovementPattern
            },
        )

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("Catalog é imutável")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("Catalog é imutável")

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[CatalogEntry]:
        return iter(self._entries)

    @property
    def entries(self) -> tuple[CatalogEntry, ...]:
        """As entradas na ordem do arquivo."""
        return self._entries

    def get(self, uuid: UUID | str) -> CatalogEntry:
        """A entrada da UUID, retirada ou não; ``KeyError`` quando não está no catálogo."""
        key = uuid if isinstance(uuid, UUID) else UUID(uuid)
        try:
            return self._by_uuid[key]
        except KeyError:
            raise KeyError(f"exercício com UUID {key} não está no catálogo") from None

    def by_pattern(self, pattern: MovementPattern) -> tuple[CatalogEntry, ...]:
        """As entradas do padrão no catálogo do planejador, na ordem do arquivo."""
        return self._by_pattern[pattern]

    def available(
        self,
        equipment: Collection[Equipment | str] = (),
        restricted_regions: Collection[BodyRegion | str] = (),
        excluded: Collection[UUID | str] = (),
    ) -> tuple[CatalogEntry, ...]:
        """Só o que o perfil consegue fazer, na ordem do arquivo.

        Sai da lista o exercício que pede equipamento que o perfil não tem, o que
        carrega região restrita e o que foi excluído (a gosto ou por dor). O exercício
        retirado do catálogo do planejador nunca sai daqui.
        """
        have = frozenset(equipment)
        restricted = frozenset(restricted_regions)
        left_out = frozenset(
            key if isinstance(key, UUID) else UUID(key) for key in excluded
        )
        return tuple(
            entry
            for entry in self._entries
            if entry.planner
            and entry.uuid not in left_out
            and set(entry.loaded_regions).isdisjoint(restricted)
            and set(entry.equipment).issubset(have)
        )

    def compact_for_prompt(self) -> tuple[CompactEntry, ...]:
        """A lista enxuta do catálogo do planejador, na ordem estável do arquivo."""
        return tuple(
            CompactEntry(
                uuid=entry.uuid,
                name=entry.name,
                pattern=entry.pattern,
                laterality=entry.laterality,
                unit=entry.unit,
                level=entry.level,
                mobility_region=entry.mobility_region,
                allowed_methods=entry.allowed_methods,
            )
            for entry in self._entries
            if entry.planner
        )


def load_catalog(path: Path | str) -> Catalog:
    """Lê o YAML do catálogo em ``path`` e devolve a ``Catalog`` coerente.

    Levanta ``CatalogError`` com todos os problemas achados, cada um com a posição
    da entrada (``exercises[N] («nome»)``), para o catálogo crescer por PR sem erro mudo.
    """
    file = Path(path)
    try:
        text = file.read_text(encoding="utf-8")
    except OSError as error:
        raise CatalogError(f"{file}: não deu para ler o arquivo — {error}") from error
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise CatalogError(f"{file}: YAML inválido — {error}") from error

    if not isinstance(raw, dict):
        raise CatalogError(f"{file}: o topo do YAML é um mapa com a lista «{EXERCISES_KEY}»")
    items = raw.get(EXERCISES_KEY)
    if not isinstance(items, list):
        raise CatalogError(f"{file}: falta a lista «{EXERCISES_KEY}» no topo do YAML")

    problems: list[str] = []
    entries: list[CatalogEntry] = []
    first_with_uuid: dict[UUID, tuple[int, str]] = {}
    first_with_name: dict[str, int] = {}

    for position, item in enumerate(items):
        label = f"{EXERCISES_KEY}[{position}]"
        if not isinstance(item, dict):
            problems.append(f"{label}: a entrada tem que ser um mapa de campos")
            continue
        raw_name = item.get("name")
        if isinstance(raw_name, str) and raw_name:
            label += f" («{raw_name}»)"

        try:
            entry = CatalogEntry.model_validate(item)
        except ValidationError as error:
            problems.extend(
                f"{label}: {json_path(problem['loc'])} — {problem['msg']}"
                for problem in error.errors()
            )
            continue
        entries.append(entry)

        if entry.uuid in first_with_uuid:
            other_position, other_name = first_with_uuid[entry.uuid]
            problems.append(
                f"{label}: UUID {entry.uuid} repetida com "
                f"{EXERCISES_KEY}[{other_position}] («{other_name}»)"
            )
        else:
            first_with_uuid[entry.uuid] = (position, entry.name)
        if entry.name in first_with_name:
            problems.append(
                f"{label}: nome repetido com "
                f"{EXERCISES_KEY}[{first_with_name[entry.name]}]"
            )
        else:
            first_with_name[entry.name] = position

        if entry.suggested_method == ProgressionMethod.TIME and entry.unit != Unit.SECONDS:
            problems.append(
                f"{label}: isometria («por_tempo») exige unidade «segundos», "
                f"não «{entry.unit}»"
            )
        is_mobility = entry.pattern == MovementPattern.MOBILITY
        if is_mobility and entry.suggested_method != ProgressionMethod.RANGE_OF_MOTION:
            problems.append(
                f"{label}: mobilidade exige método «por_amplitude», "
                f"não «{entry.suggested_method}»"
            )

    if problems:
        listed = "\n".join(f"  - {problem}" for problem in problems)
        raise CatalogError(f"{file}:\n{listed}")
    return Catalog(entries)
