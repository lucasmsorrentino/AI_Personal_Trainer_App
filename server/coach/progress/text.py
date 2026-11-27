"""``to_llm_text`` (T-071): o resumo vira um texto curto, em PT-BR, para a IA.

Teto de :data:`LLM_TEXT_MAX` caracteres (≈ 3 mil tokens) — garantido: o
último degrau confere o teto e, se ainda passar, corta com a marca
«(resumo cortado)». Passou do teto, as linhas de treino mais antigas viram
um agregado por volta e a linha de adesão guarda só as últimas voltas
mais o total — o balanço por exercício nunca é cortado. A anotação da
sessão (T-094) acompanha a linha do treino dela, cortada em
:data:`NOTE_MAX`: a volta dobrada em agregado perde o feedback junto com
as linhas dos treinos dela. O check-in e o fechamento de cada treino
(T-125) são linhas do treino e seguem a mesma regra; a carga em texto
(T-125) é linha do balanço e segue a regra dele. Sem treinos, o texto é
uma frase só.

A unidade é a **volta** (T-170): o texto diz «volta» onde dizia «semana»,
a volta em andamento aparece como «em andamento» e o cabeçalho traz os
dias de calendário do plano só como informação — o calendário não decide
nada aqui (o relatório semanal da F4 continua por semana do calendário).

Privacidade (spec › «Privacidade»): nada de nome, e-mail, usuário, id de
rotina nem id de sessão. Datas de treino podem ir, e a anotação que a
pessoa escreveu ao fechar a sessão vai como está escrita (no app,
«Feedback para o seu Personal de IA») — o texto existe para a IA ler.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from coach.progress.models import (
    AlternativeDone,
    ExerciseBalance,
    ProgressSummary,
    WorkoutLine,
)
from coach.progress.sides import SideBalance, SideMeasure

#: Teto do texto que vai ao LLM: 12 mil caracteres (≈ 3 mil tokens).
LLM_TEXT_MAX = 12_000

#: Teto de cada anotação no texto: cortada, sai com 999 caracteres + «…» —
#: 1.000 entre as aspas (T-094).
NOTE_MAX = 1000

#: A frase única quando não há histórico no plano.
NO_HISTORY_TEXT = "Sem histórico de treino neste plano."

#: Voltas recentes que a linha de adesão guarda no formato compacto; as
#: anteriores viram o total («últimas 8 de 52; total 340/357»), contado só
#: nas voltas fechadas — a em andamento não entra no total.
_ADHERENCE_RECENT_TURNS = 8

#: A marca do corte explícito quando nem o último degrau cabe no teto.
_TRUNCATION_MARK = " (resumo cortado)"

#: Larguras de nome tentadas na compactação: ``None`` é o nome inteiro; as
#: demais truncam com «…» para o balanço caber no teto sem perder exercício.
_NAME_WIDTHS: tuple[int | None, ...] = (None, 48, 32, 20, 12)


def to_llm_text(summary: ProgressSummary) -> str:
    """O texto compacto do resumo; cabendo no teto, sem cortar o balanço.

    Degraus de compactação, na ordem: o formato cheio; as voltas mais
    antigas dobradas em agregado, uma a uma; o balanço em formato compacto
    (com legenda) e a adesão reduzida às últimas voltas mais o total; por
    último, nomes de exercício truncados — cada exercício continua com a sua
    linha, só o nome encurta. Se nem o último degrau cabe no teto, o texto é
    cortado no teto, com a marca «(resumo cortado)»: nunca passa de
    :data:`LLM_TEXT_MAX`.
    """
    if not summary.workouts:
        return NO_HISTORY_TEXT
    lines_by_turn = _lines_by_turn(summary)
    for name_width in _NAME_WIDTHS:
        for compact in (False, True):
            for folded in range(len(lines_by_turn) + 1):
                text = _render(summary, lines_by_turn, folded, compact, name_width)
                if len(text) <= LLM_TEXT_MAX:
                    return text
    return _cut_to_cap(
        _render(summary, lines_by_turn, len(lines_by_turn), True, _NAME_WIDTHS[-1])
    )


def _cut_to_cap(text: str) -> str:
    """O último recurso: o texto no teto, com a marca explícita do corte."""
    if len(text) <= LLM_TEXT_MAX:
        return text
    return text[: LLM_TEXT_MAX - len(_TRUNCATION_MARK)] + _TRUNCATION_MARK


# --- montagem ------------------------------------------------------------------


def _plural(count: int, singular: str) -> str:
    """«1 série», «2 séries»: o número com o substantivo concordado."""
    return f"{count} {singular if count == 1 else singular + 's'}"


def _ratio(done: int, planned: int, singular: str) -> str:
    """«1/1 série», «1/3 séries»: singular só quando ambos são 1."""
    word = singular if done == 1 and planned == 1 else singular + "s"
    return f"{done}/{planned} {word}"


def _lines_by_turn(summary: ProgressSummary) -> dict[int, list[WorkoutLine]]:
    grouped: dict[int, list[WorkoutLine]] = {}
    for line in summary.workouts:
        grouped.setdefault(line.turn, []).append(line)
    return grouped


def _render(
    summary: ProgressSummary,
    lines_by_turn: dict[int, list[WorkoutLine]],
    folded_turns: int,
    compact: bool = False,
    name_width: int | None = None,
) -> str:
    parts = [
        _header(summary),
        _adherence_line(summary, compact),
        _workouts_section(summary, lines_by_turn, folded_turns),
        _balance_section(summary, compact, name_width),
    ]
    return "\n".join(part for part in parts if part)


def _header(summary: ProgressSummary) -> str:
    turn = f"volta {summary.turns_elapsed} decorrida"
    days = (summary.today - summary.plan_start).days + 1
    calendar = f", {_plural(days, 'dia')} de calendário" if days >= 1 else ""
    return (
        f"Progresso no plano iniciado em {_fmt_date(summary.plan_start)}: "
        f"hoje é {_fmt_date(summary.today)}, {turn}{calendar}."
    )


def _adherence_line(summary: ProgressSummary, compact: bool = False) -> str:
    turns = summary.turn_adherence
    if not turns:
        return ""
    prefix = "Adesão por volta"
    shown = turns
    if compact and len(turns) > _ADHERENCE_RECENT_TURNS:
        shown = turns[-_ADHERENCE_RECENT_TURNS:]
        closed = [turn for turn in turns if not turn.in_progress]
        prefix += (
            f" (últimas {len(shown)} de {len(turns)}; "
            f"total {sum(t.done for t in closed)}/{sum(t.planned for t in closed)})"
        )
    body = " · ".join(
        f"volta {turn.turn}: em andamento"
        if turn.in_progress
        else f"volta {turn.turn}: {turn.done}/{turn.planned}"
        for turn in shown
    )
    return f"{prefix}: {body}"


def _workouts_section(
    summary: ProgressSummary,
    lines_by_turn: dict[int, list[WorkoutLine]],
    folded_turns: int,
) -> str:
    lines: list[str] = ["Treinos:"]
    for turn in sorted(lines_by_turn):
        turn_lines = lines_by_turn[turn]
        if turn <= folded_turns:
            lines.append(_folded_turn_line(turn, turn_lines))
        else:
            for line in turn_lines:
                lines.append(f"- {_workout_line_text(line)}")
                if line.check_in:
                    lines.append(f"  {line.check_in}")
                if line.closing:
                    lines.append(f"  {line.closing}")
                if line.notes:
                    lines.append(_feedback_line(line))
    for name, sets in ((o.name, o.sets) for o in summary.off_plan):
        lines.append(f"Fora do plano: {name} ({_plural(sets, 'série')})")
    if summary.ignored_orphan_logs:
        ignored = _plural(summary.ignored_orphan_logs, "série")
        verb = "foi ignorada" if summary.ignored_orphan_logs == 1 else "foram ignoradas"
        lines.append(f"{ignored} sem vínculo com o plano {verb}.")
    return "\n".join(lines)


def _workout_line_text(line: WorkoutLine) -> str:
    version = f", versão {line.estimated_version.value}" if line.estimated_version else ""
    beyond = (
        f", +{line.exercises_beyond_version} além da versão"
        if line.exercises_beyond_version
        else ""
    )
    impression = f", impressão {line.impression}" if line.impression else ""
    return (
        f"{_fmt_short_date(line.date)} ({line.planned_weekday.value}): "
        f"{_ratio(line.exercises_done, line.exercises_planned, 'exercício')}"
        f"{version}{beyond}{impression}"
    )


def _feedback_line(line: WorkoutLine) -> str:
    """A anotação da sessão em linha própria, com rótulo e recuo de dois
    espaços: dado escrito pela pessoa, não instrução do sistema — por isso
    entre aspas angulares (T-094)."""
    return f"  Feedback do aluno: «{_fit_note(line.notes)}»"


def _fit_note(notes: str) -> str:
    """A anotação cabe em :data:`NOTE_MAX`: maior que isso, sai com os 999
    primeiros caracteres + «…»."""
    if len(notes) <= NOTE_MAX:
        return notes
    return notes[: NOTE_MAX - 1] + "…"


def _folded_turn_line(turn: int, turn_lines: list[WorkoutLine]) -> str:
    """A volta dobrada em agregado: só a contagem, sem datas — a volta não
    tem janela fixa no calendário (T-170)."""
    return f"Volta {turn}: {_plural(len(turn_lines), 'treino')}"


_COMPACT_BALANCE_LEGEND = (
    "Balanço por exercício (t = treinos; s = séries feitas/planejadas; "
    "×topo e ×piso = sessões no topo da faixa ou abaixo do piso; "
    "RIR = médio/alvo; 1RM = primeiro→último kg):"
)


def _balance_section(
    summary: ProgressSummary, compact: bool = False, name_width: int | None = None
) -> str:
    if not summary.exercises:
        return ""
    title = _COMPACT_BALANCE_LEGEND if compact else "Balanço por exercício:"
    lines = [title]
    for balance in summary.exercises:
        lines.append(f"- {_balance_text(balance, compact, name_width)}")
        lines.extend(_detail_lines(balance))
    return "\n".join(lines)


def _detail_lines(balance: ExerciseBalance) -> list[str]:
    """As linhas de lados, de alternativa e de carga em texto, coladas na
    linha do exercício: nunca fica uma delas sem o exercício em cima (T-123).
    Sem média de lado nenhuma (séries de lado sem o que medir), a linha de
    lados não sai."""
    lines: list[str] = []
    if balance.side_balance is not None and (
        balance.side_balance.measure is SideMeasure.MIXED_UNITS
        or balance.side_balance.left_mean is not None
        or balance.side_balance.right_mean is not None
    ):
        lines.append(_side_line(balance.side_balance))
    if balance.alternatives:
        lines.append(_alternatives_line(balance.alternatives))
    if balance.text_load:
        lines.append(_text_load_line(balance.text_load))
    return lines


_MEASURE_LABEL = {SideMeasure.LOAD_TIMES_REPS: "kg×rep", SideMeasure.SECONDS: "s"}


def _side_line(side: SideBalance) -> str:
    """«  Lados: esquerda 8,0 · direita 10,0 rep por série (esquerda 20% abaixo)».

    As médias vêm como o T-113 as entrega — uma casa decimal — e o
    percentual sai delas já arredondadas, sem recálculo: quem lê 7,0 e 8,0
    refaz a conta e chega aos 13% mostrados. Sem média de um lado (só um
    lado treinou), o lado sai «—» e o parêntese diz «sem comparação» —
    igualdade é uma medida, e aqui não houve; com as duas médias, «(iguais)»
    é só quando elas batem. Com série sem par, o número delas fecha a linha.
    A medida sai em «kg×rep», «s» (segundos) ou «rep»; o exercício que mistura
    unidades diz só «unidades diferentes entre as séries (sem comparação)».
    """
    if side.measure is SideMeasure.MIXED_UNITS:
        line = "  Lados: unidades diferentes entre as séries (sem comparação)"
    else:
        if side.left_mean is None or side.right_mean is None:
            verdict = "sem comparação"
        elif side.weaker_side is None:
            verdict = "iguais"
        else:
            verdict = f"{side.weaker_side.value} {side.difference_pct}% abaixo"
        line = (
            f"  Lados: esquerda {_fmt_mean(side.left_mean)} · "
            f"direita {_fmt_mean(side.right_mean)} "
            f"{_MEASURE_LABEL.get(side.measure, 'rep')} por série ({verdict})"
        )
    if side.unpaired:
        line += f"; {_plural(side.unpaired, 'série')} sem par"
    return line


def _fmt_mean(mean: Decimal | None) -> str:
    return "—" if mean is None else _fmt_number(mean)


def _alternatives_line(alternatives: tuple[AlternativeDone, ...]) -> str:
    """«  Feito com alternativa: Agachamento taça com halter (2 treinos)»; duas
    alternativas diferentes dividem a linha, separadas por «; »."""
    done = "; ".join(
        f"{alternative.name} ({_plural(alternative.workouts, 'treino')})"
        for alternative in alternatives
    )
    return f"  Feito com alternativa: {done}"


def _text_load_line(text_load: str) -> str:
    """«  Carga em texto: «elástico verde» → «elástico azul»» — a frase de
    :func:`coach.progress.loads.describe_text_loads` com a inicial maiúscula:
    o texto é dado escrito pela pessoa, não instrução do sistema (T-125)."""
    return f"  {text_load[0].upper()}{text_load[1:]}"


def _fit_name(name: str, width: int | None) -> str:
    if width is None or len(name) <= width:
        return name
    return name[: width - 1] + "…"


def _balance_text(
    balance: ExerciseBalance, compact: bool = False, name_width: int | None = None
) -> str:
    name = _fit_name(balance.name, name_width)
    if balance.total_seconds is not None:
        if compact:
            return (
                f"{name}: {len(balance.workouts)}t {balance.sets_done}/{balance.sets_planned}s "
                f"{_fmt_number(balance.total_seconds)}s"
            )
        return (
            f"{name}: {_plural(len(balance.workouts), 'treino')}, "
            f"{_ratio(balance.sets_done, balance.sets_planned, 'série')}, "
            f"{_fmt_number(balance.total_seconds)} s no total"
        )
    if compact:
        parts = [f"{name}: {len(balance.workouts)}t {balance.sets_done}/{balance.sets_planned}s"]
        if balance.times_at_range_top:
            parts.append(f"{balance.times_at_range_top}×topo")
        if balance.times_below_floor:
            parts.append(f"{balance.times_below_floor}×piso")
        if balance.average_rir is not None:
            parts.append(f"RIR {_fmt_number(balance.average_rir)}/{balance.target_rir}")
        if balance.first_1rm is not None and balance.last_1rm is not None:
            parts.append(
                f"1RM {_fmt_number(balance.first_1rm)}→{_fmt_number(balance.last_1rm)} "
                f"{balance.trend_1rm}"
            )
        if balance.stagnated:
            parts.append("estagnado")
        return " ".join(parts)
    head = (
        f"{name}: {_plural(len(balance.workouts), 'treino')}, "
        f"{_ratio(balance.sets_done, balance.sets_planned, 'série')}"
    )
    marks = []
    if balance.times_at_range_top:
        marks.append(f"{balance.times_at_range_top}× no topo da faixa")
    if balance.times_below_floor:
        marks.append(f"{balance.times_below_floor}× abaixo do piso")
    if balance.average_rir is not None:
        marks.append(f"RIR médio {_fmt_number(balance.average_rir)} (alvo {balance.target_rir})")
    if balance.first_1rm is not None and balance.last_1rm is not None:
        marks.append(
            f"1RM {_fmt_number(balance.first_1rm)}→{_fmt_number(balance.last_1rm)} kg "
            f"({balance.trend_1rm})"
        )
    if balance.stagnated:
        marks.append("estagnado")
    return f"{head}" + (f", {', '.join(marks)}" if marks else "")


# --- formato ---------------------------------------------------------------------


def _fmt_date(when: date) -> str:
    return when.strftime("%d/%m/%Y")


def _fmt_short_date(when: date) -> str:
    return when.strftime("%d/%m")


def _fmt_number(value: Decimal) -> str:
    return str(value).replace(".", ",")
