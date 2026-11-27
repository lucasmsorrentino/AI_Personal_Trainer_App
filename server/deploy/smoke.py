#!/usr/bin/env python3
"""Smoke da stack do notebook: wger, PowerSync e Coach.

Confere o que o critério da F0 precisa: a API do wger em ``/api/v2/``, o PowerSync
vivo em ``/probes/liveness`` e o Coach em ``/health``. A porta do Coach é publicada
pelo compose só no loopback do host e exposta ao tailnet pelo ``tailscale serve``:
com ``--coach-url`` a checagem dele é pela URL pública; sem a flag, roda dentro do
compose, com ``docker compose exec``. Sai com ``0`` somente quando os três passam;
qualquer falha sai com código diferente de zero.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

TIMEOUT_SEGUNDOS = 10.0

_SCRIPT_COACH = (
    "import urllib.request;"
    "print(urllib.request.urlopen('http://localhost:8080/health', timeout=5)"
    ".read().decode())"
)


def portas_do_env(caminho: Path) -> dict[str, str]:
    """Lê ``WGER_HTTP_PORT`` e ``POWERSYNC_HTTP_PORT`` do ``.env``, se ele existir."""
    portas = {"WGER_HTTP_PORT": "8081", "POWERSYNC_HTTP_PORT": "8082"}
    if not caminho.is_file():
        return portas
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        nome, sep, valor = linha.partition("=")
        if sep and nome.strip() in portas and valor.strip():
            portas[nome.strip()] = valor.strip()
    return portas


def http_ok(url: str) -> tuple[bool, str]:
    """Faz GET na URL e devolve (passou, descrição do resultado)."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SEGUNDOS) as resposta:
            corpo = resposta.read(512).decode("utf-8", errors="replace").strip()
            return resposta.status == 200, f"HTTP {resposta.status} {corpo[:72]}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except OSError as exc:
        return False, f"{type(exc).__name__}: {exc}"


def projeto_padrao() -> str:
    """Nome de projeto do docker compose: diretório atual, minúsculo e normalizado."""
    nome = Path.cwd().name.lower()
    return re.sub(r"[^a-z0-9_-]", "", nome) or "personal-server"


def saude_coach(projeto: str) -> tuple[bool, str]:
    """Confere o ``/health`` do Coach de dentro da rede do compose."""
    comando = [
        "docker",
        "compose",
        "-p",
        projeto,
        "exec",
        "-T",
        "coach",
        "python",
        "-c",
        _SCRIPT_COACH,
    ]
    processo = subprocess.run(comando, capture_output=True, text=True, check=False)
    if processo.returncode != 0:
        linhas = (processo.stderr or processo.stdout).strip().splitlines()
        return False, linhas[-1] if linhas else f"exit {processo.returncode}"
    try:
        status = json.loads(processo.stdout)["status"]
    except (KeyError, json.JSONDecodeError):
        return False, f"resposta inesperada: {processo.stdout.strip()[:72]!r}"
    return status == "ok", f"status {status}"


def saude_coach_http(url: str) -> tuple[bool, str]:
    """Confere o ``/health`` do Coach pela URL pública (tailscale serve).

    Usado quando o smoke roda de outra máquina do tailnet, sem acesso ao
    ``docker compose`` do notebook.
    """
    url_saude = f"{url.rstrip('/')}/health"
    try:
        with urllib.request.urlopen(url_saude, timeout=TIMEOUT_SEGUNDOS) as resposta:
            corpo = resposta.read(512).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except OSError as exc:
        return False, f"{type(exc).__name__}: {exc}"
    try:
        status = json.loads(corpo)["status"]
    except (KeyError, json.JSONDecodeError):
        return False, f"resposta inesperada: {corpo.strip()[:72]!r}"
    return status == "ok", f"status {status}"


def main(argv: list[str] | None = None) -> int:
    """Roda as três checagens e devolve 0 só se todas passarem."""
    portas = portas_do_env(Path(".env"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project",
        default=projeto_padrao(),
        help="projeto do docker compose em que o Coach roda (default: %(default)s)",
    )
    parser.add_argument(
        "--wger-url",
        default=f"http://127.0.0.1:{portas['WGER_HTTP_PORT']}",
        help="URL base do wger (default: %(default)s)",
    )
    parser.add_argument(
        "--powersync-url",
        default=f"http://127.0.0.1:{portas['POWERSYNC_HTTP_PORT']}",
        help="URL base do PowerSync (default: %(default)s)",
    )
    parser.add_argument(
        "--coach-url",
        default=None,
        help=(
            "URL base pública do Coach (ex.: https://<fqdn>:10000). Sem ela, o "
            "/health é checado com docker compose exec no próprio notebook"
        ),
    )
    args = parser.parse_args(argv)

    checagens: list[tuple[str, str, bool, str]] = []

    passou, detalhe = http_ok(f"{args.wger_url}/api/v2/")
    checagens.append(("wger", f"{args.wger_url}/api/v2/", passou, detalhe))

    passou, detalhe = http_ok(f"{args.powersync_url}/probes/liveness")
    checagens.append(("powersync", f"{args.powersync_url}/probes/liveness", passou, detalhe))

    if args.coach_url:
        passou, detalhe = saude_coach_http(args.coach_url)
        checagens.append(("coach", f"{args.coach_url}/health", passou, detalhe))
    else:
        passou, detalhe = saude_coach(args.project)
        checagens.append((f"coach (projeto {args.project})", "/health", passou, detalhe))

    falhas = 0
    for nome, alvo, passou, detalhe in checagens:
        estado = "OK    " if passou else "FALHOU"
        print(f"{estado} {nome:32} {alvo:48} {detalhe}")
        falhas += 0 if passou else 1

    if falhas:
        print(f"\nsmoke: {falhas} de {len(checagens)} checagens falharam")
        return 1
    print("\nsmoke: todos os serviços responderam")
    return 0


if __name__ == "__main__":
    sys.exit(main())
