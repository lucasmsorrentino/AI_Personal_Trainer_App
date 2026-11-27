"""O plano do mesociclo: ``MesocyclePlan`` → ``DayPlan`` → ``ExercisePrescription`` (SPEC-001 §
Contrato).

É a saída estruturada do planejador (spec § Camada de IA › Saída estruturada) e a entrada do
validador, do mapeamento para o wger e do app. O formato segue o modo estrito do GLM-5.3 (spike
T-010): todo campo é obrigatório, nenhum objeto aceita campo extra e as faixas são dois inteiros
planos com limites explícitos.

Os limites daqui são os do **schema**: o que não faz sentido em plano nenhum. As regras do motor
(força com 3–5 séries, puxar ≥ empurrar...) ficam em ``coach.domain.rules`` e são checadas pelo
validador (T-019).

Na F1 o plano sai **sem carga em kg** (P-08): o atleta escolhe a carga pelo RIR alvo. A volta de
recalibração não vem do LLM; é derivada (``recalibration_week``, ``recalibration_sets``).

Desde a revisão 45 da spec (T-171), o plano é uma **sequência de treinos** (Treino A, B, …), sem
dia da semana: cada ``DayPlan`` tem a ``position`` na sequência, e a volta (uma passada pela
sequência) substitui a semana como unidade de progressão. O plano antigo guardado, com
``weekday``, ainda carrega para leitura.
"""

import math
from importlib import resources
from typing import Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema

from coach.domain.vocab import (
    Block,
    Laterality,
    MovementPattern,
    ProgressionMethod,
    Side,
    Unit,
    Weekday,
    WorkoutVersion,
)

PROGRESSION_WEEKS_MIN = 4
PROGRESSION_WEEKS_MAX = 6
RECALIBRATION_WEEKS = 1
SETS_MAX = 6
REPETITIONS_MAX = 30
SECONDS_MAX = 120
RIR_MAX = 5
REST_SECONDS_MAX = 300
EXERCISES_PER_DAY_MAX = 15
NOTES_MAX_LENGTH = 200
RATIONALE_MAX_LENGTH = 1500
ALTERNATIVES_MAX = 2
WORKOUTS_MAX = 7
"""Treinos na sequência, no máximo: do Treino A ao Treino G."""

SupersetGroup = Literal["", "A", "B", "C", "D"]
"""Grupo de superset: exercícios do dia com a mesma letra, lado a lado; vazio = sem superset."""

EXAMPLE_RESOURCE = "examples/valid_3x_full_body.json"

_MODEL_CONFIG = ConfigDict(extra="forbid", frozen=True)


def _every_field_required(schema: dict[str, Any]) -> None:
    """No schema publicado para a IA todo campo é obrigatório e sem padrão (modo estrito).

    O modelo mantém os padrões de ``version`` e ``alternatives`` para que planos antigos continuem
    válidos; a IA, que lê o schema, sempre os preenche.
    """
    properties: dict[str, dict[str, Any]] = schema["properties"]
    for prop in properties.values():
        prop.pop("default", None)
    schema["required"] = list(properties)


def recalibration_sets(sets: int) -> int:
    """Séries na semana de recalibração: metade, arredondada para cima, no mínimo 1 (P-08)."""
    return max(1, math.ceil(sets / 2))


class ExercisePrescription(BaseModel):
    """Um exercício do dia, com a prescrição de toda semana de progressão. Sem carga em kg."""

    model_config = ConfigDict(**_MODEL_CONFIG, json_schema_extra=_every_field_required)

    exercise_id: UUID = Field(description="UUID do exercício no catálogo (a mesma do wger).")
    block: Block = Field(description="Bloco da sessão em que o exercício entra.")
    pattern: MovementPattern = Field(description="Padrão de movimento; igual ao do catálogo.")
    laterality: Laterality = Field(description="Lateralidade; igual à do catálogo.")
    starting_side: Side = Field(
        description="Lado que começa: unilateral começa pelo mais fraco («esquerdo» ou «direito»); "
        "bilateral usa «ambos».",
    )
    method: ProgressionMethod = Field(
        description="Método de progressão, entre os permitidos no catálogo."
    )
    unit: Unit = Field(description="Unidade da faixa: repetições ou segundos; igual à do catálogo.")
    sets: int = Field(ge=1, le=SETS_MAX, description="Séries de trabalho por sessão.")
    range_min: int = Field(
        ge=1,
        le=SECONDS_MAX,
        description="Piso da faixa, por série e por lado: repetições (até 30) ou segundos "
        "(até 120).",
    )
    range_max: int = Field(
        ge=1,
        le=SECONDS_MAX,
        description="Teto da faixa, por série e por lado; maior ou igual ao piso. Repetições "
        "até 30.",
    )
    target_rir: int = Field(
        ge=0,
        le=RIR_MAX,
        description="Esforço alvo em repetições na reserva (RIR) ao fim de cada série.",
    )
    rest_seconds: int = Field(
        ge=0, le=REST_SECONDS_MAX, description="Descanso entre séries, em segundos."
    )
    superset_group: SupersetGroup = Field(
        description="Letra do superset (exercícios lado a lado com a mesma letra); vazio sem "
        "superset.",
    )
    notes: str = Field(
        max_length=NOTES_MAX_LENGTH,
        description="Observação curta em PT-BR para o atleta, sem nenhum número: séries, "
        "repetições, lados e descanso já saem da prescrição; vazio quando não houver.",
    )
    version: WorkoutVersion = Field(
        default=WorkoutVersion.FULL,
        description="Versão do treino a partir da qual o exercício entra: «curta» (por padrão "
        "até 25 min), «media» (até 40 min) ou «completa». A curta traz só os «curta»; a média, "
        "os «curta» e «media»; a completa, todos. Os exercícios do dia vêm em ordem de "
        "prioridade, de modo que a curta é um começo da completa.",
    )
    alternatives: tuple[UUID, ...] = Field(
        default=(),
        max_length=ALTERNATIVES_MAX,
        description="Alternativas para máquina ocupada: até 2 UUIDs do catálogo, do mesmo padrão "
        "de movimento e com equipamento disponível. Quando o exercício usa barra, polia, rack "
        "ou banco, ao menos 1 alternativa é obrigatória e com outro equipamento; os demais "
        "exercícios podem vir sem. Sem repetir e sem o próprio exercício. "
        "Seguem a prescrição do principal: mesmas séries, mesma faixa (unidade igual, em "
        "repetições ou segundos) e mesmo esforço; a progressão de carga é só do principal e o "
        "método de progressão da alternativa não é conferido.",
    )

    @field_validator("starting_side")
    @classmethod
    def _side_matches_laterality(cls, side: Side, info: ValidationInfo) -> Side:
        laterality = info.data.get("laterality")
        if laterality == Laterality.UNILATERAL and side == Side.BOTH:
            raise ValueError("exercício unilateral começa por um lado: «esquerdo» ou «direito»")
        if laterality == Laterality.BILATERAL and side != Side.BOTH:
            raise ValueError("exercício bilateral usa o lado «ambos»")
        return side

    @field_validator("range_max")
    @classmethod
    def _range_is_ordered_and_fits_the_unit(cls, value: int, info: ValidationInfo) -> int:
        range_min = info.data.get("range_min")
        if range_min is not None and value < range_min:
            raise ValueError(f"o teto da faixa ({value}) é menor que o piso ({range_min})")
        if info.data.get("unit") == Unit.REPETITIONS and value > REPETITIONS_MAX:
            raise ValueError(
                f"faixa de repetições vai até {REPETITIONS_MAX}; use segundos se for tempo"
            )
        return value

    @field_validator("alternatives")
    @classmethod
    def _alternatives_are_distinct_and_other_exercises(
        cls, alternatives: tuple[UUID, ...], info: ValidationInfo
    ) -> tuple[UUID, ...]:
        if len(set(alternatives)) != len(alternatives):
            raise ValueError("alternativa repetida")
        if info.data.get("exercise_id") in alternatives:
            raise ValueError("a alternativa não pode ser o próprio exercício")
        return alternatives

    @property
    def recalibration_sets(self) -> int:
        """Séries deste exercício na semana de recalibração."""
        return recalibration_sets(self.sets)


POSITION_MISSING = 0
"""Marca do treino que não trouxe ``position`` nem dia da semana: o validador o recusa."""


def _position_of_old_workout(data: dict[str, Any]) -> int:
    """A posição do treino antigo, que só tem o dia da semana: a do dia na semana.

    Segunda é 1, quarta 3, domingo 7: a ordem dos dias se conserva. Dentro do plano, a ordem dos
    dias vira a sequência 1, 2, 3, … (``MesocyclePlan``). Sem dia da semana, a marca de que falta
    a posição.
    """
    weekday = data.get("weekday")
    return weekday.iso if isinstance(weekday, Weekday) else POSITION_MISSING


class DayPlan(BaseModel):
    """Um treino da sequência (Treino A, B, …): o próximo é o seguinte ao último feito, no dia em
    que a pessoa puder treinar, e depois do último vem o primeiro, numa volta nova."""

    # ``weekday`` é só do plano antigo guardado no schema ``coach``, de antes da revisão 45 da
    # spec: ele ainda carrega para leitura, sem ``position``. Solto, o treino antigo fica na
    # posição do dia da semana (segunda 1, … domingo 7), que conserva a ordem dos dias; dentro do
    # plano, a ordem dos dias vira a sequência 1, 2, 3, … O schema que a IA preenche não tem
    # ``weekday`` e exige ``position``.
    model_config = ConfigDict(**_MODEL_CONFIG, json_schema_extra=_every_field_required)

    weekday: SkipJsonSchema[Weekday | None] = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Só do plano antigo guardado: o dia da semana da sessão.",
    )
    position: int = Field(
        default_factory=_position_of_old_workout,
        ge=1,
        le=WORKOUTS_MAX,
        description="Posição do treino na sequência: 1 é o Treino A, 2 o Treino B, e assim por "
        "diante. Posições únicas e seguidas, a partir de 1.",
    )
    exercises: tuple[ExercisePrescription, ...] = Field(
        min_length=1,
        max_length=EXERCISES_PER_DAY_MAX,
        description="Exercícios na ordem de execução, por bloco: preparo, força, unilateral e "
        "estabilidade, prevenção.",
    )

    @model_validator(mode="after")
    def _position_or_old_weekday(self) -> "DayPlan":
        if self.position == POSITION_MISSING:
            raise ValueError("falta a posição do treino na sequência (position)")
        return self

    @field_validator("exercises")
    @classmethod
    def _supersets_are_contiguous_pairs_or_more(
        cls, exercises: tuple[ExercisePrescription, ...]
    ) -> tuple[ExercisePrescription, ...]:
        positions: dict[str, list[int]] = {}
        for index, exercise in enumerate(exercises):
            if exercise.superset_group:
                positions.setdefault(exercise.superset_group, []).append(index)
        for group, indexes in positions.items():
            if len(indexes) < 2:
                raise ValueError(f"o superset «{group}» precisa de ao menos dois exercícios")
            if indexes != list(range(indexes[0], indexes[0] + len(indexes))):
                raise ValueError(f"os exercícios do superset «{group}» precisam estar lado a lado")
        return exercises

    @property
    def label(self) -> str:
        """O nome do treino na sequência: «Treino A», «Treino B», …"""
        return workout_label(self.position)


class MesocyclePlan(BaseModel):
    """Mesociclo de 4 a 6 voltas de progressão; a recalibração é derivada, não vem do LLM.

    Uma volta é uma passada pela sequência de treinos, do primeiro ao último (spec § Estrutura do
    mesociclo). Os campos com «weeks» no nome são de antes da revisão 45 e contam voltas.
    """

    model_config = _MODEL_CONFIG

    progression_weeks: int = Field(
        ge=PROGRESSION_WEEKS_MIN,
        le=PROGRESSION_WEEKS_MAX,
        description="Voltas de progressão (4 a 6): uma volta é uma passada pela sequência, do "
        "primeiro treino ao último. A volta de recalibração vem depois e não entra aqui.",
    )
    days: tuple[DayPlan, ...] = Field(
        min_length=1,
        max_length=WORKOUTS_MAX,
        description="Os treinos da sequência, na ordem: Treino A (posição 1), Treino B (posição "
        "2), … Depois do último vem o primeiro, numa volta nova. Sem dia da semana e sem dia de "
        "descanso.",
    )
    rationale: str = Field(
        min_length=1,
        max_length=RATIONALE_MAX_LENGTH,
        description="Justificativa do plano em PT-BR, para o atleta: escolhas e equilíbrio "
        "da volta.",
    )

    @field_validator("days")
    @classmethod
    def _positions_are_unique_and_in_a_row(cls, days: tuple[DayPlan, ...]) -> tuple[DayPlan, ...]:
        if all(day.weekday is not None for day in days):
            return _old_plan_in_weekday_order(days)
        positions = [day.position for day in days]
        repeated = sorted({p for p in positions if positions.count(p) > 1})
        if repeated:
            raise ValueError(
                "posição repetida na sequência: "
                + ", ".join(f"{p} ({workout_label(p)})" for p in repeated)
            )
        if sorted(positions) != list(range(1, len(days) + 1)):
            raise ValueError(
                f"as posições dos treinos precisam ser seguidas, de 1 a {len(days)}; vieram "
                + ", ".join(str(p) for p in sorted(positions))
            )
        return tuple(sorted(days, key=lambda day: day.position))

    @property
    def recalibration_week(self) -> int:
        """Número da volta de recalibração (a última do mesociclo)."""
        return self.progression_weeks + RECALIBRATION_WEEKS

    @property
    def total_weeks(self) -> int:
        """Voltas do mesociclo: progressão + recalibração."""
        return self.progression_weeks + RECALIBRATION_WEEKS


def workout_label(position: int) -> str:
    """«Treino A» para a posição 1, «Treino B» para a 2, …"""
    return f"Treino {chr(ord('A') + position - 1)}"


def _old_plan_in_weekday_order(days: tuple[DayPlan, ...]) -> tuple[DayPlan, ...]:
    """O plano antigo vira sequência na ordem dos dias da semana: segunda antes de quarta."""
    weekdays = [day.weekday for day in days if day.weekday is not None]
    repeated = sorted({d for d in weekdays if weekdays.count(d) > 1}, key=lambda d: d.iso)
    if repeated:
        raise ValueError(f"dia repetido no plano: {', '.join(repeated)}")
    ordered = sorted(days, key=lambda day: day.weekday.iso if day.weekday is not None else 0)
    return tuple(
        day.model_copy(update={"position": position}) for position, day in enumerate(ordered, 1)
    )


def exercises_for_version(
    day: DayPlan, version: WorkoutVersion
) -> tuple[ExercisePrescription, ...]:
    """Os exercícios do dia que entram na ``version``, na ordem do dia (RF-17).

    A curta traz os ``curta``; a média, os ``curta`` e ``media``; a completa, todos.
    """
    return tuple(ex for ex in day.exercises if ex.version.order <= version.order)


def estimated_calendar_weeks(plan: MesocyclePlan, workouts_per_week: int) -> int:
    """Semanas de calendário que as voltas do mesociclo levam no ritmo esperado.

    Todos os treinos de todas as voltas no ritmo de ``workouts_per_week``, arredondado para cima:
    6 voltas de 3 treinos a 5 por semana são 18 treinos, 3,6 → 4 semanas. É só estimativa: o
    próximo treino é o seguinte ao último feito, no dia em que a pessoa puder treinar.
    """
    if workouts_per_week < 1:
        raise ValueError(f"treinos por semana precisa ser ao menos 1; veio {workouts_per_week}")
    return math.ceil(plan.total_weeks * len(plan.days) / workouts_per_week)


def example_plan() -> MesocyclePlan:
    """O exemplo do prompt: 3 treinos em sequência, 5 voltas, cumpre toda regra da spec."""
    text = resources.files("coach.domain").joinpath(EXAMPLE_RESOURCE).read_text(encoding="utf-8")
    return MesocyclePlan.model_validate_json(text)
