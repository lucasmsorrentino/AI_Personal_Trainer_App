r"""``coach plano mostrar`` (T-026): o plano em Markdown, em linguagem simples.

A justificativa, as voltas de progressão com cada treino da sequência por bloco
(exercício, séries, faixa, RIR e descanso) e a volta de recalibração. Os nomes
dos exercícios vêm do catálogo; os termos seguem o glossário da spec, porque o
Lucas não domina a terminologia de treino (P-10). Na F1 as configs são iguais
nas voltas de progressão, então elas entram numa seção só; a recalibração
muda só as séries e vem separada.

T-171 (spec rev. 45): o plano é uma sequência de treinos, sem dia da semana.
Cada treino se chama «Treino A», «Treino B», …, e a abertura traz a estimativa
de calendário no ritmo dos treinos por semana do perfil guardado da versão.

T-087: depois do plano vem a seção «Avisos», calculada na hora — o plano
guardado é validado de novo com o perfil guardado daquela versão e o catálogo
carregado. ``coach plano gerar`` imprime a mesma seção (``warnings_section``)
no resumo, com os avisos da tentativa aceita. T-090: exercício citado pelo
plano guardado que saiu do catálogo vira ``<uuid> (fora do catálogo)`` na linha
da tabela e na recalibração; um plano antigo continua legível. T-092 (RF-17,
RF-18): a tabela traz a coluna «Entra na» (a versão do treino em que o
exercício entra) e a «Se estiver ocupado» (as alternativas por nome); cada dia
abre com a duração estimada das três versões, pela conta do validador
(``coach.validation.duration.estimate``), com os limites do perfil guardado da
versão quando há um legível. T-093: a linha das versões arredonda **para
cima** na primeira casa (`coach.validation.duration.format_minutes_up`), o
mesmo número que o aviso de duração da sessão, e toda célula da tabela sai
segura para o Markdown: quebra de linha vira espaço e `|` sai como `\|`.
"""

import re
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from coach.catalog.loader import Catalog
from coach.domain.plan import (
    DayPlan,
    ExercisePrescription,
    MesocyclePlan,
    estimated_calendar_weeks,
)
from coach.domain.rules import PlanLimits
from coach.domain.violations import Violation
from coach.domain.vocab import Laterality, Unit, WorkoutVersion
from coach.mapping.mapper import BLOCK_LABELS
from coach.planner.planner import validation_context
from coach.plans.store import PlanStore, PlanVersionInfo
from coach.profile.model import AthleteProfile, missing_fields
from coach.validation.duration import estimate, format_minutes_up
from coach.validation.pipeline import validate_with_warnings

WARNINGS_TITLE = "## Avisos"
"""O cabeçalho da seção de avisos, o mesmo no «gerar» e no «mostrar»."""

PROFILE_UNREADABLE = (
    "Avisos não calculados: o perfil guardado desta versão não pôde ser lido."
)

WOULD_FAIL_TODAY = (
    "Este plano não passaria na validação de hoje (o catálogo ou as regras mudaram "
    "desde a geração):"
)

_TABLE_HEADER = [
    "| Exercício | Séries | Faixa | RIR | Descanso | Entra na | Se estiver ocupado | Observação |",
    "| --- | --- | --- | --- | --- | --- | --- | --- |",
]

_VERSION_LABELS: dict[WorkoutVersion, str] = {
    WorkoutVersion.SHORT: "curta",
    WorkoutVersion.MEDIUM: "média",
    WorkoutVersion.FULL: "completa",
}
"""A versão em PT-BR para a coluna «Entra na» (RF-17), sem os colchetes da nota do app."""

_VERSIONS_LEGEND = (
    "Cada treino tem três versões, para o tempo que você tiver no dia: a curta é "
    "o começo do treino, com os exercícios marcados «curta» na coluna «Entra na»; "
    "a média soma os marcados «média»; a completa é o treino inteiro. A coluna "
    "«Se estiver ocupado» traz a troca para quando o equipamento não estiver "
    "livre, com as mesmas séries e a mesma faixa."
)


def render_markdown(
    plan: MesocyclePlan,
    catalog: Catalog,
    *,
    limits: PlanLimits | None = None,
    workouts_per_week: int | None = None,
) -> str:
    """O plano inteiro como Markdown, determinístico, sem datas.

    ``limits`` são os parâmetros da duração estimada da linha das versões
    (T-092); sem ele, os padrões de :class:`PlanLimits`. ``workouts_per_week``
    são os treinos por semana do perfil: com ele, a abertura traz a estimativa
    de calendário; sem ele, não.
    """
    limits = limits or PlanLimits()
    lines: list[str] = []
    lines.append(f"# Mesociclo — {plan.total_weeks} voltas")
    lines.append("")
    lines.append(
        f"{plan.progression_weeks} voltas de progressão e 1 de recalibração no fim, "
        f"mais leve, para o corpo recuperar. São {len(plan.days)} treinos em sequência: "
        f"{format_workouts(plan)}. O próximo treino é sempre o seguinte ao último feito, "
        "no dia em que você puder treinar; depois do último vem o primeiro, e começa "
        "uma volta nova."
    )
    lines.append("")
    if workouts_per_week is not None:
        lines.append(calendar_estimate(plan, workouts_per_week))
        lines.append("")
    lines.append("## Justificativa")
    lines.append("")
    lines.append(plan.rationale)
    lines.append("")
    lines.append(f"## Voltas de 1 a {plan.progression_weeks} — progressão")
    lines.append("")
    lines.append(
        "Os alvos são os mesmos nas voltas de progressão. A carga você escolhe pelo "
        "RIR (repetições na reserva): RIR 2 é parar a série com duas repetições que "
        "ainda dava para fazer. Quando bater o topo da faixa em todas as séries de um "
        "exercício, suba a carga no menor incremento que tiver."
    )
    lines.append("")
    lines.append(_VERSIONS_LEGEND)
    lines.append("")
    for day in plan.days:
        _append_day(day, catalog, lines, limits)
    lines.append(f"## Volta {plan.recalibration_week} — recalibração")
    lines.append("")
    lines.append(
        "Volta mais leve para o corpo recuperar: os mesmos treinos e exercícios, as "
        "mesmas faixas, com metade das séries (arredondando para cima)."
    )
    lines.append("")
    for day in plan.days:
        lines.append(f"### {day.label} na recalibração")
        lines.append("")
        for exercise in day.exercises:
            sets = exercise.recalibration_sets
            name = _name(exercise.exercise_id, catalog)
            lines.append(
                f"- {name}: {sets} série"
                + ("s" if sets != 1 else "")
                + f" (em vez de {exercise.sets})"
            )
        lines.append("")
    return "\n".join(lines)


def _name(exercise_id: UUID, catalog: Catalog) -> str:
    """O nome do exercício no catálogo; fora dele (T-090), a UUID com a marca.

    Plano guardado pode citar exercício que uma limpeza do catálogo tirou: a
    linha mostra ``<uuid> (fora do catálogo)`` e o resto do plano sai normal.
    """
    try:
        return catalog.get(exercise_id).name
    except KeyError:
        return f"{exercise_id} (fora do catálogo)"


def _append_day(
    day: DayPlan, catalog: Catalog, lines: list[str], limits: PlanLimits
) -> None:
    lines.append(f"### {day.label}")
    lines.append("")
    lines.append(_versions_line(day, limits))
    lines.append("")
    for block, label in BLOCK_LABELS.items():
        exercises = [e for e in day.exercises if e.block is block]
        if not exercises:
            continue
        lines.append(f"#### {label}")
        lines.append("")
        lines.extend(_TABLE_HEADER)
        for exercise in exercises:
            lines.append(f"| {' | '.join(_format_row(exercise, catalog))} |")
        lines.append("")


def _versions_line(day: DayPlan, limits: PlanLimits) -> str:
    """«Versões: curta 22,6 min · média 33,2 min · completa 64,3 min» (RF-17).

    A duração de cada versão é a do validador (:func:`coach.validation.duration.
    estimate`), com os limites recebidos — nunca outra conta — e arredondada
    para cima na primeira casa (:func:`coach.validation.duration.format_minutes_up`),
    o mesmo número que o aviso de duração da sessão mostra (T-093).
    """
    parts = (
        f"{_VERSION_LABELS[version]} {format_minutes_up(estimate(day, limits, version))} min"
        for version in WorkoutVersion
    )
    return "Versões: " + " · ".join(parts)


def _format_row(exercise: ExercisePrescription, catalog: Catalog) -> list[str]:
    name = _name(exercise.exercise_id, catalog)
    if exercise.superset_group:
        name += f" · superset {exercise.superset_group}"
    notes = exercise.notes if exercise.notes else "—"
    return [
        _cell(cell)
        for cell in (
            name,
            str(exercise.sets),
            _format_range(exercise, catalog),
            str(exercise.target_rir),
            _format_rest(exercise.rest_seconds),
            _VERSION_LABELS[exercise.version],
            _format_alternatives(exercise.alternatives, catalog),
            notes,
        )
    ]


def _cell(text: str) -> str:
    r"""A célula segura para a linha do Markdown (T-093): quebra de linha (`\n`,
    `\r\n` ou `\r`) vira um espaço e `|` sai escapada como `\|` — um `|` ou uma
    quebra no nome, na alternativa ou na observação não desalinha a tabela."""
    without_breaks = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return without_breaks.replace("|", "\\|")


def _format_alternatives(alternatives: Sequence[UUID], catalog: Catalog) -> str:
    """Os nomes das alternativas (RF-18) separados por «; », na ordem do plano.

    Sem alternativa, «—». Alternativa que saiu do catálogo sai como o exercício
    principal (T-090): a UUID com a marca «(fora do catálogo)».
    """
    if not alternatives:
        return "—"
    return "; ".join(_name(alternative, catalog) for alternative in alternatives)


def _format_range(exercise: ExercisePrescription, catalog: Catalog) -> str:
    """A célula «Faixa», com o lado escrito por extenso (T-131, decisão de 17/11/2026).

    Bilateral não tem nota de lado; unilateral diz «com cada lado»; a entrada do
    catálogo marcada como alternada acrescenta «trocando de lado a cada
    repetição». Exercício fora do catálogo não tem marca: vale o unilateral
    simples. O número da faixa segue por série e por lado (P-30).
    """
    unit = "segundos" if exercise.unit == Unit.SECONDS else "repetições"
    base = f"{exercise.range_min}–{exercise.range_max} {unit}"
    if exercise.laterality != Laterality.UNILATERAL:
        return base
    side = " com cada lado"
    try:
        alternating = catalog.get(exercise.exercise_id).alternating
    except KeyError:
        alternating = False
    if alternating:
        side += ", trocando de lado a cada repetição"
    return base + side


def _format_rest(seconds: int) -> str:
    return "sem pausa" if seconds == 0 else f"{seconds} s"


def format_workouts(plan: MesocyclePlan) -> str:
    """Os treinos da sequência, em PT-BR: «Treino A, Treino B e Treino C»."""
    names = [day.label for day in plan.days]
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " e " + names[-1]


def calendar_estimate(plan: MesocyclePlan, workouts_per_week: int) -> str:
    """A estimativa de calendário no ritmo do perfil: só informação, não compromisso."""
    weeks = estimated_calendar_weeks(plan, workouts_per_week)
    workouts = "treino" if workouts_per_week == 1 else "treinos"
    unit = "semana" if weeks == 1 else "semanas"
    return (
        f"No ritmo de {workouts_per_week} {workouts} por semana, as {plan.total_weeks} voltas "
        f"levam cerca de {weeks} {unit} de calendário. É só uma estimativa: o dia do treino "
        "é o dia em que você treinar."
    )


def show_version(version: PlanVersionInfo, catalog: Catalog, *, store: PlanStore) -> str:
    """A saída de ``coach plano mostrar <id>``: o plano e a seção «Avisos» de hoje.

    Os avisos são calculados na hora: o plano guardado é validado de novo com o
    perfil guardado daquela versão (``athlete_profile`` ligado por
    ``athlete_profile_id``) e o catálogo carregado. A linha das versões de cada
    dia usa os limites (``PlanLimits``) do mesmo perfil guardado, quando legível
    e completo; sem ele, os padrões de :class:`PlanLimits` (T-092). Plano que
    hoje seria reprovado é mostrado inteiro, com a linha de alerta e as
    violações; versão sem perfil guardado legível traz a linha dizendo que os
    avisos não puderam ser calculados — nada disso falha o comando. Sem avisos,
    a saída é só o plano (o golden do T-026 continua o mesmo).
    """
    assert version.plan is not None, "versão sem plano não chega aqui: a CLI recusa antes"
    profile_data = store.get_profile(version.athlete_profile_id)
    profile = _read_profile(profile_data)
    body = render_markdown(
        version.plan,
        catalog,
        limits=_limits_from(profile_data),
        workouts_per_week=profile.treinos_por_semana if profile is not None else None,
    )
    lines = _revalidated_lines(version.plan, profile_data, catalog)
    if not lines:
        return body
    return body + "\n\n" + _section(lines)


def _limits_from(profile_data: dict[str, Any] | None) -> PlanLimits:
    """Os limites do perfil guardado da versão (o mesmo que os «Avisos» usam).

    Sem perfil legível e completo — não existe, não valida mais ou está com
    campo faltando —, valem os padrões de :class:`PlanLimits`.
    """
    profile = _read_profile(profile_data)
    if profile is None or missing_fields(profile):
        return PlanLimits()
    return profile.plan_limits or PlanLimits()


def warnings_section(
    warnings: Sequence[Violation], plan: MesocyclePlan, catalog: Catalog
) -> str:
    """A seção «Avisos» do resumo do ``gerar``: uma linha por aviso, na ordem.

    Vazia quando não há aviso: o resumo fica o de sempre.
    """
    if not warnings:
        return ""
    return _section(_lines(warnings, plan, catalog))


def _revalidated_lines(
    plan: MesocyclePlan, profile_data: dict[str, Any] | None, catalog: Catalog
) -> list[str]:
    """As linhas da seção «Avisos» do plano guardado, validado de novo agora.

    Sem perfil guardado legível, uma linha dizendo que os avisos não puderam
    ser calculados; reprovado pela validação de hoje, a linha de alerta e as
    violações embaixo. O plano guardado já saiu consertado do planejador, então
    o conserto não produz aviso novo aqui; os de folga e de padrão indisponível
    aparecem de novo.
    """
    profile = _read_profile(profile_data)
    if profile is None or missing_fields(profile):
        return [f"- {PROFILE_UNREADABLE}"]
    context = validation_context(profile, catalog)
    outcome = validate_with_warnings(plan.model_dump_json(), context)
    if outcome.violations:
        return [f"- {WOULD_FAIL_TODAY}", *_lines(outcome.violations, plan, catalog, indent="  ")]
    return _lines(outcome.warnings, plan, catalog)


def _read_profile(data: dict[str, Any] | None) -> AthleteProfile | None:
    """O perfil do snapshot guardado; ``None`` quando não existe ou não valida mais."""
    if data is None:
        return None
    try:
        return AthleteProfile.model_validate(data)
    except ValidationError:
        return None


def _section(lines: Sequence[str]) -> str:
    """A seção pronta: título e uma linha por item."""
    return "\n".join([WARNINGS_TITLE, "", *lines])


def _lines(
    violations: Sequence[Violation], plan: MesocyclePlan, catalog: Catalog, *, indent: str = ""
) -> list[str]:
    """Uma linha por violação: a mensagem e o lugar em linguagem de gente."""
    return [f"{indent}- {_line(violation, plan, catalog)}" for violation in violations]


def _line(violation: Violation, plan: MesocyclePlan, catalog: Catalog) -> str:
    place = _place(violation.path, plan, catalog)
    return f"{violation.message} ({place})" if place else violation.message


def _place(path: str, plan: MesocyclePlan, catalog: Catalog) -> str:
    """O caminho JSON do aviso em linguagem de gente: «Treino B, Remada curvada».

    ``days[2]`` vira o nome do treino na sequência; ``days[2].exercises[5]`` (ou um
    campo dele), o dia e o nome do exercício. Aviso do plano inteiro (caminho
    vazio) ou que não aponta dia nenhum sai sem lugar: só a mensagem.
    """
    match = re.fullmatch(r"days\[(\d+)\](?:\.exercises\[(\d+)\])?(?:\.\w+(?:\[\d+\])?)*", path)
    if match is None:
        return ""
    day_index = int(match.group(1))
    if day_index >= len(plan.days):
        return ""
    day = plan.days[day_index]
    if match.group(2) is None:
        return day.label
    exercise_index = int(match.group(2))
    if exercise_index >= len(day.exercises):
        return day.label
    try:
        name = catalog.get(day.exercises[exercise_index].exercise_id).name
    except KeyError:  # exercício fora do catálogo de hoje: fica o treino
        return day.label
    return f"{day.label}, {name}"
