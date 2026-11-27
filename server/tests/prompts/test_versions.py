"""Versões de prompt: ``version_of``, ``load`` da publicada e da inexistente."""

import pytest

from coach.prompts import load, version_of


def test_version_of_extracts_the_version_suffix() -> None:
    assert version_of("planner_v1") == "v1"
    assert version_of("planner_v12") == "v12"


def test_version_of_rejects_name_without_version() -> None:
    with pytest.raises(ValueError):
        version_of("planner")


def test_load_reads_the_published_file() -> None:
    text = load("planner", "v1")
    assert "$perfil" in text


def test_load_of_missing_version_is_an_error() -> None:
    with pytest.raises(FileNotFoundError):
        load("planner", "v99")
