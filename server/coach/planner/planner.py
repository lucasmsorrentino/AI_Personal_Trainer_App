"""Planejador do mesociclo (T-023): a IA propõe, o código valida.

``plan`` junta as peças: perfil (T-015), catálogo (T-016), prompt ``planner_v10``
(T-189, o padrão: parte do ``planner_v9`` e explica a ênfase do corpo do perfil;
as versões anteriores seguem disponíveis), camada de LLM (T-021) e validador em 3 camadas
(T-018, T-019, :mod:`coach.validation.pipeline`).

1. Perfil incompleto (``missing_fields``) é recusado **sem chamar o LLM** (RF-14).
2. O prompt leva só o contexto mínimo do perfil (``to_llm_context``: faixa etária, perfil de
   treino; nunca nome, e-mail, idade crua, altura ou exclusões) e o catálogo enxuto do que o perfil
   consegue fazer (``Catalog.available`` → ``compact_for_prompt``).
   O ``planner_v5`` ainda recebe ``$conhecimento`` (a base ``conhecimento_treino_v1``, inteira),
   ``$progresso`` (o texto pronto do ``progress``, ou a frase de sem histórico) e
   ``$limite_rationale`` (``RATIONALE_MAX_LENGTH``, do domínio).
3. A chamada pede o alias ``planner`` com o schema estrito do ``MesocyclePlan``.
4. A resposta passa pelo validador (``validate_with_warnings``, T-058/T-064); fora das regras, o
   prompt é renderizado de novo com as
   violações em ``$erros_anteriores`` e o LLM tenta outra vez — até ``MAX_ATTEMPTS`` (3) no total
   (spec § Limites que a IA não fura).
   Aviso (``aviso.*``) não reprova: só as ``violations`` mantêm o laço e, numa tentativa reprovada,
   o aviso acompanha as violações no prompt da correção; o plano aceito sai com os avisos da
   tentativa aceita em ``PlanResult.warnings`` (T-064).
   Prompt sem ``$erros_anteriores`` (``v6`` em diante, T-083) corrige em vez de refazer: o sistema é
   igual em toda tentativa e a nova tentativa manda a resposta recusada de volta (``assistant``) e
   o pedido de correção com as violações; resposta cortada ou sem JSON não volta.
   Resposta cortada no limite de tokens (``finish_reason == "length"``, T-072) nem chega ao
   validador: vira a violação ``schema.resposta_cortada`` — o pedido à IA é o plano mais enxuto,
   não conferir vírgulas.
5. Depois da última falha, devolve ``ok=False``, o plano anterior intacto, as violações de cada
   tentativa e um aviso em PT-BR — quando as 3 tentativas foram cortadas, o aviso aponta o limite
   de resposta do modelo (tokens de saída da última e o ``max_tokens`` do alias em
   ``config/litellm.yaml``). Falha do provedor (o ``LlmClient`` já tentou o fallback) para o
   laço na hora, com o mesmo desfecho.

Persistir ``plan_version`` e ``llm_call`` é da composição (T-026): o ``PlanResult`` traz tudo o
que ela precisa, inclusive um ``LlmCallRecord`` por chamada.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import datetime
from string import Template
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from coach import prompts
from coach.catalog.loader import Catalog
from coach.domain.plan import RATIONALE_MAX_LENGTH, MesocyclePlan
from coach.domain.rules import BalanceThresholds, PlanLimits
from coach.domain.violations import Violation
from coach.llm.client import LlmProviderError
from coach.llm.records import LlmCallRecord, LlmResponse
from coach.profile.llm_context import to_llm_context
from coach.profile.model import AthleteProfile, missing_fields
from coach.progress.text import NO_HISTORY_TEXT
from coach.validation.catalog_check import blocking_regions
from coach.validation.pipeline import ValidationContext, validate_with_warnings
from coach.validation.schema_check import JSON_INVALID, truncated_violation

MAX_ATTEMPTS = 3
"""Tentativas no total, a primeira incluída (spec: «até 3 vezes»)."""

ALIAS = "planner"
PROMPT_NAME = "planner"
PROMPT_VERSION = "v10"
KNOWLEDGE_NAME = "conhecimento_treino"
KNOWLEDGE_VERSION = "v1"
"""A base de conhecimento que os prompts até o ``planner_v7`` recebem inteira."""
KNOWLEDGE_VERSION_BY_PROMPT = {"v8": "v2", "v9": "v3", "v10": "v3"}
"""A base de cada prompt que não lê a ``v1``: o ``planner_v8`` lê a ``conhecimento_treino_v2``,
com a sequência de treinos e a volta (T-171); o ``planner_v9`` lê a ``v3``, com o superset de
antagonistas como forma preferida de encurtar a sessão (T-173); e o ``planner_v10`` segue na
``v3``, porque a ênfase do corpo (T-189) é regra do prompt e do validador, não da base. Mudar o
conteúdo da base pede um prompt novo."""
USER_MESSAGE = "Gere o MesocyclePlan completo."
CORRECTION_REQUEST = (
    "O validador recusou o plano acima. Corrija só o que está na lista abaixo. Mantenha igual "
    "todo o resto: dias, exercícios, ordem, séries, faixas, descansos, notas e justificativa. "
    "Devolva o plano completo, só o JSON."
)
"""O pedido de correção (prompts sem ``$erros_anteriores``, como o ``v6``): a lista de violações
segue este texto, na mesma mensagem do usuário."""
UNREADABLE_NOTE = (
    "A resposta anterior não pôde ser lida e foi descartada. Gere o plano completo de novo. "
    "Problema encontrado:"
)
"""No lugar do pedido de correção, quando a resposta recusada veio cortada ou sem ser JSON."""

_TIMEZONE = ZoneInfo("America/Sao_Paulo")


class LlmCompleter(Protocol):
    """O que o planejador usa do cliente de LLM (``LlmClient`` ou ``ReplayLlm``)."""

    def complete(
        self,
        alias: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None = None,
    ) -> LlmResponse: ...


class PlanResult(BaseModel):
    """O desfecho de um planejamento, com o que ``plan_version`` e ``llm_call`` pedem."""

    plan: MesocyclePlan | None = Field(
        description="O plano novo se ``ok``; senão, o anterior intacto (ou ``None``)."
    )
    ok: bool = Field(description="O plano novo passou nas 3 camadas.")
    attempts: int = Field(description="Chamadas ao LLM feitas (0 quando o perfil foi recusado).")
    violations: list[list[Violation]] = Field(
        description="As violações de cada tentativa, na ordem; a tentativa aceita traz lista vazia."
    )
    warnings: list[Violation] = Field(
        default_factory=list,
        description=(
            "Avisos (``aviso.*``) da tentativa aceita — a regra que foi dispensada; vazio quando "
            "não há aviso ou quando o plano não saiu."
        ),
    )
    prompt_version: str = Field(description="Versão do prompt usada (ex.: «v1»).")
    alias: str = Field(description="Alias de tarefa chamado (``planner``).")
    model: str | None = Field(
        description="Modelo real da última resposta recebida (pode ser o do fallback)."
    )
    calls: list[LlmCallRecord] = Field(description="Um registro por chamada ao LLM, na ordem.")
    warning: str | None = Field(default=None, description="Aviso em PT-BR quando ``ok`` é falso.")
    missing_fields: tuple[str, ...] = Field(
        default=(), description="Campos do perfil que faltam (RF-14); vazio = perfil completo."
    )


def plan(
    profile: AthleteProfile,
    catalog: Catalog,
    previous: MesocyclePlan | None = None,
    *,
    llm: LlmCompleter | None = None,
    progress: str | None = None,
    prompt_version: str | None = None,
) -> PlanResult:
    """Planeja o mesociclo do perfil; nunca devolve plano que não passou no validador.

    ``previous`` é o plano em vigor, devolvido intacto quando o novo não sai. ``llm`` é o cliente
    (padrão: ``LlmClient`` com ``config/litellm.yaml``); nos testes, respostas gravadas.
    ``progress`` é o texto pronto do progresso no plano em vigor (T-071, ``to_llm_text``);
    ``None`` vira a frase de sem histórico. Só os prompts com ``$progresso`` o leem.
    ``prompt_version`` escolhe a versão do prompt (padrão: ``PROMPT_VERSION``) e é a que o
    ``PlanResult`` registra.
    """
    version = prompt_version if prompt_version is not None else PROMPT_VERSION
    missing = missing_fields(profile)
    if missing:
        return _result(
            previous,
            version=version,
            attempts=0,
            violations=[],
            model=None,
            calls=[],
            warning=(
                "Perfil incompleto: preencha "
                + ", ".join(missing)
                + " no profile.yaml antes do primeiro plano. Nenhum plano novo foi gerado."
            ),
            missing=missing,
        )
    client = llm if llm is not None else _default_client()
    context = validation_context(profile, catalog)
    template = prompts.load(PROMPT_NAME, version)
    corrects_previous = "erros_anteriores" not in Template(template).get_identifiers()
    extras = _version_extras(template, progress, version)
    profile_text = profile_for_prompt(profile)
    catalog_text = catalog_for_prompt(profile, catalog)
    example_text = prompts.example_plan_text()
    schema = MesocyclePlan.model_json_schema()

    calls: list[LlmCallRecord] = []
    violations: list[list[Violation]] = []
    model: str | None = None
    previous_errors: list[Violation] = []
    refused_text: str | None = None
    cut_attempts = 0
    last_output_tokens = 0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        values = {
            "perfil": profile_text,
            "catalogo": catalog_text,
            "plano_exemplo": example_text,
            **extras,
        }
        if corrects_previous:
            system = prompts.render(template, **values)
            messages = _correction_messages(system, previous_errors, refused_text)
        else:
            system = prompts.render(
                template, erros_anteriores=errors_for_prompt(previous_errors), **values
            )
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": USER_MESSAGE},
            ]
        start = time.perf_counter()
        try:
            response = client.complete(ALIAS, messages, schema)
        except Exception as error:
            original = error.original if isinstance(error, LlmProviderError) else error
            calls.append(_failed_record(error, time.perf_counter() - start))
            violations.append([])
            return _result(
                previous,
                version=version,
                attempts=attempt,
                violations=violations,
                model=model,
                calls=calls,
                warning=(
                    f"O provedor de IA falhou na tentativa {attempt} de {MAX_ATTEMPTS} "
                    f"({type(original).__name__}). {_kept(previous)}"
                ),
            )
        model = response.model
        calls.append(_record(response))
        if response.finish_reason == "length":
            cut_attempts += 1
            last_output_tokens = response.tokens_output
            carried = [truncated_violation()]
            refused_text = None
        else:
            outcome = validate_with_warnings(response.text, context)
            if outcome.plan is not None:
                violations.append([])
                return _result(
                    outcome.plan,
                    version=version,
                    ok=True,
                    attempts=attempt,
                    violations=violations,
                    model=model,
                    calls=calls,
                    warnings=outcome.warnings,
                )
            carried = [*outcome.violations, *outcome.warnings]
            is_json = all(violation.code != JSON_INVALID for violation in outcome.violations)
            refused_text = response.text if is_json else None
        violations.append(carried)
        previous_errors = carried
    if cut_attempts == MAX_ATTEMPTS:
        warning = (
            f"O plano novo não coube no limite de resposta do modelo: as {MAX_ATTEMPTS} "
            f"tentativas pararam no limite de tamanho antes de fechar o JSON. A última veio "
            f"com {last_output_tokens} tokens de saída; o limite é o max_tokens do alias "
            f"{ALIAS} em config/litellm.yaml. {_kept(previous)}"
        )
    else:
        warning = (
            f"O plano novo não passou na validação depois de {MAX_ATTEMPTS} tentativas. "
            f"{_kept(previous)}"
        )
    return _result(
        previous,
        version=version,
        attempts=MAX_ATTEMPTS,
        violations=violations,
        model=model,
        calls=calls,
        warning=warning,
    )


def validation_context(profile: AthleteProfile, catalog: Catalog) -> ValidationContext:
    """O contexto do validador vindo do perfil completo, com as sobrescritas de limites."""
    assert profile.minutos_por_sessao is not None, "perfil incompleto: confira missing_fields"
    return ValidationContext(
        catalog=catalog,
        session_minutes=profile.minutos_por_sessao,
        equipment=profile.equipamentos,
        restricted_regions=blocking_regions(profile.restricoes),
        excluded=profile.exercicios_excluidos,
        thresholds=profile.balance_thresholds or BalanceThresholds(),
        limits=profile.plan_limits or PlanLimits(),
        experience=profile.experiencia,
        emphasis=profile.enfase,
    )


def profile_for_prompt(profile: AthleteProfile) -> str:
    """O ``$perfil``: só o contexto mínimo (``to_llm_context``), como JSON legível."""
    return json.dumps(to_llm_context(profile), ensure_ascii=False, indent=2)


def catalog_for_prompt(profile: AthleteProfile, catalog: Catalog) -> str:
    """O ``$catalogo``: uma linha JSON enxuta por exercício que o perfil consegue fazer.

    Sai o que pede equipamento que falta, o que carrega região bloqueada (restrição
    com ``bloqueia=True``; a que só avisa deixa os exercícios da região no prompt,
    para treinar com cuidado e prevenir — T-050) e o excluído — sem dizer ao LLM
    qual equipamento, região ou exclusão motivou a saída.
    """
    available = catalog.available(
        profile.equipamentos,
        blocking_regions(profile.restricoes),
        profile.exercicios_excluidos,
    )
    return "\n".join(entry.model_dump_json() for entry in Catalog(available).compact_for_prompt())


def _version_extras(template: str, progress: str | None, version: str) -> dict[str, str]:
    """Os valores que só alguns prompts pedem: conhecimento, progresso e limite da ``rationale``.

    Cada um só entra se o template tem o placeholder (``render`` recusa valor sobrando), então o
    v4 segue sem eles e o v5 recebe os três.
    """
    wanted = set(Template(template).get_identifiers())
    values: dict[str, Callable[[], str]] = {
        "conhecimento": lambda: prompts.load(
            KNOWLEDGE_NAME, KNOWLEDGE_VERSION_BY_PROMPT.get(version, KNOWLEDGE_VERSION)
        ),
        "progresso": lambda: progress if progress is not None else NO_HISTORY_TEXT,
        "limite_rationale": lambda: str(RATIONALE_MAX_LENGTH),
    }
    return {name: make() for name, make in values.items() if name in wanted}


def reads_progress(prompt_version: str | None = None) -> bool:
    """O prompt dessa versão lê o progresso (tem ``$progresso``)? Quem chama decide se o busca."""
    version = prompt_version if prompt_version is not None else PROMPT_VERSION
    template = prompts.load(PROMPT_NAME, version)
    return "progresso" in Template(template).get_identifiers()


def _correction_messages(
    system: str, previous_errors: list[Violation], refused_text: str | None
) -> list[dict[str, str]]:
    """As mensagens da tentativa nos prompts que corrigem o plano anterior (``v6`` em diante).

    1ª tentativa: ``[system, user]``. Depois de uma resposta lida como JSON e recusada: a
    resposta volta como ``assistant`` e o ``user`` pede a correção, só com o que reprova (aviso
    não entra). Depois de uma resposta cortada ou que não é JSON, o texto quebrado não volta: a
    mensagem do usuário ganha a frase de que ela não pôde ser lida e a violação.
    """
    messages = [{"role": "system", "content": system}, {"role": "user", "content": USER_MESSAGE}]
    if not previous_errors:
        return messages
    failing = [v for v in previous_errors if not v.code.startswith("aviso.")]
    listed = errors_for_prompt(failing)
    if refused_text is None:
        messages[1]["content"] = f"{USER_MESSAGE}\n\n{UNREADABLE_NOTE}\n{listed}"
        return messages
    request = f"{CORRECTION_REQUEST}\n\n{listed}"
    return [
        *messages,
        {"role": "assistant", "content": refused_text},
        {"role": "user", "content": request},
    ]


def errors_for_prompt(violations: list[Violation]) -> str:
    """O ``$erros_anteriores``: uma linha por violação (caminho, mensagem e código); vazio na 1ª."""
    return "\n".join(f"- {violation}" for violation in violations)


def _result(
    plan_: MesocyclePlan | None,
    *,
    version: str,
    attempts: int,
    violations: list[list[Violation]],
    model: str | None,
    calls: list[LlmCallRecord],
    ok: bool = False,
    warning: str | None = None,
    missing: tuple[str, ...] = (),
    warnings: list[Violation] | None = None,
) -> PlanResult:
    return PlanResult(
        plan=plan_,
        ok=ok,
        attempts=attempts,
        violations=violations,
        warnings=list(warnings or []),
        prompt_version=version,
        alias=ALIAS,
        model=model,
        calls=calls,
        warning=warning,
        missing_fields=missing,
    )


def _kept(previous: MesocyclePlan | None) -> str:
    if previous is None:
        return "Ainda não há plano anterior; nada mudou."
    return "O plano anterior continua valendo."


def _record(response: LlmResponse) -> LlmCallRecord:
    """O registro de uma chamada que voltou (válida ou não para o validador)."""
    return LlmCallRecord(
        alias=ALIAS,
        model=response.model,
        ok=True,
        latency_s=response.latency_s,
        tokens_input=response.tokens_input,
        tokens_output=response.tokens_output,
        cost_usd=response.cost_usd,
        text=response.text,
        finished_at=datetime.now(_TIMEZONE),
    )


def _failed_record(error: Exception, latency_s: float) -> LlmCallRecord:
    """O registro de uma chamada que o provedor não atendeu (timeout, erro, limite).

    Vinda do ``LlmClient``, a exceção é ``LlmProviderError`` e traz o modelo real
    da última tentativa — o do fallback, quando foi ele o último a falhar; o erro
    gravado é sempre o do transporte original. Exceção de outro cliente mantém
    ``model=None``.
    """
    if isinstance(error, LlmProviderError):
        model, original = error.model, error.original
    else:
        model, original = None, error
    return LlmCallRecord(
        alias=ALIAS,
        model=model,
        ok=False,
        error=f"{type(original).__name__}: {original}",
        latency_s=latency_s,
        finished_at=datetime.now(_TIMEZONE),
    )


def _default_client() -> LlmCompleter:
    from coach.llm.client import LlmClient  # import tardio: só a chamada real precisa

    return LlmClient()
