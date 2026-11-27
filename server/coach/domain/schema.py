"""Schema JSON do ``MesocyclePlan`` (SPEC-001 § Schema JSON).

O arquivo ``schemas/mesocycle_plan.schema.json`` é gerado do modelo e comitado; um teste falha se
ele divergir. É o schema que o planejador manda no ``response_format`` estrito (spike T-010).

Regenerar: ``uv run python -m coach.domain.schema``; conferir: acrescente ``--check``.
"""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from coach.domain.plan import MesocyclePlan

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "mesocycle_plan.schema.json"


def render() -> str:
    """O schema do plano como texto: JSON indentado, UTF-8 sem escape, quebra de linha no fim."""
    return json.dumps(MesocyclePlan.model_json_schema(), ensure_ascii=False, indent=2) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Grava o schema (ou, com ``--check``, só confere); devolve 1 se o arquivo divergir."""
    parser = argparse.ArgumentParser(description="Gera o schema JSON do MesocyclePlan.")
    parser.add_argument("--check", action="store_true", help="só confere, sem gravar")
    parser.add_argument("--path", type=Path, default=SCHEMA_PATH, help="arquivo do schema")
    args = parser.parse_args(argv)
    path: Path = args.path
    expected = render()
    current = path.read_text(encoding="utf-8") if path.exists() else None
    if args.check:
        if current != expected:
            print(f"schema desatualizado: {path}; rode: uv run python -m coach.domain.schema")
            return 1
        return 0
    if current != expected:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(expected, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
