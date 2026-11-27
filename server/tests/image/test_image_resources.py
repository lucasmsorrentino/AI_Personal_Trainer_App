"""Testes da imagem Docker do Coach e regras do .dockerignore (T-059).

Verifica que os recursos necessários em tempo de execução (catálogo,
configuração do LiteLLM e prompts versionados) estão presentes na imagem
construída com dono coach, e que o .dockerignore preserva o isolamento de
arquivos de ambiente (.env e .env.*).
"""

from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _read_dockerignore_lines() -> list[str]:
    """Retorna as linhas não vazias e sem comentários do .dockerignore."""
    dockerignore_path = _REPO_ROOT / ".dockerignore"
    lines = dockerignore_path.read_text(encoding="utf-8").splitlines()
    return [
        line.strip()
        for line in lines
        if line.strip() and not line.strip().startswith("#")
    ]


def test_dockerignore_excludes_env_files() -> None:
    """O .dockerignore continua excluindo .env e .env.* sem exceções de negação."""
    rules = _read_dockerignore_lines()

    # Confere presença explícita dos padrões de bloqueio
    assert ".env" in rules, ".dockerignore precisa conter a regra '.env'"
    assert ".env.*" in rules, ".dockerignore precisa conter a regra '.env.*'"

    # Nenhuma regra de negação pode reintroduzir arquivos .env
    negations = [rule for rule in rules if rule.startswith("!")]
    for negation in negations:
        pattern = negation.lstrip("!")
        assert not fnmatch.fnmatch(".env", pattern), (
            f"Regra {negation} reintroduz .env"
        )
        assert not fnmatch.fnmatch(".env.local", pattern), (
            f"Regra {negation} reintroduz .env.local"
        )
        assert not fnmatch.fnmatch(".env.production", pattern), (
            f"Regra {negation} reintroduz .env.production"
        )
        assert not fnmatch.fnmatch(".env.example", pattern), (
            f"Regra {negation} reintroduz .env.example"
        )


def test_dockerignore_explicit_exceptions() -> None:
    """O .dockerignore possui exceções explícitas (!...) para recursos da imagem."""
    rules = _read_dockerignore_lines()

    assert "!catalog/exercises.yaml" in rules, (
        ".dockerignore precisa permitir '!catalog/exercises.yaml'"
    )
    assert "!config/litellm.yaml" in rules, (
        ".dockerignore precisa permitir '!config/litellm.yaml'"
    )
    assert "!prompts/*.md" in rules, (
        ".dockerignore precisa permitir '!prompts/*.md'"
    )


@pytest.mark.docker
def test_image_resources_and_cli() -> None:
    """A imagem real contém catálogo, config e prompts sob /app com dono coach."""
    tag = "personal-server:t-059-test"

    build_result = subprocess.run(
        ["docker", "build", "-t", tag, "."],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )
    assert build_result.returncode == 0, f"Falha no docker build:\n{build_result.stderr}"

    # Script executado sem rede e sem chaves dentro do container
    paths_to_check = (
        "['catalog', 'catalog/exercises.yaml', "
        "'config', 'config/litellm.yaml', 'prompts']"
    )
    script = (
        "import os, pwd, grp\n"
        "from coach.catalog.loader import load_catalog\n"
        "from coach.llm.aliases import load_aliases\n"
        "from coach.planner.planner import PROMPT_VERSION\n"
        "from coach import prompts\n"
        "\n"
        "catalog = load_catalog('catalog/exercises.yaml')\n"
        "assert len(catalog) > 0, 'Catálogo vazio'\n"
        "\n"
        "aliases = load_aliases('config/litellm.yaml')\n"
        "assert 'planner' in aliases, 'Alias planner ausente'\n"
        "\n"
        "prompt = prompts.load('planner', PROMPT_VERSION)\n"
        "assert len(prompt) > 0, 'Prompt planner vazio'\n"
        "\n"
        "# Validação de dono coach:coach nos caminhos e recursos copiados\n"
        f"for path in {paths_to_check}:\n"
        "    stat = os.stat(path)\n"
        "    owner = pwd.getpwuid(stat.st_uid).pw_name\n"
        "    group = grp.getgrgid(stat.st_gid).gr_name\n"
        "    assert owner == 'coach', f'{path} dono é {owner}, esperado coach'\n"
        "    assert group == 'coach', f'{path} grupo é {group}, esperado coach'\n"
    )

    run_script = subprocess.run(
        [
            "docker", "run", "--rm", "--network", "none",
            "--entrypoint", "", tag, "python", "-c", script,
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert run_script.returncode == 0, (
        f"Falha ao validar recursos dentro da imagem:\n"
        f"STDOUT:\n{run_script.stdout}\n"
        f"STDERR:\n{run_script.stderr}"
    )

    run_help = subprocess.run(
        [
            "docker", "run", "--rm", "--network", "none",
            "--entrypoint", "", tag, "coach", "plano", "--help",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert run_help.returncode == 0, (
        f"Falha ao rodar coach plano --help dentro da imagem:\n"
        f"STDOUT:\n{run_help.stdout}\n"
        f"STDERR:\n{run_help.stderr}"
    )
    assert "coach plano" in run_help.stdout
