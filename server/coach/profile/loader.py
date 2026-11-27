"""Carregador do ``profile.yaml`` (RF-14).

Lê o YAML de ``COACH_PROFILE_PATH`` (ou do caminho dado) e devolve um
``AthleteProfile``. YAML malformado vira :class:`ProfileLoadError` com a linha,
o mesmo para chave repetida num mesmo nível (a chave e a linha da repetida);
valor inválido vira :class:`ProfileLoadError` com o campo. Perfil incompleto
carrega normalmente — completude é assunto de ``missing_fields``.
"""

from pathlib import Path

import yaml
from pydantic import ValidationError
from pydantic_core import ErrorDetails

from coach.profile.model import AthleteProfile
from coach.settings import Settings


class ProfileLoadError(Exception):
    """O ``profile.yaml`` não pôde ser lido ou não passou na validação."""


class _LoaderSemChaveDuplicada(yaml.SafeLoader):
    """SafeLoader que recusa chave repetida num mesmo mapeamento, em qualquer nível."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[object, object]:
        vistas: list[object] = []
        for chave_node, _valor in node.value:
            chave = self.construct_object(chave_node, deep=deep)
            if chave in vistas:
                raise yaml.MarkedYAMLError(
                    problem=f"chave duplicada «{chave}»",
                    problem_mark=chave_node.start_mark,
                )
            vistas.append(chave)
        return super().construct_mapping(node, deep)


def load_profile(path: str | Path | None = None) -> AthleteProfile:
    """Lê o perfil; sem ``path``, usa ``COACH_PROFILE_PATH``."""
    caminho = Path(path) if path is not None else Path(Settings().profile_path)
    try:
        texto = caminho.read_text(encoding="utf-8")
    except OSError as erro:
        raise ProfileLoadError(f"não consegui ler {caminho}: {erro}") from erro
    try:
        dados = yaml.load(texto, Loader=_LoaderSemChaveDuplicada)
    except yaml.MarkedYAMLError as erro:
        marca = erro.problem_mark
        onde = f"{caminho}:{marca.line + 1}:{marca.column + 1}" if marca else str(caminho)
        problema = erro.problem or "sintaxe inválida"
        raise ProfileLoadError(f"YAML inválido em {onde}: {problema}") from erro
    except yaml.YAMLError as erro:
        raise ProfileLoadError(f"YAML inválido em {caminho}: {erro}") from erro
    if not isinstance(dados, dict):
        recebido = "vazio" if dados is None else type(dados).__name__
        raise ProfileLoadError(
            f"o perfil em {caminho} tem que ser um dicionário (campo: valor), não {recebido}"
        )
    try:
        return AthleteProfile.model_validate(dados)
    except ValidationError as erro:
        raise ProfileLoadError(f"perfil inválido em {caminho}: {_detalhar(erro)}") from erro


def _detalhar(erro: ValidationError) -> str:
    """Cada problema numa linha curta, com o campo e a mensagem em PT-BR."""
    linhas: list[str] = []
    for item in erro.errors():
        campo = ".".join(str(parte) for parte in item["loc"]) or "perfil"
        tipo = item["type"]
        entrada = item.get("input")
        if tipo == "enum":
            esperado = _esperados(item)
            linhas.append(
                f"campo «{campo}»: valor {entrada!r} não reconhecido; válidos: {esperado}"
            )
        elif tipo == "extra":
            linhas.append(f"campo «{campo}»: desconhecido")
        elif tipo in {"greater_than", "greater_than_equal", "less_than", "less_than_equal"}:
            linhas.append(f"campo «{campo}»: valor {entrada!r} fora do intervalo permitido")
        elif "parsing" in tipo or tipo.endswith("_type"):
            linhas.append(f"campo «{campo}»: valor {entrada!r} com formato errado")
        else:
            linhas.append(f"campo «{campo}»: {item['msg']}")
    return "; ".join(linhas)


def _esperados(item: ErrorDetails) -> str:
    """A lista de valores válidos que o Pydantic anexa ao erro de enum."""
    contexto = item.get("ctx")
    if isinstance(contexto, dict):
        esperado = contexto.get("expected")
        if esperado is not None:
            return str(esperado)
    return "?"
