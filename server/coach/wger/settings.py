"""Configuração do gateway: ``COACH_WGER_URL``, ``COACH_WGER_USER`` e ``COACH_WGER_PASSWORD``.

Os três vêm do ambiente (``.env`` do notebook, fora do git). Sem padrão para
segredo: a senha nasce ``None`` e o gateway recusa subir sem ela.
"""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class WgerSettings(BaseSettings):
    """Endereço e usuário do wger que o Coach usa."""

    model_config = SettingsConfigDict(env_prefix="COACH_WGER_")

    url: str | None = None
    user: str | None = None
    password: SecretStr | None = None
    timeout_seconds: float = 30.0
