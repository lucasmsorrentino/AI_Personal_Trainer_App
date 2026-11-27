"""Loader do perfil: exemplo carrega; YAML quebrado dá linha; valor errado dá campo (RF-14)."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from coach.profile.loader import ProfileLoadError, load_profile
from coach.profile.model import missing_fields

RAIZ = Path(__file__).resolve().parents[2]
EXEMPLO = RAIZ / "profile.example.yaml"


def _gravar(tmp_path: Path, dados: dict[str, Any]) -> Path:
    arquivo = tmp_path / "profile.yaml"
    arquivo.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    return arquivo


def test_o_exemplo_comentado_carrega_completo() -> None:
    perfil = load_profile(EXEMPLO)
    assert perfil.idade is not None
    assert missing_fields(perfil) == ()


def test_o_exemplo_traz_filosofia_e_prioridade_da_fase() -> None:
    perfil = load_profile(EXEMPLO)
    assert perfil.filosofia == "força, mobilidade e equilíbrio para a vida toda"
    assert perfil.prioridade_atual == "voltar à rotina depois de uma pausa"


def test_o_exemplo_mostra_restricao_que_bloqueia_e_restricao_que_so_avisa() -> None:
    perfil = load_profile(EXEMPLO)
    flags = [restricao.bloqueia for restricao in perfil.restricoes]
    assert flags == [True, False]


def test_sem_path_le_do_coach_profile_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    arquivo = _gravar(tmp_path, perfil_dict())
    monkeypatch.setenv("COACH_PROFILE_PATH", str(arquivo))
    assert load_profile().idade == 37


def test_yaml_quebrado_diz_a_linha(tmp_path: Path) -> None:
    arquivo = tmp_path / "profile.yaml"
    arquivo.write_text("idade: 37\nexperiencia: iniciante: intermediario\n", encoding="utf-8")
    with pytest.raises(ProfileLoadError) as erro:
        load_profile(arquivo)
    assert ":2:" in str(erro.value)


def test_yaml_com_chave_duplicada_no_topo_e_recusado_com_a_linha(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    cabecalho = yaml.safe_dump(perfil_dict(), allow_unicode=True)
    arquivo = tmp_path / "profile.yaml"
    arquivo.write_text(cabecalho + "peso_kg: 82\npeso_kg: 84\n", encoding="utf-8")

    with pytest.raises(ProfileLoadError) as erro:
        load_profile(arquivo)

    mensagem = str(erro.value)
    assert "peso_kg" in mensagem
    assert f":{len(cabecalho.splitlines()) + 2}:" in mensagem


def test_yaml_com_chave_duplicada_em_nivel_interno_e_recusado(tmp_path: Path) -> None:
    arquivo = tmp_path / "profile.yaml"
    arquivo.write_text("objetivos:\n  forca_geral: 5\n  forca_geral: 2\n", encoding="utf-8")

    with pytest.raises(ProfileLoadError, match="forca_geral"):
        load_profile(arquivo)


def test_equipamento_desconhecido_diz_o_campo(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    arquivo = _gravar(tmp_path, perfil_dict(equipamentos=["barra", "halter_magico"]))
    with pytest.raises(ProfileLoadError) as erro:
        load_profile(arquivo)
    mensagem = str(erro.value)
    assert "equipamentos" in mensagem
    assert "halter_magico" in mensagem


def test_arquivo_inexistente_da_erro_claro(tmp_path: Path) -> None:
    with pytest.raises(ProfileLoadError, match="nao-existe"):
        load_profile(tmp_path / "nao-existe.yaml")


def test_dia_repetido_e_recusado(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    arquivo = _gravar(tmp_path, perfil_dict(dias=["segunda", "segunda", "quarta"]))
    with pytest.raises(ProfileLoadError, match="dias"):
        load_profile(arquivo)
