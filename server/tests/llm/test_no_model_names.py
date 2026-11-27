"""Nenhum arquivo do pacote coach/ contém nome de modelo nem prefixo de provedor.

Nomes de modelo vivem só em ``config/litellm.yaml``; o código pede o alias da
tarefa. A guarda varre arquivo de texto de qualquer extensão sob ``coach/``
(e ignora ``__pycache__/`` e binários), não só ``*.py`` — um README ou YAML
que apareça lá depois também é vigiado. Nasceu verde e deve continuar verde.
"""

from __future__ import annotations

from pathlib import Path

import pytest

_PADRAO_RAIZ = Path(__file__).resolve().parents[2]
_PROIBIDOS = ("glm-", "zai/")


def arquivos_violadores(raiz: Path) -> list[str]:
    """Devolve ``caminho relativo:linha: token`` para cada nome proibido sob ``raiz``.

    Percorre arquivo de texto de qualquer extensão; ignora ``__pycache__/`` e
    arquivos binários (byte nulo ou decodificação que falha em UTF-8).
    """
    violadores: list[str] = []
    for arquivo in sorted(p for p in raiz.rglob("*") if p.is_file()):
        relativo = arquivo.relative_to(raiz)
        if "__pycache__" in relativo.parts:
            continue
        dados = arquivo.read_bytes()
        if b"\x00" in dados:
            continue
        try:
            texto = dados.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for numero, linha in enumerate(texto.splitlines(), start=1):
            violadores.extend(
                f"{relativo.as_posix()}:{numero}: {proibido}"
                for proibido in _PROIBIDOS
                if proibido in linha
            )
    return violadores


def test_no_model_names_in_coach_package() -> None:
    coach = _PADRAO_RAIZ / "coach"

    assert list(coach.rglob("*"))  # a guarda precisa ter o que vigiar
    assert arquivos_violadores(coach) == []


@pytest.mark.parametrize(
    ("trecho", "token"), [("glm-5.3", "glm-"), ("zai/", "zai/")]
)
def test_guarda_pegar_arquivo_nao_python_com_nome_de_modelo(
    tmp_path: Path, trecho: str, token: str
) -> None:
    leia_me = tmp_path / "README.md"
    leia_me.write_text(
        f"# Personal\n\nO alias `planner` resolve `{trecho}` no YAML.\n",
        encoding="utf-8",
    )

    assert arquivos_violadores(tmp_path) == [f"README.md:3: {token}"]


def test_guarda_ignora_pycache_e_arquivos_binarios(tmp_path: Path) -> None:
    lixo = tmp_path / "__pycache__"
    lixo.mkdir()
    (lixo / "ruido.py").write_text("alias = 'glm-5.3'\n", encoding="utf-8")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00glm-5.3\x00")

    assert arquivos_violadores(tmp_path) == []
