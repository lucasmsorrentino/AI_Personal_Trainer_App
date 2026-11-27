"""Configuração do Coach: variáveis ``COACH_*`` do ambiente com padrões seguros.

Segredo não tem padrão: ``COACH_DATABASE_URL`` nasce ``None`` e só existe no
notebook (``.env`` fora do git), injetado pelo compose.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração lida do ambiente com o prefixo ``COACH_``."""

    model_config = SettingsConfigDict(env_prefix="COACH_")

    database_url: str | None = None
    wger_url: str | None = None
    profile_path: str = "/run/coach/profile.yaml"
    catalog_path: str = "catalog/exercises.yaml"
    litellm_config: str = "config/litellm.yaml"
    log_level: str = "INFO"
