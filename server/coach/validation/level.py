"""Regra do nível do exercício (RF-18, spec § Regras de equilíbrio, revisão 45).

Fora do preparo, nenhum exercício do plano fica abaixo da ``experiencia`` do perfil. O preparo
fica de fora porque é onde o aluno faz o repertório fácil de mobilidade e ativação; a regra vale
para força, unilateral e estabilidade, core e anti-rotação. Ficam de fora também os padrões de
saúde articular da prevenção (manguito, glúteo médio, panturrilha e tibial): no catálogo eles são
todos iniciantes por natureza, sem progressão de nível.
"""

from coach.catalog.loader import Catalog
from coach.domain.plan import MesocyclePlan
from coach.domain.violations import Violation
from coach.domain.vocab import Block, Level, MovementPattern

BELOW_ATHLETE_LEVEL = "regra.nivel_do_exercicio"

ARTICULAR_PREVENTION = frozenset(
    {
        MovementPattern.ROTATOR_CUFF,
        MovementPattern.GLUTEUS_MEDIUS,
        MovementPattern.CALF_TIBIAL,
    }
)
"""Prevenção da saúde articular: não tem progressão de nível, então a regra não a olha."""

_RANK = {Level.BEGINNER: 0, Level.INTERMEDIATE: 1, Level.ADVANCED: 2}
_LABEL = {
    Level.BEGINNER: "iniciante",
    Level.INTERMEDIATE: "intermediário",
    Level.ADVANCED: "avançado",
}


def check(plan: MesocyclePlan, catalog: Catalog, experience: Level | None) -> list[Violation]:
    """Uma ``Violation`` por exercício fora do preparo com ``level`` abaixo de ``experience``.

    A prevenção articular (``ARTICULAR_PREVENTION``) não entra na conta.

    Perfil sem ``experiencia`` não tem a regra. Exercício que não está no catálogo fica para a
    camada do catálogo, que já o reprova.
    """
    if experience is None:
        return []
    violations: list[Violation] = []
    for day_index, day in enumerate(plan.days):
        for exercise_index, exercise in enumerate(day.exercises):
            if exercise.block == Block.PREP:
                continue
            try:
                entry = catalog.get(exercise.exercise_id)
            except KeyError:
                continue
            if entry.pattern in ARTICULAR_PREVENTION:
                continue
            if _RANK[entry.level] < _RANK[experience]:
                violations.append(
                    Violation(
                        code=BELOW_ATHLETE_LEVEL,
                        path=f"days[{day_index}].exercises[{exercise_index}]",
                        message=(
                            f"«{entry.name}» é de nível {_LABEL[entry.level]} e o aluno é "
                            f"{_LABEL[experience]}: só o preparo aceita exercício mais fácil "
                            f"que o nível do aluno; fora dele, troque por um exercício de "
                            f"nível {_LABEL[experience]} ou acima"
                        ),
                    )
                )
    return violations
