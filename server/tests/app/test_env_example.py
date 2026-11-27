"""Contrato do template .env.example: variáveis do Coach/wger e backup sem expor segredos."""

import re
from pathlib import Path

from coach.wger.settings import WgerSettings

_RAIZ = Path(__file__).resolve().parents[2]
_ENV_EXAMPLE = _RAIZ / ".env.example"

_NOMES_BACKUP_ESPERADOS = {
    "BACKUP_AGE_RECIPIENT",
    "BACKUP_RCLONE_REMOTE",
    "BACKUP_RCLONE_CONFIG",
    "BACKUP_AGE_KEY_DIR",
    "BACKUP_HORA",
    "BACKUP_RETENTION_DAYS",
}

_PADROES_BACKUP = {
    "BACKUP_AGE_KEY_DIR": "./backup/keys",
    "BACKUP_HORA": "02:00",
    "BACKUP_RETENTION_DAYS": "30",
}


def _linhas() -> list[str]:
    assert _ENV_EXAMPLE.is_file(), f"{_ENV_EXAMPLE} não encontrado"
    return _ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()


def _variaveis_ativas() -> dict[str, str]:
    """Retorna variáveis ativas (não comentadas) no formato NOME -> VALOR."""
    resultado: dict[str, str] = {}
    for linha in _linhas():
        linha_strip = linha.strip()
        if not linha_strip or linha_strip.startswith("#"):
            continue
        if "=" in linha_strip:
            nome, _, valor = linha_strip.partition("=")
            resultado[nome.strip()] = valor.strip()
    return resultado


def _variaveis_comentadas() -> dict[str, str]:
    """Retorna variáveis comentadas (#VAR=val ou # VAR=val) no formato NOME -> VALOR."""
    resultado: dict[str, str] = {}
    for linha in _linhas():
        linha_strip = linha.strip()
        if not linha_strip.startswith("#"):
            continue
        conteudo = linha_strip.lstrip("#").strip()
        if "=" in conteudo:
            nome, _, valor = conteudo.partition("=")
            nome = nome.strip()
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", nome):
                resultado[nome] = valor.strip()
    return resultado


def test_wger_settings_names_appear_in_env_example() -> None:
    """Todo nome lido por coach/wger/settings.py aparece ativo no .env.example."""
    prefixo = WgerSettings.model_config.get("env_prefix", "COACH_WGER_")
    esperados = {f"{prefixo}{campo.upper()}" for campo in ("url", "user", "password")}

    ativas = _variaveis_ativas()
    faltando = esperados - set(ativas.keys())
    assert not faltando, f"nomes do coach/wger faltando no .env.example: {sorted(faltando)}"


def test_wger_credentials_and_url_have_no_value() -> None:
    """COACH_WGER_USER, COACH_WGER_PASSWORD e COACH_WGER_URL não trazem valor no template."""
    ativas = _variaveis_ativas()
    for nome in ("COACH_WGER_USER", "COACH_WGER_PASSWORD", "COACH_WGER_URL"):
        assert nome in ativas, f"{nome} ausente nas variáveis ativas do .env.example"
        assert ativas[nome] == "", (
            f"{nome} não deve trazer valor no .env.example (encontrado: {ativas[nome]!r})"
        )


def test_wger_credentials_have_runbook_comment() -> None:
    """Comentário curto indica que usuário/senha do wger do Coach são criados no runbook."""
    texto = _ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "COACH_WGER_USER" in texto
    # Procura comentário contextualizando as credenciais com o runbook
    linhas = _linhas()
    indice_user = next(
        i for i, linha in enumerate(linhas) if linha.strip().startswith("COACH_WGER_USER=")
    )
    bloco_comentarios = " ".join(linhas[max(0, indice_user - 3) : indice_user]).lower()
    assert "runbook" in bloco_comentarios, (
        "esperava comentário citando o runbook nas credenciais do wger do Coach"
    )


def test_x_forwarded_proto_header_set_ativo_com_comentario() -> None:
    """O template declara X_FORWARDED_PROTO_HEADER_SET=True e explica o porquê.

    O `tailscale serve` termina o HTTPS e repassa `X-Forwarded-Proto` ao nginx;
    sem a variável o Django não confia no cabeçalho e o DRF monta a paginação
    com http:// (o app mostra «wrong pagination links»).
    """
    ativas = _variaveis_ativas()
    assert ativas.get("X_FORWARDED_PROTO_HEADER_SET") == "True", (
        "sem X_FORWARDED_PROTO_HEADER_SET=True o wger ignora o X-Forwarded-Proto "
        "do proxy e a paginação da API sai com http://"
    )
    linhas = _linhas()
    indice = next(
        i
        for i, linha in enumerate(linhas)
        if linha.startswith("X_FORWARDED_PROTO_HEADER_SET=")
    )
    comentario = " ".join(linhas[max(0, indice - 2) : indice]).lower()
    assert "tailscale serve" in comentario, (
        "o comentário deve dizer que o tailscale serve termina o HTTPS"
    )
    assert "x-forwarded-proto" in comentario, (
        "o comentário deve dizer que o cabeçalho X-Forwarded-Proto é repassado"
    )
    assert "http://" in comentario, (
        "o comentário deve dizer que sem a variável a paginação sai com http://"
    )


def test_backup_settings_names_appear_in_env_example() -> None:
    """Todo BACKUP_* usado pelos scripts de backup aparece no .env.example (ativo ou comentado)."""
    todos_nomes = set(_variaveis_ativas().keys()) | set(_variaveis_comentadas().keys())
    faltando = _NOMES_BACKUP_ESPERADOS - todos_nomes
    assert not faltando, f"nomes de backup faltando no .env.example: {sorted(faltando)}"


def test_optional_backup_settings_are_commented_with_defaults() -> None:
    """Ajustes opcionais do backup estão comentados com seus valores padrão."""
    comentadas = _variaveis_comentadas()
    ativas = _variaveis_ativas()

    for nome, padrao_esperado in _PADROES_BACKUP.items():
        assert nome not in ativas, (
            f"{nome} é opcional e deveria estar comentado no .env.example, mas está ativo"
        )
        assert nome in comentadas, (
            f"{nome} deveria aparecer comentado no .env.example com default {padrao_esperado}"
        )
        assert comentadas[nome] == padrao_esperado, (
            f"{nome} comentado com valor inesperado: esperava {padrao_esperado}, "
            f"obteve {comentadas[nome]}"
        )
