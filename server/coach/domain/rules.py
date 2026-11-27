"""Limites padrão do motor de treinamento (SPEC-001 § Regras; spec § Motor de treinamento).

``BalanceThresholds`` traz as regras de equilíbrio da semana; ``PlanLimits``, os limites de
estrutura da sessão e a leitura da duração estimada (P-10). Os valores padrão são os da spec. O
perfil sobrescreve campo a campo com ``overridden``; o validador (T-019) lê daqui e não fixa número
no código.
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coach.domain.plan import PROGRESSION_WEEKS_MAX, PROGRESSION_WEEKS_MIN


class BodyEmphasis(StrEnum):
    """Ênfase do corpo no plano (T-189): que lado ganha mais volume por volta.

    Valores PT-BR estáveis, como o resto do vocabulário, porque são o vocabulário do
    perfil: o campo ``enfase`` escolhe. «pernas» e «tronco» acendem a regra
    ``regra.enfase`` no validador; «equilibrado» (o padrão) não.
    """

    LEGS = "pernas"
    BALANCED = "equilibrado"
    TRUNK = "tronco"


class _Overridable(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    def overridden(self, overrides: Mapping[str, object] | None) -> Self:
        """Uma cópia com os campos de ``overrides`` trocados e o resto mantido, validada de novo."""
        if not overrides:
            return self
        return type(self).model_validate({**self.model_dump(), **overrides})


class BalanceThresholds(_Overridable):
    """Regras de equilíbrio da semana (spec § Regras de equilíbrio do plano)."""

    min_pull_to_push_ratio: float = Field(
        default=1.0,
        gt=0,
        description="Séries de puxar ≥ esta razão × séries de empurrar, por semana "
        "(horizontal + vertical).",
    )
    max_knee_hip_imbalance: float = Field(
        default=0.20,
        ge=0,
        le=1,
        description="(maior − menor) ÷ maior entre séries de dominante de joelho e de quadril, "
        "por semana.",
    )
    block_knee_hip_imbalance: float = Field(
        default=0.28,
        ge=0,
        le=1,
        description="Diferença de joelho × quadril que reprova o plano; entre a meta "
        "(max_knee_hip_imbalance) e isto, a regra só avisa (T-084).",
    )
    min_unilateral_leg_share: float = Field(
        default=1 / 3,
        ge=0,
        le=1,
        description="Fração mínima de séries unilaterais nas séries de pernas (joelho + quadril).",
    )
    min_leg_days_per_week: int = Field(
        default=2,
        ge=0,
        description="Dias de treino por semana com ao menos uma série de pernas (joelho ou "
        "quadril) fora do preparo, mínimo; semana com menos dias de treino que isso pede "
        "pernas em todos os dias.",
    )
    carry_or_anti_rotation_every_session: bool = Field(
        default=True,
        description="Anti-rotação em toda sessão (o catálogo do planejador não tem carregar).",
    )
    balance_and_mobility_in_prep: bool = Field(
        default=True, description="Equilíbrio e mobilidade em toda sessão, no bloco de preparo."
    )
    forbid_same_strength_pattern_on_consecutive_days: bool = Field(
        default=True,
        description="Proíbe o mesmo padrão no bloco de força em treinos seguidos na sequência, "
        "contando o último e o primeiro como seguidos (o nome do campo vem de quando eram dias).",
    )
    legs_count_as_one_strength_pattern: bool = Field(
        default=True,
        description="Na regra de treinos seguidos, dominante de joelho e dominante de quadril no "
        "bloco de força contam como um grupo só, «pernas»: agachamento num treino e terra no "
        "seguinte também são proibidos. Falso volta a comparar padrão com padrão.",
    )
    min_emphasis_ratio: float = Field(
        default=1.2,
        gt=0,
        allow_inf_nan=False,
        description="Com a ênfase do perfil («pernas» ou «tronco»), as séries do lado da ênfase "
        "≥ este múltiplo das séries do outro lado, por volta (T-189); com «equilibrado», a "
        "regra não se aplica.",
    )

    @model_validator(mode="after")
    def _block_is_not_below_the_target(self) -> Self:
        if self.block_knee_hip_imbalance < self.max_knee_hip_imbalance:
            raise ValueError(
                "«block_knee_hip_imbalance» "
                f"({self.block_knee_hip_imbalance:g}) não pode ser menor que "
                f"«max_knee_hip_imbalance» ({self.max_knee_hip_imbalance:g}): a faixa de aviso "
                "entre a meta e o bloqueio seria negativa"
            )
        return self


class PlanLimits(_Overridable):
    """Limites de estrutura do plano e parâmetros da duração estimada (spec § Mesociclo)."""

    progression_weeks_min: int = Field(
        default=4,
        ge=PROGRESSION_WEEKS_MIN,
        le=PROGRESSION_WEEKS_MAX,
        description="Semanas de progressão, mínimo; só estreita os 4–6 do schema.",
    )
    progression_weeks_max: int = Field(
        default=6,
        ge=PROGRESSION_WEEKS_MIN,
        le=PROGRESSION_WEEKS_MAX,
        description="Semanas de progressão, máximo; só estreita os 4–6 do schema.",
    )
    strength_main_lifts_min: int = Field(default=1, ge=0, description="Básicos por sessão, mínimo.")
    strength_main_lifts_max: int = Field(default=2, ge=0, description="Básicos por sessão, máximo.")
    strength_sets_min: int = Field(default=3, ge=1)
    strength_sets_max: int = Field(default=5, ge=1)
    strength_reps_min: int = Field(default=3, ge=1)
    strength_reps_max: int = Field(default=6, ge=1)
    strength_rir_min: int = Field(default=2, ge=0)
    strength_rir_max: int = Field(default=3, ge=0)
    unilateral_reps_min: int = Field(default=6, ge=1, description="Repetições por lado, mínimo.")
    unilateral_reps_max: int = Field(default=12, ge=1, description="Repetições por lado, máximo.")
    # As medidas da estimativa são do arquiteto, 24/11/2026 (T-173), com o ``coach duracao
    # medir`` sobre 5 treinos de 16 a 23/11: o preparo durou de 17,6 a 30,3 min (mediana de
    # 23,25 em 5 exercícios: 4,65 min ≈ 280 s por exercício) e cada série fora do preparo
    # passou do previsto em 56,5 s na mediana — arrumar a carga, marcar a série, descanso
    # que passa. Desde a volta 2 do T-173, o preparo vale por exercício: a curta leva o
    # preparo inteiro e 14 min fixos deixariam só 11 min para a força nela.
    prep_seconds_per_exercise: int = Field(
        default=280,
        ge=0,
        description="Segundos que cada exercício de preparo da versão soma na estimativa "
        "(medida de 24/11/2026: mediana de 23,25 min em 5 exercícios — 4,65 min ≈ 280 s).",
    )
    prep_exercises_min: int = Field(
        default=2,
        ge=0,
        description="Exercícios no preparo do dia, mínimo (convenção do projeto, RAMP: Jeffreys "
        "2007; spec, revisão 45).",
    )
    prep_exercises_max: int = Field(
        default=3, ge=0, description="Exercícios no preparo do dia, máximo."
    )
    prep_max_workouts_per_exercise: int = Field(
        default=2,
        ge=1,
        description="Em quantos treinos da volta o mesmo exercício de preparo pode entrar, no "
        "máximo (convenção do projeto, para o preparo variar ao longo da volta).",
    )
    seconds_per_rep: int = Field(
        default=4, ge=1, description="Segundos por repetição na estimativa."
    )
    transition_seconds: int = Field(
        default=60, ge=0, description="Segundos de transição por exercício na estimativa."
    )
    set_overhead_seconds: int = Field(
        default=60,
        ge=0,
        description="Segundos que cada série fora do preparo soma além do trabalho e do "
        "descanso: arrumar a carga, marcar a série, descanso que passa (medida de "
        "24/11/2026: excedente mediano de 56,5 s por série).",
    )
    short_version_minutes_max: int = Field(
        default=25,
        ge=0,
        description="Teto de minutos da versão curta da sessão (RF-17).",
    )
    medium_version_minutes_max: int = Field(
        default=40,
        ge=0,
        description="Teto de minutos da versão média da sessão (RF-17).",
    )
    duration_tolerance: float = Field(
        default=0.05,
        ge=0,
        le=0.5,
        description="Fração do teto que a duração estimada pode passar sem reprovar: acima do "
        "teto e até teto × (1 + isto) sai aviso, não reprovação (T-084).",
    )

    @model_validator(mode="after")
    def _each_min_is_at_most_its_max(self) -> Self:
        values = self.model_dump()
        for name, low in values.items():
            if not name.endswith("_min"):
                continue
            high_name = name.removesuffix("_min") + "_max"
            if low > values[high_name]:
                high = values[high_name]
                raise ValueError(f"«{name}» ({low}) é maior que «{high_name}» ({high})")
        return self
