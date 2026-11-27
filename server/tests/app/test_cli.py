"""Contrato da CLI ``coach``: ``--version``, grupo ``plano`` vazio e código de saída."""

import subprocess

import coach


def test_version() -> None:
    resultado = subprocess.run(
        ["coach", "--version"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )

    assert resultado.returncode == 0
    assert coach.__version__ in resultado.stdout


def test_plano_group_parses_without_subcommands() -> None:
    resultado = subprocess.run(
        ["coach", "plano"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )

    assert resultado.returncode == 0
