"""Avaliação do planejador: taxa de planos válidos na 1ª tentativa (T-027).

Spec § Testes: «Planejador · Avaliação com o validador como oráculo · Taxa de
planos válidos na primeira tentativa». Roda N planejamentos (padrão 10) com o
LLM real do alias ``planner``, um perfil fictício e o catálogo real; o oráculo é
o validador em 3 camadas que já vive dentro de :func:`coach.planner.planner.plan`.
Cada planejamento é independente e leva até 3 tentativas, como em produção. A
opção ``--sem-bloqueio`` roda o mesmo perfil com todas as restrições em
``bloqueia=False``; a etiqueta do perfil sai no JSON e no resumo da rodada.

Saída: ``evals/resultados/<data>.json`` com o detalhe (violações de cada tentativa,
tokens, latência, UUIDs do exemplo copiadas e se a rodada parou por falha do
provedor; o texto das respostas não vai) e ``<data>.md`` com o resumo — taxa de
válidos na 1ª tentativa, tentativas médias, desistências, violações por código,
tokens médios e se o modelo copiou UUIDs do plano de exemplo. Desistência e
parada por falha do provedor são distinguidas pela causa do encerramento (o
registro da última chamada), não pelo número da tentativa. O diretório
``evals/resultados/`` é processo: fica no repo de trabalho e nunca é publicado.

T-073: a rodada escolhe a versão do prompt (``--versao``, padrão ``PROMPT_VERSION``) e, com
``--progresso-ficticio``, leva o progresso fictício de 3 semanas (um exercício estagnado e uma
sessão sempre na versão curta). O perfil fictício treina 5 dias por semana, como o real: o
plano de 3 dias escondeu o corte de 16 mil tokens (T-069). Cada planejamento registra a
``rationale`` e o bloco de força do plano aceito, para a contagem à mão do ticket (quantos
planos têm exercício limitado pela pegada na faixa de 3–6 repetições; quantas ``rationale``
citam o exercício estagnado).

T-085: o perfil fictício mede com **50 minutos por sessão**, os do perfil real (com 60 a
medida ficava otimista: o plano cabia com folga e ``regra.duracao`` não aparecia). A opção
``--minutos`` troca os minutos naquela rodada, e o relatório (``.json`` e ``.md``) diz os
minutos usados, junto da versão do prompt e do número de planejamentos.

T-184: o relatório diz o arquivo de configuração da rodada — o ``.json`` traz o campo
``config`` e o resumo traz a linha «Configuração dos aliases», ambos com o caminho do
YAML relativo à raiz do repo. Um ``--config`` que aponta para arquivo que não existe
para o eval com o caminho na mensagem, sem chamar a rede.

Guarda: a rodada gasta crédito da API da Anthropic ou cota do plano Z.ai (P-05),
conforme o YAML de aliases, então só roda com ``COACH_TESTES_REDE=1`` e a chave que o YAML de
aliases indicado pede (``--config``, padrão ``config/litellm.yaml`` ⇒
``ANTHROPIC_API_KEY`` e ``ZAI_API_KEY`` da reserva; ``config/litellm-claude.yaml`` ⇒
``ANTHROPIC_API_KEY``) no
ambiente ou no ``.env`` da raiz; sem isso, o script explica qual falta e sai
sem chamar o LLM. Como rodar e o custo de uma rodada: ``evals/README.md``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from coach.catalog.loader import Catalog, load_catalog
from coach.domain.plan import MesocyclePlan, example_plan
from coach.domain.violations import Violation
from coach.domain.vocab import Block, Weekday, WorkoutVersion
from coach.llm.aliases import attempt_chain, load_aliases, resolve
from coach.llm.client import LlmClient
from coach.planner.planner import (
    ALIAS,
    MAX_ATTEMPTS,
    PROMPT_VERSION,
    LlmCompleter,
    PlanResult,
    plan,
)
from coach.profile.model import AthleteProfile
from coach.progress import (
    ExerciseBalance,
    ProgressSummary,
    TurnAdherence,
    WorkoutLine,
    to_llm_text,
)
from coach.settings import Settings

DEFAULT_N = 10
"""Planejamentos por rodada (padrão do ticket); ``--n`` muda na linha de comando."""

DEFAULT_MINUTES = 50
"""Minutos por sessão do perfil fictício: o do perfil real (T-085); ``--minutos`` muda na rodada."""

ENV_NETWORK = "COACH_TESTES_REDE"

DEFAULT_CONFIG = "config/litellm.yaml"
"""O YAML de aliases da rodada (padrão: o de produção); ``--config`` troca (T-136)."""

REPO = Path(__file__).resolve().parents[1]
RESULTS_DIR = Path("evals") / "resultados"

_TIMEZONE = ZoneInfo("America/Sao_Paulo")
_UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)

EXAMPLE_PROFILE: dict[str, Any] = {
    # O fictício de profile.example.yaml, sem nome nem e-mail: o LLM só vê a
    # faixa etária e o perfil de treino (spec § Privacidade).
    "idade": 37,
    "altura_cm": 178,
    "experiencia": "intermediario",
    "objetivos": {
        "forca_geral": 5,
        "equilibrio": 4,
        "saude_longevidade": 3,
        "recomposicao_corporal": 2,
    },
    # 5 dias por semana, como o perfil real (T-073): o de 3 dias escondeu o corte de 16 mil tokens.
    "dias": ["segunda", "terca", "quarta", "quinta", "sexta"],
    # 50 minutos por sessão, como o perfil real (T-085): com 60 a medida fica otimista
    # (o plano cabe com folga) e `regra.duracao` não aparece.
    "minutos_por_sessao": 50,
    "equipamentos": ["barra", "anilhas", "rack", "banco", "halteres", "barra_fixa", "elastico"],
    "incremento_anilha_kg": 1.25,
    "incremento_halter_kg": 2.0,
    "restricoes": [
        {
            "regiao": "ombro",
            "nota": "cirurgia do manguito em 2024; nada de erguer o braço acima da cabeça",
            "bloqueia": True,
        },
        {
            "regiao": "joelho",
            "nota": "desconforto ao descer fundo no agachamento; amplitude confortável",
            "bloqueia": False,
        },
    ],
}

PROGRESS_LABEL = "fictício de 3 semanas"
"""A etiqueta do progresso fictício no JSON e no resumo da rodada."""

FICTIONAL_STAGNATED_EXERCISE = "Agachamento livre com barra"
"""O exercício estagnado do progresso fictício (nome do catálogo real)."""

GRIP_LIMITED_NAMES = ("Agachamento taça com halter",)
"""Exercícios do catálogo em que segurar o peso cansa antes do músculo-alvo (contagem automática;
a contagem à mão do ticket confere o bloco de força inteiro, gravado no JSON)."""

_NETWORK_WARNING = (
    "A avaliação do planejador chama o LLM real e gasta crédito de API ou cota do plano,\n"
    "por isso só roda quando você pede: lance com COACH_TESTES_REDE=1 e a {chaves}\n"
    "no ambiente (ou no .env da raiz do repo) — as que o arquivo de configuração\n"
    "indicado pede. Nada foi executado.\n"
    "Como rodar, quantos tokens custa e como ler o resultado: evals/README.md"
)

_MISSING_KEY_WARNING = (
    "COACH_TESTES_REDE=1 está ligado, mas {a_chave} {chaves} não {apareceu}\n"
    "nem no ambiente nem no .env da raiz do repo — é o que o arquivo de\n"
    "configuração indicado pede. Sem {a_chave} não há avaliação, e nada foi executado.\n"
    "Veja evals/README.md."
)


def _join_envs(envs: Sequence[str]) -> str:
    """Os nomes de chave como texto: «a ZAI_API_KEY» ou «a ZAI_API_KEY e a X»."""
    if len(envs) == 1:
        return envs[0]
    return " e a ".join(envs)


def fictional_progress_text(catalog: Catalog | None = None) -> str:
    """O progresso fictício de 3 semanas: um exercício estagnado e a quarta sempre na curta.

    O plano em vigor (fictício) treinava de segunda a sexta desde 26/10/2026; hoje é
    16/11/2026, três semanas completas. O agachamento ficou abaixo do piso da faixa em 3
    sessões e estagnou; a quarta foi sempre feita na versão curta. Os nomes são os do catálogo
    real e o texto sai do mesmo ``to_llm_text`` (T-071) que o planejador recebe em produção.
    """
    real_catalog = (
        catalog
        if catalog is not None
        else load_catalog(Path(__file__).resolve().parents[1] / Settings().catalog_path)
    )
    by_name = {entry.name: entry for entry in real_catalog}
    plan_start = date(2026, 10, 26)
    week_days = (
        (Weekday.MONDAY, 0, 6, WorkoutVersion.FULL, "3"),
        (Weekday.TUESDAY, 1, 6, WorkoutVersion.FULL, "3"),
        (Weekday.WEDNESDAY, 2, 3, WorkoutVersion.SHORT, "2"),
        (Weekday.THURSDAY, 3, 6, WorkoutVersion.FULL, "3"),
        (Weekday.FRIDAY, 4, 5, WorkoutVersion.FULL, "3"),
    )

    def on(week: int, offset: int) -> date:
        return date.fromordinal(plan_start.toordinal() + 7 * week + offset)

    workouts = tuple(
        WorkoutLine(
            date=on(week, offset),
            turn=week + 1,
            planned_weekday=weekday,
            exercises_done=done,
            exercises_planned=6,
            estimated_version=version,
            impression=impression,
        )
        for week in range(3)
        for weekday, offset, done, version, impression in week_days
    )

    def balance(name: str, **values: Any) -> ExerciseBalance:
        entry = by_name[name]
        return ExerciseBalance(exercise_id=entry.uuid, name=name, unit=entry.unit, **values)

    def dates(offset: int) -> tuple[date, ...]:
        return tuple(on(week, offset) for week in range(3))

    summary = ProgressSummary(
        plan_start=plan_start,
        today=date(2026, 11, 16),
        turns_elapsed=3,
        turn_adherence=tuple(
            TurnAdherence(turn=turn, planned=5, done=5) for turn in (1, 2, 3)
        ),
        workouts=workouts,
        exercises=(
            balance(
                FICTIONAL_STAGNATED_EXERCISE,
                workouts=dates(0),
                sets_done=9,
                sets_planned=9,
                times_at_range_top=0,
                times_below_floor=3,
                average_rir=Decimal("1"),
                target_rir=2,
                first_1rm=Decimal("100"),
                last_1rm=Decimal("98"),
                trend_1rm="caindo",
                stagnated=True,
            ),
            balance(
                "Supino reto com barra",
                workouts=dates(1),
                sets_done=9,
                sets_planned=9,
                times_at_range_top=1,
                times_below_floor=0,
                average_rir=Decimal("2"),
                target_rir=2,
                first_1rm=Decimal("80"),
                last_1rm=Decimal("86"),
                trend_1rm="subindo",
            ),
            balance(
                "Remada curvada com barra",
                workouts=dates(3),
                sets_done=9,
                sets_planned=9,
                times_at_range_top=0,
                times_below_floor=0,
                average_rir=Decimal("2"),
                target_rir=2,
                first_1rm=Decimal("70"),
                last_1rm=Decimal("72"),
                trend_1rm="estavel",
            ),
            balance(
                "Prancha frontal",
                workouts=dates(2),
                sets_done=3,
                sets_planned=9,
                target_rir=2,
                total_seconds=Decimal("150"),
            ),
        ),
        off_plan=(),
    )
    return to_llm_text(summary)


class PlanningOutcome(BaseModel):
    """O desfecho de um planejamento da rodada, com o que o resumo precisa."""

    index: int = Field(description="Ordem do planejamento na rodada (1 = primeiro).")
    ok: bool = Field(description="O plano passou nas 3 camadas do validador.")
    attempts: int = Field(description="Chamadas ao LLM (1 a 3; 0 só se o perfil fosse recusado).")
    violations: list[list[Violation]] = Field(
        description="As violações de cada tentativa, na ordem; a tentativa aceita traz []."
    )
    tokens_input: int = Field(description="Tokens de entrada somados das chamadas.")
    tokens_output: int = Field(description="Tokens de saída somados das chamadas.")
    cost_usd: float | None = Field(
        description="Custo de referência somado (USD); None quando o provedor não informou."
    )
    model: str | None = Field(description="Modelo real da última resposta (pode ser o fallback).")
    latency_s: float = Field(description="Latência somada das chamadas, em segundos.")
    copied_example_uuids: list[str] = Field(
        description="UUIDs do plano de exemplo que apareceram em alguma resposta."
    )
    rationale: str = Field(
        default="", description="A ``rationale`` do plano aceito (vazia se o plano não saiu)."
    )
    strength_block: list[str] = Field(
        default_factory=list,
        description="O bloco de força do plano aceito, «Nome (min–max)» por exercício e dia.",
    )
    ended_by_provider_error: bool = Field(
        default=False,
        description=(
            "A rodada parou por falha do provedor (a última chamada tem ok=False), "
            "não por validação — independe do número da tentativa."
        ),
    )


class EvalSummary(BaseModel):
    """As medidas da rodada pedidas pelo critério de aceite do T-027."""

    n: int
    valid_first_try: int
    first_try_rate: float
    mean_attempts: float
    give_ups: int
    give_up_rate: float
    provider_stops: int
    top_violations: list[tuple[str, int]]
    violations_total: int
    mean_tokens_input: int
    mean_tokens_output: int
    mean_tokens_total: int
    total_tokens: int
    reference_cost_usd: float
    plans_with_copied_example_uuids: int
    grip_limited_in_strength: int = 0
    valid_final: int = 0
    mean_latency_s: float = 0.0


def example_uuids() -> frozenset[str]:
    """As UUIDs de exercício do plano de exemplo (``coach/domain/examples``).

    O prompt jura que as UUIDs do exemplo são fictícias e proíbe reutilizá-las;
    a avaliação confere se o modelo obedeceu.
    """
    return frozenset(
        str(prescription.exercise_id)
        for day in example_plan().days
        for prescription in day.exercises
    )


def _uuids_in_texts(texts: Iterable[str]) -> set[str]:
    """Todas as UUIDs que aparecem nos textos de resposta, em minúsculas."""
    found: set[str] = set()
    for text in texts:
        found.update(match.group(0).lower() for match in _UUID_RE.finditer(text))
    return found


def _strength_block(plan_: MesocyclePlan, catalog: Catalog) -> list[str]:
    """Os exercícios do bloco de força do plano, «Nome (min–max)», dia a dia."""
    return [
        f"{catalog.get(exercise.exercise_id).name} ({exercise.range_min}–{exercise.range_max})"
        for day in plan_.days
        for exercise in day.exercises
        if exercise.block == Block.STRENGTH
    ]


_ITEM_RE = re.compile(r"^(?P<name>.+) \((?P<low>\d+)–(?P<high>\d+)\)$")


def _grip_limited(item: str) -> bool:
    """O item do bloco de força é limitado pela pegada, com a faixa dentro de 3–6 repetições?"""
    match = _ITEM_RE.match(item)
    if match is None or match["name"] not in GRIP_LIMITED_NAMES:
        return False
    return int(match["low"]) >= 3 and int(match["high"]) <= 6


def _outcome(index: int, result: PlanResult, catalog: Catalog | None = None) -> PlanningOutcome:
    """Converte um ``PlanResult`` no registro da rodada.

    A causa do encerramento vem de ``PlanResult.calls`` (cada registro tem ``ok``):
    um provedor caído na 3ª tentativa é parada de provedor, não desistência.
    """
    texts = [call.text for call in result.calls if call.text]
    costs = [call.cost_usd for call in result.calls if call.cost_usd is not None]
    return PlanningOutcome(
        index=index,
        ok=result.ok,
        attempts=result.attempts,
        violations=result.violations,
        tokens_input=sum(call.tokens_input for call in result.calls),
        tokens_output=sum(call.tokens_output for call in result.calls),
        cost_usd=round(sum(costs), 6) if costs else None,
        model=result.model,
        latency_s=round(sum(call.latency_s for call in result.calls), 3),
        copied_example_uuids=sorted(example_uuids() & _uuids_in_texts(texts)),
        rationale=result.plan.rationale if result.ok and result.plan is not None else "",
        strength_block=(
            _strength_block(result.plan, catalog)
            if result.ok and result.plan is not None and catalog is not None
            else []
        ),
        ended_by_provider_error=(
            not result.ok and bool(result.calls) and not result.calls[-1].ok
        ),
    )


def run_round(
    n: int,
    *,
    no_blocking: bool = False,
    llm: LlmCompleter | None = None,
    catalog: Catalog | None = None,
    prompt_version: str | None = None,
    progress: str | None = None,
    minutes: int = DEFAULT_MINUTES,
) -> list[PlanningOutcome]:
    """Roda ``n`` planejamentos independentes com o perfil fictício e o catálogo real.

    Com ``no_blocking`` (a opção ``--sem-bloqueio``), roda o mesmo perfil com
    todas as restrições em ``bloqueia=False``: nenhuma região é proibida. ``prompt_version`` e
    ``progress`` (T-073) escolhem a versão do prompt e levam o texto do progresso; sem eles, o
    ``plan`` é chamado como sempre foi. ``minutes`` (T-085) troca os minutos por sessão do
    perfil fictício; o padrão é o do perfil real (``DEFAULT_MINUTES``).
    """
    real_catalog = catalog if catalog is not None else load_catalog(REPO / Settings().catalog_path)
    data = {**EXAMPLE_PROFILE, "minutos_por_sessao": minutes}
    if no_blocking:
        data = {
            **data,
            "restricoes": [
                {**restriction, "bloqueia": False}
                for restriction in EXAMPLE_PROFILE["restricoes"]
            ],
        }
    profile = AthleteProfile.model_validate(data)
    outcomes: list[PlanningOutcome] = []
    for index in range(1, n + 1):
        print(f"Planejamento {index}/{n}…", flush=True)
        extra: dict[str, Any] = {}
        if prompt_version is not None:
            extra["prompt_version"] = prompt_version
        if progress is not None:
            extra["progress"] = progress
        result = plan(profile, real_catalog, llm=llm, **extra)
        outcomes.append(_outcome(index, result, real_catalog))
    return outcomes


def summarize(outcomes: Sequence[PlanningOutcome]) -> EvalSummary:
    """As taxas, a média de tentativas e o ranking de violações da rodada.

    Desistência e parada de provedor vêm da causa do encerramento
    (``ended_by_provider_error``), não do número da tentativa: um provedor caído
    na 3ª chamada é parada de provedor, ainda que as tentativas cheguem a 3.
    """
    n = len(outcomes)
    if n == 0:
        raise ValueError("summarize precisa de ao menos um planejamento")
    first_try = sum(1 for outcome in outcomes if outcome.ok and outcome.attempts == 1)
    give_ups = sum(
        1 for outcome in outcomes if not outcome.ok and not outcome.ended_by_provider_error
    )
    provider_stops = sum(1 for outcome in outcomes if outcome.ended_by_provider_error)
    counter: Counter[str] = Counter()
    for outcome in outcomes:
        for attempt in outcome.violations:
            for violation in attempt:
                counter[violation.code] += 1
    tokens_in = sum(outcome.tokens_input for outcome in outcomes)
    tokens_out = sum(outcome.tokens_output for outcome in outcomes)
    costs = [outcome.cost_usd for outcome in outcomes if outcome.cost_usd is not None]
    return EvalSummary(
        n=n,
        valid_first_try=first_try,
        first_try_rate=first_try / n,
        mean_attempts=sum(outcome.attempts for outcome in outcomes) / n,
        give_ups=give_ups,
        give_up_rate=give_ups / n,
        provider_stops=provider_stops,
        top_violations=sorted(counter.items(), key=lambda item: (-item[1], item[0])),
        violations_total=sum(counter.values()),
        mean_tokens_input=round(tokens_in / n),
        mean_tokens_output=round(tokens_out / n),
        mean_tokens_total=round((tokens_in + tokens_out) / n),
        total_tokens=tokens_in + tokens_out,
        reference_cost_usd=round(sum(costs), 6) if costs else 0.0,
        plans_with_copied_example_uuids=sum(
            1 for outcome in outcomes if outcome.copied_example_uuids
        ),
        valid_final=sum(1 for outcome in outcomes if outcome.ok),
        mean_latency_s=round(sum(outcome.latency_s for outcome in outcomes) / n, 1),
        grip_limited_in_strength=sum(
            1
            for outcome in outcomes
            if any(_grip_limited(item) for item in outcome.strength_block)
        ),
    )


def _thousands(value: int) -> str:
    """1234567 → «1.234.567» (separador de milhar PT-BR)."""
    return f"{value:,}".replace(",", ".")


def _two_decimals(value: float) -> str:
    """2.25 → «2,25» (vírgula decimal PT-BR)."""
    return f"{value:.2f}".replace(".", ",")


def _usd(value: float) -> str:
    """0.06 → «0,06»; 0.7625 → «0,7625» (até 4 casas, sem zero à direita)."""
    return f"{value:.4f}".rstrip("0").rstrip(".").replace(".", ",")


def profile_label(*, no_blocking: bool) -> str:
    """A etiqueta do perfil da rodada: «fictício» ou «fictício sem bloqueio»."""
    return "fictício sem bloqueio" if no_blocking else "fictício"


def render_markdown(
    summary: EvalSummary,
    *,
    when: datetime,
    models: Sequence[str],
    profile_label: str = "fictício",
    prompt_version: str = PROMPT_VERSION,
    progress_label: str | None = None,
    minutes: int = DEFAULT_MINUTES,
    cost_is_real: bool = False,
    config: str = DEFAULT_CONFIG,
) -> str:
    """O resumo da rodada em Markdown, com as medidas do critério de aceite.

    ``cost_is_real`` (T-136) marca a rodada cujo YAML tem preço: o número é o
    custo real do que foi gasto (o crédito do Claude é pago por token), e não
    um custo de referência coberto pelo plano. ``config`` (T-184) é o caminho
    do YAML de aliases da rodada, relativo à raiz do repo, e sai no resumo.
    """
    lines: list[str] = [
        f"# Avaliação do planejador · {when.strftime('%Y-%m-%d %H:%M')} ({when.tzinfo})",
        "",
        f"- Planejamentos: {summary.n} · alias `{ALIAS}` · prompt `{prompt_version}` · "
        f"modelo(s): {', '.join(f'`{m}`' for m in models) or '—'}",
        f"- Configuração dos aliases: `{config}`",
        f"- Perfil {profile_label} · {minutes} minutos por sessão (o LLM só vê faixa etária e "
        f"perfil de treino) · catálogo real `{Settings().catalog_path}` · oráculo: validador "
        "em 3 camadas.",
        f"- Progresso no prompt: {progress_label or 'nenhum'}.",
        "",
        "## Resultado",
        "",
        f"- Válidos na 1ª tentativa: {summary.valid_first_try}/{summary.n} "
        f"({summary.first_try_rate:.0%})",
        f"- Válidos ao fim das {MAX_ATTEMPTS} tentativas: {summary.valid_final}/{summary.n} "
        f"({summary.valid_final / summary.n:.0%})",
        f"- Tentativas médias por planejamento: {_two_decimals(summary.mean_attempts)}",
        f"- Tempo médio por planejamento: {_two_decimals(summary.mean_latency_s)} s",
        f"- Desistência após {MAX_ATTEMPTS} falhas: {summary.give_ups}/{summary.n} "
        f"({summary.give_up_rate:.0%})",
        f"- Parada por falha do provedor: {summary.provider_stops}/{summary.n} "
        f"({summary.provider_stops / summary.n:.0%})",
        "",
        "## Violações mais frequentes (por código)",
        "",
    ]
    if summary.top_violations:
        lines += [
            "| Código | Ocorrências |",
            "| --- | ---: |",
        ]
        lines += [f"| `{code}` | {count} |" for code, count in summary.top_violations]
    else:
        lines.append("Nenhuma violação registrada na rodada.")
    copied = summary.plans_with_copied_example_uuids
    per_planning = _usd(summary.reference_cost_usd / summary.n)
    if cost_is_real:
        cost_line = (
            f"- Rodada inteira: {_thousands(summary.total_tokens)} tokens · custo real "
            f"US$ {_usd(summary.reference_cost_usd)} · US$ {per_planning} por planejamento "
            "(pelo preço do YAML)"
        )
    else:
        cost_line = (
            f"- Rodada inteira: {_thousands(summary.total_tokens)} tokens · custo de "
            f"referência US$ {_usd(summary.reference_cost_usd)} · US$ {per_planning} por "
            "planejamento (o uso real é coberto pelo plano Z.ai, P-05)"
        )
    lines += [
        "",
        "## Tokens",
        "",
        f"- Tokens médios por planejamento: {_thousands(summary.mean_tokens_total)} "
        f"(entrada {_thousands(summary.mean_tokens_input)} · "
        f"saída {_thousands(summary.mean_tokens_output)})",
        cost_line,
        "",
        "## UUIDs do exemplo",
        "",
    ]
    if copied:
        lines.append(
            f"- Sim: {copied} planejamento(s) reutilizaram UUID do plano de exemplo "
            "(quais, no JSON da rodada)."
        )
    else:
        lines.append("- Não: nenhuma resposta reutilizou UUID do plano de exemplo.")
    lines += [
        "",
        "## Bloco de força",
        "",
        f"- Planos com exercício limitado pela pegada na faixa de 3–6 repetições: "
        f"{summary.grip_limited_in_strength}/{summary.n} (contagem automática; o bloco de força "
        "de cada plano está no JSON, para a contagem à mão).",
    ]
    lines.append("")
    return "\n".join(lines)


def _read_env_file(path: Path) -> dict[str, str]:
    """Lê um ``.env`` simples (``CHAVE=valor``); arquivo ausente devolve vazio."""
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    values: dict[str, str] = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, raw = line.partition("=")
        values[key.strip()] = raw.strip().strip('"').strip("'")
    return values


def _resolve_config(repo: Path, config: Path | str) -> Path:
    """O caminho do YAML de aliases: absoluto como veio, relativo resolvido no repo."""
    path = Path(config)
    return path if path.is_absolute() else repo / path


def _config_label(repo: Path, config_path: Path) -> str:
    """O caminho do YAML usado, relativo à raiz do repo; fora dela, o caminho inteiro."""
    try:
        return config_path.relative_to(repo).as_posix()
    except ValueError:
        return config_path.as_posix()


def required_key_envs(config_path: Path) -> list[str]:
    """As variáveis de chave que a cadeia do alias ``planner`` do YAML pede.

    Sem repetição, na ordem das tentativas: o YAML indicado é quem diz qual
    chave a rodada exige (``--config``, T-136).
    """
    aliases = load_aliases(config_path)
    envs: list[str] = []
    for config in attempt_chain(aliases, ALIAS):
        if config.api_key_env not in envs:
            envs.append(config.api_key_env)
    return envs


def _network_warning(envs: Sequence[str]) -> str:
    return _NETWORK_WARNING.format(chaves=_join_envs(envs))


def _missing_key_warning(envs: Sequence[str]) -> str:
    plural = len(envs) > 1
    return _MISSING_KEY_WARNING.format(
        a_chave="as" if plural else "a",
        chaves=_join_envs(envs),
        apareceu="apareceram" if plural else "apareceu",
    )


def check_guard(
    env: Mapping[str, str],
    repo: Path,
    config_path: Path | str | None = None,
) -> str | None:
    """A guarda da rodada: devolve a explicação quando falta algo; ``None`` libera.

    A chave exigida é a que o YAML de aliases indicado pede (padrão: o de
    produção, ``ANTHROPIC_API_KEY`` e ``ZAI_API_KEY`` da reserva; com
    ``--config config/litellm-claude.yaml``, ``ANTHROPIC_API_KEY``).
    """
    path = _resolve_config(repo, config_path if config_path is not None else DEFAULT_CONFIG)
    if env.get(ENV_NETWORK) != "1":
        return _network_warning(required_key_envs(path))
    from_file = _read_env_file(repo / ".env")
    missing = [
        name
        for name in required_key_envs(path)
        if not env.get(name) and not from_file.get(name)
    ]
    if missing:
        return _missing_key_warning(missing)
    return None


def _promote_env_file_keys(repo: Path, config_path: Path) -> None:
    """Repõe no ambiente as chaves do ``.env`` que o YAML indicado pede.

    O ``LlmClient`` lê ``os.environ``: uma variável vazia no ambiente não pode
    vencer a chave preenchida do arquivo, mas uma chave não vazia definida no
    ambiente continua tendo precedência.
    """
    from_file = _read_env_file(repo / ".env")
    for name in required_key_envs(config_path):
        if from_file.get(name) and not os.environ.get(name):
            os.environ[name] = from_file[name]


def write_results(
    outcomes: Sequence[PlanningOutcome],
    summary: EvalSummary,
    *,
    out_dir: Path,
    when: datetime,
    profile_label: str = "fictício",
    prompt_version: str = PROMPT_VERSION,
    progress_label: str | None = None,
    minutes: int = DEFAULT_MINUTES,
    cost_is_real: bool = False,
    config: str = DEFAULT_CONFIG,
) -> tuple[Path, Path]:
    """Grava ``<data>.json`` (detalhe) e ``<data>.md`` (resumo) em ``out_dir``.

    ``config`` (T-184) é o caminho do YAML de aliases da rodada, relativo à
    raiz do repo, e vai no campo ``config`` do ``.json`` e no resumo.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = when.strftime("%Y-%m-%dT%H-%M-%S")
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"
    models = sorted({outcome.model for outcome in outcomes if outcome.model})
    payload: dict[str, Any] = {
        "quando": when.isoformat(),
        "alias": ALIAS,
        "config": config,
        "prompt_version": prompt_version,
        "progresso": progress_label or "nenhum",
        "modelos": models,
        "perfil": profile_label,
        "minutos_por_sessao": minutes,
        "catalogo": Settings().catalog_path,
        "custo_real": cost_is_real,
        "resumo": summary.model_dump(),
        "planejamentos": [outcome.model_dump(mode="json") for outcome in outcomes],
    }
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    md_path.write_text(
        render_markdown(
            summary,
            when=when,
            models=models,
            profile_label=profile_label,
            prompt_version=prompt_version,
            progress_label=progress_label,
            minutes=minutes,
            cost_is_real=cost_is_real,
            config=config,
        ),
        encoding="utf-8",
    )
    return json_path, md_path


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("esperado um inteiro maior que zero")
    return value


def main(argv: Sequence[str] | None = None, *, out_dir: Path | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="planner_eval",
        description=(
            "Avaliação do planejador (T-027): taxa de planos válidos na 1ª tentativa, "
            "com o validador como oráculo."
        ),
    )
    parser.add_argument(
        "--n",
        type=_positive_int,
        default=DEFAULT_N,
        help=f"quantos planejamentos rodar (padrão: {DEFAULT_N})",
    )
    parser.add_argument(
        "--minutos",
        type=_positive_int,
        default=DEFAULT_MINUTES,
        help=f"minutos por sessão do perfil fictício (padrão: {DEFAULT_MINUTES}, o do perfil real)",
    )
    parser.add_argument(
        "--sem-bloqueio",
        action="store_true",
        dest="no_blocking",
        help=(
            "roda o mesmo perfil fictício com todas as restrições em bloqueia: false "
            "(nenhuma região é proibida no plano)"
        ),
    )
    parser.add_argument(
        "--config",
        dest="config",
        metavar="ARQUIVO",
        default=DEFAULT_CONFIG,
        help=(
            "YAML de aliases da rodada (padrão: o de produção, config/litellm.yaml); "
            "a chave exigida é a que esse arquivo pede (T-136)"
        ),
    )
    parser.add_argument(
        "--versao",
        dest="prompt_version",
        metavar="VERSAO",
        default=None,
        help=f"versão do prompt do planejador (padrão: {PROMPT_VERSION}), como «v5» ou «v6»",
    )
    parser.add_argument(
        "--progresso-ficticio",
        action="store_true",
        dest="fictional_progress",
        help=(
            "leva ao prompt o progresso fictício de 3 semanas (um exercício estagnado e uma "
            "sessão sempre na versão curta); o v5 e o v6 o leem"
        ),
    )
    args = parser.parse_args(argv)

    config_path = _resolve_config(REPO, args.config)
    if not config_path.is_file():
        print(
            f"O arquivo de configuração {config_path} não existe; confira o --config.\n"
            "Nada foi executado."
        )
        return 2
    warning = check_guard(os.environ, REPO, config_path)
    if warning is not None:
        print(warning)
        return 2
    config_label = _config_label(REPO, config_path)

    _promote_env_file_keys(REPO, config_path)
    # Preço no YAML indicado ⇒ o custo relatado é o real (crédito pago por
    # token); sem preço, segue sendo referência coberta pelo plano (P-05).
    cost_is_real = resolve(load_aliases(config_path), ALIAS).input_cost_per_token is not None
    label = profile_label(no_blocking=args.no_blocking)
    round_options: dict[str, Any] = {}
    if args.prompt_version is not None:
        round_options["prompt_version"] = args.prompt_version
    progress_label: str | None = None
    if args.fictional_progress:
        round_options["progress"] = fictional_progress_text()
        progress_label = PROGRESS_LABEL
    used_version = args.prompt_version if args.prompt_version is not None else PROMPT_VERSION
    outcomes = run_round(
        args.n,
        no_blocking=args.no_blocking,
        minutes=args.minutos,
        llm=LlmClient(config_path=config_path),
        **round_options,
    )
    summary = summarize(outcomes)
    destination = out_dir if out_dir is not None else RESULTS_DIR
    when = datetime.now(_TIMEZONE)
    json_path, md_path = write_results(
        outcomes,
        summary,
        out_dir=destination,
        when=when,
        profile_label=label,
        prompt_version=used_version,
        progress_label=progress_label,
        minutes=args.minutos,
        cost_is_real=cost_is_real,
        config=config_label,
    )

    print()
    print(
        render_markdown(
            summary,
            when=when,
            profile_label=label,
            models=sorted({outcome.model for outcome in outcomes if outcome.model}),
            prompt_version=used_version,
            progress_label=progress_label,
            minutes=args.minutos,
            cost_is_real=cost_is_real,
            config=config_label,
        )
    )
    print()
    print(f"Detalhe (JSON): {json_path}")
    print(f"Resumo (Markdown): {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
