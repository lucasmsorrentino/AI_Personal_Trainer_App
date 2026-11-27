"""Remendo da imagem do wger: a série ganha a coluna de texto da carga (T-128).

Roda no build de ``deploy/wger/Dockerfile``. Acrescenta dois pontos
``# PERSONAL:`` (listados em ``deploy/wger/UPSTREAM_DIFF.md``): o campo
``weight_text`` no modelo ``WorkoutLog`` e o mesmo nome no
``WorkoutLogSerializer``, que serve à API REST e ao ``upload-powersync-data``.
Não há migração do Django: a coluna vem do SQL de
``deploy/wger/add-weight-text-column.sh``.

Confere os dois contextos antes de escrever qualquer arquivo. Se algum não
aparecer exatamente uma vez, ou se ``weight_text`` já estiver no arquivo, sai
com erro e nada é alterado: o build falha.
"""

from pathlib import Path

ROOT = Path("/home/wger/src")
CHANGES: dict[str, tuple[str, str]] = {
    "wger/manager/models/log.py": (
        "    weight_target = models.DecimalField(\n",
        "    # PERSONAL: carga textual curta; coluna criada por SQL externo.\n"
        "    weight_text = models.CharField(max_length=60, null=True, blank=True)\n"
        "\n"
        "    weight_target = models.DecimalField(\n",
    ),
    "wger/manager/api/serializers.py": (
        "            'weight',\n            'weight_target',",
        "            'weight',\n"
        "            # PERSONAL: expõe a carga textual em REST e no upload PowerSync.\n"
        "            'weight_text',\n"
        "            'weight_target',",
    ),
}


def apply(root: Path = ROOT) -> list[Path]:
    """Aplica os pontos ``# PERSONAL:`` sob ``root``; recusa contexto diferente."""
    updated: dict[Path, str] = {}
    for name, (before, after) in CHANGES.items():
        path = root / name
        source = path.read_text(encoding="utf-8")
        if source.count(before) != 1 or "weight_text" in source:
            raise RuntimeError(f"Contexto upstream diferente: {name}; revisar o remendo.")
        updated[path] = source.replace(before, after)
    for path, source in updated.items():
        path.write_text(source, encoding="utf-8")
        print(f"PERSONAL aplicado: {path}")
    return list(updated)


if __name__ == "__main__":
    apply()
