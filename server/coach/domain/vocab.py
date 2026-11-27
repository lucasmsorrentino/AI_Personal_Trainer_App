"""Vocabulário de domínio do Coach (SPEC-001 § Vocabulário).

Os identificadores são em inglês; os valores são PT-BR estáveis, em ``snake_case`` ASCII, porque
são o vocabulário do prompt, do catálogo YAML, do perfil e do glossário. Mudar um valor quebra
planos e catálogos gravados: só se acrescenta valor, nunca se renomeia.
"""

from enum import StrEnum


class MovementPattern(StrEnum):
    """Padrão de movimento do exercício. O motor equilibra o plano por padrão, não por músculo."""

    KNEE_DOMINANT = "dominante_de_joelho"
    HIP_DOMINANT = "dominante_de_quadril"
    HORIZONTAL_PUSH = "empurrar_horizontal"
    VERTICAL_PUSH = "empurrar_vertical"
    HORIZONTAL_PULL = "puxar_horizontal"
    VERTICAL_PULL = "puxar_vertical"
    CARRY = "carregar"
    ANTI_ROTATION = "anti_rotacao"
    BALANCE = "equilibrio"
    MOBILITY = "mobilidade"
    ROTATOR_CUFF = "manguito"
    GLUTEUS_MEDIUS = "gluteo_medio"
    CALF_TIBIAL = "panturrilha_tibial"
    CORE = "core"


PUSH_PATTERNS = frozenset({MovementPattern.HORIZONTAL_PUSH, MovementPattern.VERTICAL_PUSH})
"""Empurrar: horizontal + vertical (regra puxar ≥ empurrar)."""

PULL_PATTERNS = frozenset({MovementPattern.HORIZONTAL_PULL, MovementPattern.VERTICAL_PULL})
"""Puxar: horizontal + vertical (regra puxar ≥ empurrar)."""

LEG_PATTERNS = frozenset({MovementPattern.KNEE_DOMINANT, MovementPattern.HIP_DOMINANT})
"""Pernas: dominante de joelho + de quadril; panturrilha e tibial ficam de fora (P-10)."""

PREVENTION_PATTERNS = frozenset(
    {
        MovementPattern.ROTATOR_CUFF,
        MovementPattern.GLUTEUS_MEDIUS,
        MovementPattern.CALF_TIBIAL,
        MovementPattern.CORE,
    }
)
"""Padrões do bloco de prevenção: manguito, glúteo médio, panturrilha e tibial, core."""


class Block(StrEnum):
    """Bloco da sessão-modelo, na ordem em que acontece."""

    PREP = "preparo"
    STRENGTH = "forca"
    UNILATERAL_STABILITY = "unilateral_estabilidade"
    PREVENTION = "prevencao"

    @property
    def order(self) -> int:
        """Posição do bloco na sessão (0 = preparo)."""
        return BLOCK_ORDER.index(self)


BLOCK_ORDER: tuple[Block, ...] = tuple(Block)
"""Ordem da sessão: preparo → força → unilateral e estabilidade → prevenção."""


class WorkoutVersion(StrEnum):
    """Versão do treino (RF-17): a partir de qual versão o exercício entra na sessão.

    A curta traz só os exercícios ``curta``; a média, os ``curta`` e ``media``; a completa, todos.
    """

    SHORT = "curta"
    MEDIUM = "media"
    FULL = "completa"

    @property
    def order(self) -> int:
        """Posição da versão, da mais curta para a mais longa (0 = curta)."""
        return WORKOUT_VERSION_ORDER.index(self)


WORKOUT_VERSION_ORDER: tuple[WorkoutVersion, ...] = tuple(WorkoutVersion)
"""Ordem das versões: curta → média → completa; cada uma contém as anteriores."""


class Laterality(StrEnum):
    """Lateralidade: bilateral (os dois lados juntos) ou unilateral (um lado por vez)."""

    BILATERAL = "bilateral"
    UNILATERAL = "unilateral"


class Side(StrEnum):
    """Lado que começa. Unilateral começa pelo lado mais fraco; bilateral usa «ambos»."""

    LEFT = "esquerdo"
    RIGHT = "direito"
    BOTH = "ambos"


class ProgressionMethod(StrEnum):
    """Método de progressão (spec § Progressão): a IA escolhe, o código executa."""

    LOAD_BY_EFFORT = "carga_por_esforco"
    DOUBLE_PROGRESSION = "dupla_progressao"
    DIFFICULTY = "por_dificuldade"
    TIME = "por_tempo"
    RANGE_OF_MOTION = "por_amplitude"


class Unit(StrEnum):
    """Unidade da faixa prescrita: repetições ou segundos (isometria, equilíbrio, carregamento)."""

    REPETITIONS = "repeticoes"
    SECONDS = "segundos"


class Equipment(StrEnum):
    """Equipamento. Exercício sem equipamento (só o corpo) traz a lista vazia."""

    BARBELL = "barra"
    PLATES = "anilhas"
    RACK = "rack"
    BENCH = "banco"
    DUMBBELLS = "halteres"
    KETTLEBELL = "kettlebell"
    PULL_UP_BAR = "barra_fixa"
    DIP_BARS = "paralelas"
    RESISTANCE_BAND = "elastico"
    CABLE = "polia"
    BOX = "caixa"
    SUSPENSION_TRAINER = "fita_de_suspensao"


class Implement(StrEnum):
    """O implemento do peso livre: o que carrega a carga e o que o número do kg quer dizer (RF-03).

    Os valores são os da SPEC-004 e do catálogo, com espaço (não seguem o ``snake_case`` do resto do
    vocabulário), porque são também o texto que o mapeador grava nas notas do plano no wger.
    Halter e kettlebell: o kg é o de cada um. Barra: o kg é o total, contando a barra.
    """

    BARBELL = "barra"
    ONE_DUMBBELL = "1 halter"
    TWO_DUMBBELLS = "2 halteres"
    KETTLEBELL = "kettlebell"


class BodyRegion(StrEnum):
    """Região do corpo: restrição do perfil, dor relatada e região que o exercício carrega."""

    NECK = "pescoco"
    SHOULDER = "ombro"
    ELBOW = "cotovelo"
    WRIST_HAND = "punho_mao"
    THORACIC_SPINE = "coluna_toracica"
    LOWER_BACK = "coluna_lombar"
    HIP = "quadril"
    KNEE = "joelho"
    ANKLE_FOOT = "tornozelo_pe"


class MobilityRegion(StrEnum):
    """Região que um exercício de preparo trabalha (spec § Regras de equilíbrio, preparo do dia).

    Não é a ``BodyRegion`` das restrições: o preparo se escolhe pelo que o treino do dia usa
    (tornozelo, quadril, coluna torácica, ombro e escápula, posterior de coxa), e o ombro e a
    escápula são uma região só.
    """

    ANKLE = "tornozelo"
    HIP = "quadril"
    THORACIC_SPINE = "coluna_toracica"
    SHOULDER_SCAPULA = "ombro_escapula"
    HAMSTRING = "posterior_de_coxa"


class Level(StrEnum):
    """Nível técnico do exercício (catálogo) ou experiência do atleta (perfil)."""

    BEGINNER = "iniciante"
    INTERMEDIATE = "intermediario"
    ADVANCED = "avancado"


class Weekday(StrEnum):
    """Dia da semana, de segunda (ISO 1) a domingo (ISO 7)."""

    MONDAY = "segunda"
    TUESDAY = "terca"
    WEDNESDAY = "quarta"
    THURSDAY = "quinta"
    FRIDAY = "sexta"
    SATURDAY = "sabado"
    SUNDAY = "domingo"

    @property
    def iso(self) -> int:
        """Número ISO 8601 do dia: segunda = 1, domingo = 7."""
        return list(Weekday).index(self) + 1

    @classmethod
    def from_iso(cls, number: int) -> "Weekday":
        """O dia da semana do número ISO (1–7)."""
        if not 1 <= number <= 7:
            raise ValueError(f"dia ISO fora de 1–7: {number}")
        return list(cls)[number - 1]
