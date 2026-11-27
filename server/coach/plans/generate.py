"""``coach plano gerar`` (T-026): o planejamento vira uma versão de plano.

Carrega perfil e catálogo, grava o snapshot do perfil em ``athlete_profile``,
roda o planejador (T-023), grava a ``plan_version`` — ``proposto`` quando o
plano passa nas 3 camadas, ``falhou`` com as violações quando não — e um
``llm_call`` por chamada.

Progresso (T-073): com um prompt que lê o progresso (``planner_v5``), o plano aprovado em
vigor vira o texto do T-071 (``active_progress_text``) e vai ao planejador. Ler o progresso
nunca impede gerar: se a leitura do wger falhar, a geração segue com «Progresso indisponível
nesta geração.» e um aviso no log do projeto.

Privacidade: o snapshot do perfil guarda o ``AthleteProfile`` já saneado (o
loader descarta nome, e-mail e afins) e do YAML fica só o ``sha256``.
"""

import logging
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from types import TracebackType
from typing import Any, Protocol
from uuid import UUID

from coach.catalog.loader import Catalog
from coach.domain.plan import MesocyclePlan
from coach.planner.planner import LlmCompleter, PlanResult, plan, reads_progress
from coach.plans.show import calendar_estimate, format_workouts, warnings_section
from coach.plans.store import PlanError, PlanStore
from coach.profile.model import AthleteProfile
from coach.progress import NO_HISTORY_TEXT, ProgressReader, active_progress_text

_LOGGER = logging.getLogger(__name__)

PROGRESS_UNAVAILABLE_TEXT = "Progresso indisponível nesta geração."
"""O que a IA lê no lugar do progresso quando a leitura do wger falha."""


class ProgressWger(ProgressReader, Protocol):
    """O leitor do wger do progresso, como o ``WgerClient``: abre e fecha a conexão."""

    def __enter__(self) -> Any: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
        /,
    ) -> None: ...


@dataclass(frozen=True)
class GenerateResult:
    """O desfecho de um ``coach plano gerar``."""

    version_id: UUID
    ok: bool
    summary: str


def generate_plan(
    profile: AthleteProfile,
    catalog: Catalog,
    *,
    store: PlanStore,
    llm: LlmCompleter | None = None,
    yaml_text: str = "",
    litellm_config: Path | str | None = None,
    wger: ProgressWger | None = None,
    prompt_version: str | None = None,
) -> GenerateResult:
    """Gera o mesociclo do perfil e grava tudo o que a auditoria pede.

    ``yaml_text`` é o conteúdo do ``profile.yaml``: vira o ``yaml_sha256`` do
    snapshot do perfil. ``llm`` é o cliente (padrão: o ``LlmClient`` real,
    carregado antes de escrever no banco). ``wger`` é o leitor do progresso (padrão: o
    ``WgerClient`` das variáveis ``COACH_WGER_*``, aberto só quando há plano aprovado e o
    prompt lê o progresso). ``prompt_version`` escolhe a versão do prompt do planejador.
    """
    client = _resolve_llm(llm, litellm_config)
    profile_id = store.save_profile(
        sha256(yaml_text.encode("utf-8")).hexdigest(), profile.model_dump(mode="json")
    )
    progress = _progress_text(prompt_version, store, catalog, wger)
    result = plan(profile, catalog, llm=client, progress=progress, prompt_version=prompt_version)
    if result.ok and result.plan is not None:
        version_id = store.create_version(
            status="proposto",
            plan=result.plan,
            justification=result.plan.rationale,
            llm_alias=result.alias,
            llm_model=result.model or "",
            prompt_version=result.prompt_version,
            attempts=result.attempts,
            reason=None,
            athlete_profile_id=profile_id,
        )
        summary = _summary_ok(result.plan, result, catalog, profile.treinos_por_semana)
    else:
        version_id = store.create_version(
            status="falhou",
            plan=None,
            justification=None,
            llm_alias=result.alias,
            llm_model=result.model or "",
            prompt_version=result.prompt_version,
            attempts=result.attempts,
            reason=_failure_reason(result),
            athlete_profile_id=profile_id,
        )
        summary = f"O plano novo não passou: {_failure_reason(result)}"
    store.save_calls(version_id, result.calls)
    return GenerateResult(version_id=version_id, ok=result.ok, summary=summary)


def _progress_text(
    prompt_version: str | None,
    store: PlanStore,
    catalog: Catalog,
    wger: ProgressWger | None,
) -> str | None:
    """O texto do progresso para o prompt; ``None`` quando a versão do prompt não o lê.

    Sem plano aprovado, é a frase de sem histórico e o wger nem é aberto. Qualquer falha na
    leitura vira «Progresso indisponível nesta geração.» e um aviso no log: a geração segue.
    """
    if not reads_progress(prompt_version):
        return None
    try:
        active = store.active_version()
        if active is None or active.plan is None or active.wger_routine_id is None:
            return NO_HISTORY_TEXT
        reader = wger if wger is not None else _default_wger()
        with reader:
            return active_progress_text(reader, store, catalog)
    except Exception as error:  # ler o progresso nunca impede gerar
        _LOGGER.warning(
            "Aviso: não consegui ler o progresso do plano em vigor (%s: %s). "
            "O plano sai sem o progresso: «%s»",
            type(error).__name__,
            error,
            PROGRESS_UNAVAILABLE_TEXT,
        )
        return PROGRESS_UNAVAILABLE_TEXT


def _default_wger() -> ProgressWger:
    from coach.wger import WgerClient

    return WgerClient.from_settings()


def _resolve_llm(
    llm: LlmCompleter | None, litellm_config: Path | str | None
) -> LlmCompleter:
    """Carrega o ``LlmClient`` padrão antes de gravar no banco."""
    if llm is not None:
        return llm
    from coach.llm.client import LlmClient
    from coach.settings import Settings

    config_path = (
        Path(litellm_config)
        if litellm_config is not None
        else Path(Settings().litellm_config)
    )
    try:
        return LlmClient(config_path)
    except (OSError, ValueError) as error:
        raise PlanError(
            f"não consegui carregar a configuração do LiteLLM em «{config_path}»: {error}"
        ) from error


def _summary_ok(
    plan_: MesocyclePlan, result: PlanResult, catalog: Catalog, workouts_per_week: int | None
) -> str:
    attempts = f"{result.attempts} tentativa" + ("s" if result.attempts != 1 else "")
    estimate = (
        "" if workouts_per_week is None else calendar_estimate(plan_, workouts_per_week) + " "
    )
    summary = (
        f"Plano proposto: {plan_.total_weeks} voltas "
        f"({plan_.progression_weeks} de progressão + 1 de recalibração), "
        f"{len(plan_.days)} treinos em sequência ({format_workouts(plan_)}). {estimate}"
        f"Modelo {result.model}, prompt {result.prompt_version}, {attempts}."
    )
    section = warnings_section(result.warnings, plan_, catalog)
    return f"{summary}\n\n{section}" if section else summary


def _failure_reason(result: PlanResult) -> str:
    """O aviso do planejador com cada violação numerada pela tentativa."""
    lines = [result.warning or "O planejamento não chegou a um plano."]
    for index, violations in enumerate(result.violations, 1):
        for violation in violations:
            lines.append(f"Tentativa {index}: {violation}")
    return "\n".join(lines)

