"""``coach plano gerar`` (T-026): perfil + catálogo viram uma ``plan_version``.

O planejador é o de verdade (T-023) com respostas gravadas; o que se exige aqui é
a composição: snapshot do perfil em ``athlete_profile``, versão com status certo
e auditoria (modelo, prompt, tentativas) e um ``llm_call`` por chamada.
"""

import hashlib
import json
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest

from coach.catalog import Catalog
from coach.domain.plan import example_plan
from coach.planner.planner import PROMPT_VERSION
from coach.plans import GenerateResult, PlanError, generate_plan
from coach.profile.model import AthleteProfile
from coach.wger.errors import WgerError
from tests.plans.conftest import BASE_PROFILE, REPO, RESPONSES


def test_valid_plan_is_stored_proposto_with_model_prompt_and_attempts(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store,
    profile_yaml: str,
) -> None:
    result = generate_plan(profile, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml)

    assert isinstance(result, GenerateResult)
    assert result.ok is True
    version = store.get_version(result.version_id)
    assert version.status == "proposto"
    assert version.plan == example_plan()
    assert version.justification == example_plan().rationale
    assert version.llm_alias == "planner"
    assert version.llm_model == "zai/glm-5.3"
    assert version.prompt_version == PROMPT_VERSION
    assert version.attempts == 1
    assert version.reason is None


def test_summary_mentions_weeks_days_model_and_attempts(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store,
    profile_yaml: str,
) -> None:
    result = generate_plan(profile, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml)

    assert "6 voltas" in result.summary
    assert "3 treinos em sequência" in result.summary
    assert "zai/glm-5.3" in result.summary
    assert "1 tentativa" in result.summary


def test_generate_summary_lists_warnings(
    catalog: Catalog,
    llm: Callable[..., Any],
    store,
    profile_yaml: str,
) -> None:
    """T-087: plano proposto com aviso traz, depois do resumo, a seção «Avisos».

    Com 57 min por sessão, o Treino A do exemplo (≈59 min) passa do teto e fica
    na folga de 5%: o plano sai proposto com ``aviso.duracao``, que o resumo lista.
    """
    tighter = AthleteProfile.model_validate({**BASE_PROFILE, "minutos_por_sessao": 57})

    result = generate_plan(
        tighter, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml
    )

    assert result.ok is True
    assert "## Avisos" in result.summary
    assert "sessão do Treino A" in result.summary


def test_generate_summary_without_warnings_is_unchanged(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store,
    profile_yaml: str,
) -> None:
    """Guarda (T-087): sem avisos, o resumo é o de hoje, sem a seção «Avisos»."""
    result = generate_plan(
        profile, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml
    )

    assert result.ok is True
    assert "Avisos" not in result.summary


def test_profile_snapshot_is_saved_with_yaml_sha256(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store,
    profile_yaml: str,
) -> None:
    generate_plan(profile, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml)

    assert len(store.profiles) == 1
    yaml_sha256, data = store.profiles[0]
    assert yaml_sha256 == hashlib.sha256(profile_yaml.encode("utf-8")).hexdigest()
    assert data == profile.model_dump(mode="json")


def test_each_llm_call_is_recorded(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store,
    profile_yaml: str,
) -> None:
    result = generate_plan(profile, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml)

    records = store.calls.get(result.version_id, [])
    assert len(records) == 1
    record = records[0]
    assert record.alias == "planner"
    assert record.model == "zai/glm-5.3"
    assert record.ok is True
    assert (record.tokens_input, record.tokens_output) == (8803, 5356)


def test_validation_failure_is_stored_falhou_with_violations(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store,
    profile_yaml: str,
) -> None:
    result = generate_plan(
        profile,
        catalog,
        store=store,
        llm=llm("lixo", "lixo", "lixo"),
        yaml_text=profile_yaml,
    )

    assert result.ok is False
    version = store.get_version(result.version_id)
    assert version.status == "falhou"
    assert version.plan is None
    assert version.attempts == 3
    assert version.reason is not None
    assert "3 tentativas" in version.reason
    assert len(store.calls.get(result.version_id, [])) == 3
    assert "não passou" in result.summary


def test_incomplete_profile_fails_without_any_llm_call(
    catalog: Catalog, llm: Callable[..., Any], store, profile_yaml: str
) -> None:
    incomplete_profile = AthleteProfile.model_validate({"idade": 41})

    result = generate_plan(
        incomplete_profile, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml
    )

    assert result.ok is False
    version = store.get_version(result.version_id)
    assert version.status == "falhou"
    assert version.plan is None
    assert version.attempts == 0
    assert version.reason is not None
    assert "Perfil incompleto" in version.reason
    assert store.calls.get(result.version_id, []) == []


def test_generate_returns_a_usable_version_id(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store,
    profile_yaml: str,
) -> None:
    result = generate_plan(profile, catalog, store=store, llm=llm("valido"), yaml_text=profile_yaml)

    assert isinstance(result.version_id, UUID)
    assert store.get_version(result.version_id).status == "proposto"


def test_default_composition_loads_litellm_config_without_key_or_network(
    profile: AthleteProfile,
    catalog: Catalog,
    store,
    profile_yaml: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("COACH_LITELLM_CONFIG", str(REPO / "config" / "litellm.yaml"))
    monkeypatch.delenv("ZAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    fixture = json.loads((RESPONSES / "valido.json").read_text(encoding="utf-8"))["response"]
    calls: list[dict[str, Any]] = []

    def fake_completion(**kwargs: Any) -> Any:
        calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=fixture["text"]))],
            usage=SimpleNamespace(
                prompt_tokens=fixture["tokens_input"],
                completion_tokens=fixture["tokens_output"],
            ),
        )

    monkeypatch.setitem(sys.modules, "litellm", SimpleNamespace(completion=fake_completion))

    result = generate_plan(profile, catalog, store=store, yaml_text=profile_yaml)

    assert result.ok is True
    assert len(calls) == 1
    assert calls[0]["model"] == "anthropic/claude-opus-5-5"
    assert calls[0]["api_key"] is None
    version = store.get_version(result.version_id)
    assert version.status == "proposto"
    assert version.llm_model == "anthropic/claude-opus-5-5"
    assert len(store.calls.get(result.version_id, [])) == 1


def test_missing_litellm_config_fails_with_clear_error_and_saves_nothing(
    profile: AthleteProfile,
    catalog: Catalog,
    store,
    profile_yaml: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)

    with pytest.raises(PlanError, match=r"litellm\.yaml"):
        generate_plan(profile, catalog, store=store, yaml_text=profile_yaml)

    assert store.profiles == []
    assert store.versions == {}


class _BrokenWger:
    """O leitor do wger fora do ar: abre, e toda leitura falha (a fronteira)."""

    def __enter__(self) -> "_BrokenWger":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def get_routine(self, routine_id: int) -> Any:
        raise WgerError("wger fora do ar", status_code=503)

    def __getattr__(self, name: str) -> Any:
        raise WgerError("wger fora do ar", status_code=503)


def test_a_progress_read_failure_is_warned_through_the_project_log(
    profile: AthleteProfile,
    catalog: Catalog,
    llm: Callable[..., Any],
    store,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """T-155: a falha tolerada sai pelo logging, com o texto de sempre."""
    version_id = store.create_version(
        status="aprovado",
        plan=example_plan(),
        justification=None,
        llm_alias="planner",
        llm_model="zai/glm-5.3",
        prompt_version="v4",
        attempts=1,
        reason=None,
        athlete_profile_id=store.save_profile("x", {}),
    )
    store.activate(version_id, wger_routine_id=7)

    with caplog.at_level("WARNING"):
        result = generate_plan(
            profile,
            catalog,
            store=store,
            llm=llm("valido"),
            wger=_BrokenWger(),
            prompt_version="v5",
        )

    assert result.ok is True
    warnings = [record for record in caplog.records if record.levelname == "WARNING"]
    assert [record.getMessage() for record in warnings] == [
        "Aviso: não consegui ler o progresso do plano em vigor (WgerError: wger fora do ar). "
        "O plano sai sem o progresso: «Progresso indisponível nesta geração.»"
    ]
