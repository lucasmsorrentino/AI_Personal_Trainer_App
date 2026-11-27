"""CatalogEntry: um exercício permitido do catálogo curado (SPEC-001 § CatalogEntry).

O catálogo referencia o exercício pela **UUID** do wger, que é a mesma em toda instância; o id
numérico é local e se resolve na hora de escrever a rotina (P-11). O carregador do YAML e a
coerência do conjunto (UUID e nome únicos, isometria com segundos...) são do T-016; aqui fica só a
forma de uma entrada.
"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from coach.domain.vocab import (
    BodyRegion,
    Equipment,
    Implement,
    Laterality,
    Level,
    MobilityRegion,
    MovementPattern,
    ProgressionMethod,
    Unit,
)

NAME_MAX_LENGTH = 80


class CatalogEntry(BaseModel):
    """Um exercício do catálogo, com o que o motor precisa saber dele."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    uuid: UUID = Field(description="UUID do exercício no wger (não o id numérico local).")
    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH, description="Nome em PT-BR.")
    pattern: MovementPattern = Field(description="Padrão de movimento.")
    laterality: Laterality = Field(description="Bilateral ou unilateral.")
    alternating: bool = Field(
        default=False,
        description="Unilateral feito trocando de lado a cada repetição.",
    )
    unit: Unit = Field(description="Unidade da faixa: repetições ou segundos.")
    equipment: tuple[Equipment, ...] = Field(
        description="Equipamentos necessários, todos; vazio = só o peso do corpo."
    )
    implement: Implement | None = Field(
        default=None,
        description="O implemento do peso livre (o que o kg quer dizer); nenhum em máquina, polia "
        "e peso do corpo.",
    )
    level: Level = Field(description="Nível técnico mínimo.")
    loaded_regions: tuple[BodyRegion, ...] = Field(
        description="Regiões que o exercício carrega; restrição ou dor numa delas o tira do plano."
    )
    mobility_region: MobilityRegion | None = Field(
        default=None,
        description="Região do preparo que o exercício trabalha; todo exercício de mobilidade diz.",
    )
    allowed_methods: tuple[ProgressionMethod, ...] = Field(
        min_length=1, description="Métodos de progressão que o planejador pode escolher."
    )
    suggested_method: ProgressionMethod = Field(description="Método sugerido; um dos permitidos.")
    can_be_main_lift: bool = Field(description="Se pode ser «básico» do bloco de força.")
    planner: bool = Field(
        default=True,
        description="Se está no catálogo do planejador; «falso» é o exercício retirado, que o "
        "plano em vigor ainda pode usar e o Coach segue lendo, mas o planejador não escolhe.",
    )

    @field_validator("equipment", "loaded_regions", "allowed_methods")
    @classmethod
    def _no_repeated_values(
        cls, values: tuple[object, ...], info: ValidationInfo
    ) -> tuple[object, ...]:
        if len(set(values)) != len(values):
            raise ValueError(f"valor repetido em «{info.field_name}»")
        return values

    @field_validator("alternating")
    @classmethod
    def _alternating_only_unilateral(
        cls, alternating: bool, info: ValidationInfo
    ) -> bool:
        laterality = info.data.get("laterality")
        if alternating and laterality is not None and laterality != Laterality.UNILATERAL:
            raise ValueError("só exercício unilateral pode ser marcado como alternado")
        return alternating

    @field_validator("suggested_method")
    @classmethod
    def _suggested_in_allowed(
        cls, method: ProgressionMethod, info: ValidationInfo
    ) -> ProgressionMethod:
        allowed = info.data.get("allowed_methods")
        if allowed is not None and method not in allowed:
            raise ValueError(f"o método sugerido «{method}» não está entre os permitidos")
        return method
