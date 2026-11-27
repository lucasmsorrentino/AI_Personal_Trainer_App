"""Fixtures do domínio: o plano de exemplo e o catálogo mini, como dados crus."""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
EXAMPLE_PLAN = REPO / "coach" / "domain" / "examples" / "valid_3x_full_body.json"
CATALOG_MINI = REPO / "tests" / "fixtures" / "catalog_mini.yaml"


@pytest.fixture
def example_data() -> dict[str, Any]:
    """O plano de exemplo como dicionário novo a cada teste (pode ser mutado)."""
    data: dict[str, Any] = json.loads(EXAMPLE_PLAN.read_text(encoding="utf-8"))
    return data


@pytest.fixture
def catalog_data() -> list[dict[str, Any]]:
    """As entradas do catálogo mini como dicionários novos a cada teste."""
    raw = yaml.safe_load(CATALOG_MINI.read_text(encoding="utf-8"))
    entries: list[dict[str, Any]] = raw["exercises"]
    return entries
