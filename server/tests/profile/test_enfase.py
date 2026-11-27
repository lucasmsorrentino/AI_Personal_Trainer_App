"""Ênfase do corpo no perfil (T-189): pernas, equilibrado ou tronco.

O campo ``enfase`` diz que lado do corpo ganha mais volume na volta. Sem o campo vale
``equilibrado`` — o comportamento de hoje — e nenhum perfil antigo muda; valor fora da
lista é recusado pela carga com os três valores na mensagem. Não é dado pessoal: o
contexto do LLM leva (testado em ``test_llm_context.py``).
"""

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


def test_a_profile_without_emphasis_is_balanced(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    perfil = load_profile(_gravar(tmp_path, perfil_dict()))
    assert perfil.enfase == "equilibrado"
    # nenhum perfil antigo muda: sem o campo é igual a escrever «equilibrado»
    explicito = load_profile(_gravar(tmp_path, perfil_dict(enfase="equilibrado")))
    assert perfil == explicito


def test_an_emphasis_outside_the_list_names_the_three_values(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]]
) -> None:
    arquivo = _gravar(tmp_path, perfil_dict(enfase="braco"))
    with pytest.raises(ProfileLoadError) as erro:
        load_profile(arquivo)
    mensagem = str(erro.value)
    assert "enfase" in mensagem
    for valor in ("pernas", "equilibrado", "tronco"):
        assert valor in mensagem


@pytest.mark.parametrize("valor", ["pernas", "equilibrado", "tronco"])
def test_the_three_values_load(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]], valor: str
) -> None:
    perfil = load_profile(_gravar(tmp_path, perfil_dict(enfase=valor)))
    assert perfil.enfase == valor
    assert missing_fields(perfil) == ()  # a ênfase nunca conta como falta (RF-14)


def test_the_example_form_asks_and_answers_the_emphasis_question() -> None:
    # o formulário de perfil traz a pergunta, perto de filosofia e prioridade_atual
    perfil = load_profile(EXEMPLO)
    assert perfil.enfase == "pernas"


def _example_form_emphasis_comment() -> str:
    """O comentário da seção «Ênfase do corpo» do formulário de exemplo."""
    text = EXEMPLO.read_text(encoding="utf-8")
    start = text.index("Ênfase do corpo")
    section = text[start : text.index("enfase:", start)]
    return " ".join(section.split())


def test_the_example_form_explains_each_emphasis_option() -> None:
    comment = _example_form_emphasis_comment()
    # as três opções e o que cada uma muda: a escolhida ganha mais séries na volta
    assert "pernas" in comment
    assert "equilibrado (o padrão, sem o campo)" in comment
    assert "tronco" in comment
    assert "a escolhida ganha mais séries na volta" in comment
    # para saúde e autonomia para a vida toda, a escolha indicada é pernas, com
    # o porquê: a força das pernas está entre os melhores sinais de
    # independência ao envelhecer
    assert "saúde e autonomia" in comment
    assert "prefira «pernas»" in comment
    assert "força das pernas" in comment
    assert "independência ao envelhecer" in comment
    # e o tronco segue no plano em qualquer opção
    assert "o tronco segue no plano em qualquer opção" in comment


@pytest.mark.parametrize("valor", [float("inf"), float("nan")])
def test_an_emphasis_ratio_that_is_not_a_finite_number_is_refused(
    tmp_path: Path, perfil_dict: Callable[..., dict[str, Any]], valor: float
) -> None:
    # .inf passava pelo «maior que zero» e derrubava o validador com OverflowError.
    dados = perfil_dict(enfase="pernas", balance_thresholds={"min_emphasis_ratio": valor})
    with pytest.raises(ProfileLoadError) as erro:
        load_profile(_gravar(tmp_path, dados))
    assert "min_emphasis_ratio" in str(erro.value)
