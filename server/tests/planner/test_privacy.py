"""Planejador (T-023): só o contexto mínimo do perfil chega ao LLM (spec § Privacidade).

O perfil de fixture traz nome e e-mail no YAML; nenhum dos dois, nem a idade crua, a altura,
os incrementos ou os exercícios excluídos, aparece no texto enviado.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from coach.catalog import Catalog
from coach.planner.planner import plan
from coach.profile.llm_context import to_llm_context
from coach.profile.loader import load_profile
from coach.profile.model import AthleteProfile

NOME = "Fulano Beltrano de Tal"
EMAIL = "fulano.beltrano@exemplo.com.br"
NASCIMENTO = "1985-03-14"
EXCLUIDO = "6b0f3b47-2f9f-4a2e-8f0e-0c9f6a1b3d21"  # fora do catálogo mini e do exemplo


@pytest.fixture
def perfil_com_identificadores(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> AthleteProfile:
    dados = perfil_dict(
        nome=NOME,
        email=EMAIL,
        data_nascimento=NASCIMENTO,
        exercicios_excluidos=[EXCLUIDO],
    )
    arquivo = tmp_path / "profile.yaml"
    arquivo.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    return load_profile(arquivo)


def test_name_and_email_never_reach_the_llm(
    perfil_com_identificadores: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil_com_identificadores, catalogo, llm=spy)
    sent = spy.texts(0)
    for identificador in (NOME, "Fulano", EMAIL, "@exemplo", NASCIMENTO):
        assert identificador not in sent


def test_only_the_minimal_context_of_the_profile_is_sent(
    perfil_com_identificadores: AthleteProfile, catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    spy = llm("valido")
    plan(perfil_com_identificadores, catalogo, llm=spy)
    sent = spy.texts(0)
    contexto = to_llm_context(perfil_com_identificadores)
    assert json.dumps(contexto, ensure_ascii=False, indent=2) in sent
    for campo in ("idade", "altura", "incremento", "exercicios_excluidos"):
        assert f'"{campo}' not in sent
    assert "faixa_etaria" in sent
    assert EXCLUIDO not in sent


def test_catalog_section_is_the_compact_list_of_what_the_profile_can_do(
    perfil_dict: Callable[..., dict[str, Any]], catalogo: Catalog, llm: Callable[..., Any]
) -> None:
    # sem kettlebell: o que pede kettlebell sai do catálogo enviado
    equipamentos = [item for item in perfil_dict()["equipamentos"] if item != "kettlebell"]
    perfil = AthleteProfile.model_validate(perfil_dict(equipamentos=equipamentos))
    spy = llm("valido", "valido", "valido")
    plan(perfil, catalogo, llm=spy)
    sent = spy.texts(0)
    available = {entry.uuid for entry in catalogo.available(perfil.equipamentos)}
    left_out = [entry for entry in catalogo if entry.uuid not in available]
    assert left_out, "a fixture devia deixar algum exercício de fora"
    for compact in catalogo.compact_for_prompt():
        line = compact.model_dump_json()
        if compact.uuid in available:
            assert line in sent
        else:
            assert line not in sent
    assert '"loaded_regions"' not in sent
