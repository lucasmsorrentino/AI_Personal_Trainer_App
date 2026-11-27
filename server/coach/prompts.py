"""Prompts versionados do Coach (spec § Camada de IA › Prompts).

Os prompts vivem em ``prompts/`` na raiz do repo, em PT-BR, e são versionados
pelo sufixo do nome do arquivo: ``planner_v1.md``, ``planner_v2.md``… Versão
publicada nunca se edita; mudança vira arquivo novo (veja ``prompts/README.md``).
Cada ``plan_version`` registra a versão do prompt usada, obtida com ``version_of``.
"""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path
from string import Template

from coach.domain.plan import EXAMPLE_RESOURCE

_PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"
_VERSIONED_NAME = re.compile(r"^(?P<name>.+)_(?P<version>v\d+)$")


def load(name: str, version: str) -> str:
    """Lê o prompt ``prompts/{name}_{version}.md``, como texto UTF-8.

    Versão inexistente é ``FileNotFoundError``: não há fallback silencioso
    para outra versão.
    """
    path = _PROMPTS_DIR / f"{name}_{version}.md"
    return path.read_text(encoding="utf-8")


def render(template: str, **values: str) -> str:
    """Renderiza ``template`` com ``string.Template.substitute``.

    Placeholder sem valor é ``KeyError`` e valor sem placeholder é
    ``ValueError``: nada de substituição silenciosa nos dois sentidos.
    Para um cifrão literal no texto, use ``$$``.
    """
    placeholders = set(Template(template).get_identifiers())
    missing = placeholders - values.keys()
    if missing:
        msg = f"placeholder sem valor: {sorted(missing)}"
        raise KeyError(msg)
    extra = values.keys() - placeholders
    if extra:
        msg = f"valor sem placeholder no template: {sorted(extra)}"
        raise ValueError(msg)
    return Template(template).substitute(values)


def version_of(name: str) -> str:
    """Extrai a versão do nome de um prompt: ``planner_v1`` → ``v1``."""
    match = _VERSIONED_NAME.match(name)
    if not match:
        msg = f"nome de prompt sem versão (esperado <nome>_v<N>): {name!r}"
        raise ValueError(msg)
    return match.group("version")


def example_plan_text() -> str:
    """O JSON do plano de exemplo, sempre da fonte única do domínio.

    Preenche o placeholder ``$plano_exemplo`` em produção e em teste: o
    exemplo mora num lugar só, ``coach/domain/examples/``.
    """
    return resources.files("coach.domain").joinpath(EXAMPLE_RESOURCE).read_text(encoding="utf-8")
