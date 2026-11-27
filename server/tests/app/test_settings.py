"""Contrato da configuração: padrões seguros das ``COACH_*`` e sobrescrita por ambiente."""

import pytest

from coach.settings import Settings

_ENVS = (
    "COACH_DATABASE_URL",
    "COACH_WGER_URL",
    "COACH_PROFILE_PATH",
    "COACH_CATALOG_PATH",
    "COACH_LITELLM_CONFIG",
    "COACH_LOG_LEVEL",
)


def test_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    for nome in _ENVS:
        monkeypatch.delenv(nome, raising=False)

    padrao = Settings()
    assert padrao.profile_path == "/run/coach/profile.yaml"
    assert padrao.catalog_path == "catalog/exercises.yaml"
    assert padrao.litellm_config == "config/litellm.yaml"
    assert padrao.log_level == "INFO"
    assert padrao.database_url is None, "o banco pode carregar segredo: não pode ter padrão"
    assert padrao.wger_url is None

    monkeypatch.setenv("COACH_DATABASE_URL", "postgresql://coach:segredo@db:5432/coach")
    monkeypatch.setenv("COACH_WGER_URL", "http://wger:8000")
    monkeypatch.setenv("COACH_PROFILE_PATH", "/tmp/perfil.yaml")
    monkeypatch.setenv("COACH_CATALOG_PATH", "/tmp/catalogo.yaml")
    monkeypatch.setenv("COACH_LITELLM_CONFIG", "/tmp/litellm.yaml")
    monkeypatch.setenv("COACH_LOG_LEVEL", "debug")

    sobrescrita = Settings()
    assert sobrescrita.database_url == "postgresql://coach:segredo@db:5432/coach"
    assert sobrescrita.wger_url == "http://wger:8000"
    assert sobrescrita.profile_path == "/tmp/perfil.yaml"
    assert sobrescrita.catalog_path == "/tmp/catalogo.yaml"
    assert sobrescrita.litellm_config == "/tmp/litellm.yaml"
    assert sobrescrita.log_level == "debug"
