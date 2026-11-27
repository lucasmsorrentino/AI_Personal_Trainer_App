"""Resumo da avaliação do planejador (T-027) com resultados falsos.

O oráculo da avaliação é o validador, mas aqui ninguém chama LLM nem abre rede:
``summarize`` e ``render_markdown`` são puras sobre ``PlanningOutcome`` falsos, e
``main`` roda com ``run_round`` trocada por espiã. A rodada real é cara (LLM de
verdade) e só sai com ``COACH_TESTES_REDE=1``; a guarda tem suíte própria em
``test_guard.py``.
"""

from __future__ import annotations

import json
import runpy
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from coach.domain.violations import Violation
from coach.llm.records import LlmCallRecord, LlmResponse
from coach.planner.planner import PlanResult
from coach.profile.model import AthleteProfile, missing_fields

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "evals" / "planner_eval.py"
FUSO = ZoneInfo("America/Sao_Paulo")


def _repo_com_yaml(tmp_path: Path) -> Path:
    """Repo fictício com o YAML de aliases padrão (a guarda lê dele a chave, T-136)."""
    config = tmp_path / "config"
    config.mkdir()
    (config / "litellm.yaml").write_text(
        "model_list:\n"
        "  - model_name: planner\n"
        "    litellm_params:\n"
        "      model: ficticio/planner-padrao\n"
        "      api_base: https://exemplo.invalid/v1\n"
        "      api_key: os.environ/ZAI_API_KEY\n",
        encoding="utf-8",
    )
    return tmp_path
UUID_DO_EXEMPLO = "25f682f0-6148-49da-83d5-6bd340e4c8de"


@pytest.fixture
def modulo() -> dict[str, Any]:
    """O script carregado como módulo, no mesmo molde dos testes de ``tools/``.

    ``runpy.run_path`` devolve uma cópia do namespace; o ``__globals__`` das
    funções é o dicionário vivo, onde o ``monkeypatch`` chega ao script.
    """
    namespace = runpy.run_path(str(SCRIPT))
    return namespace["main"].__globals__


def _violacao(code: str) -> Violation:
    return Violation(code=code, path="days[0]", message="violação falsa de teste")


def _outcome(modulo: dict[str, Any], **overrides: Any) -> Any:
    valores: dict[str, Any] = dict(
        index=1,
        ok=True,
        attempts=1,
        violations=[[]],
        tokens_input=1000,
        tokens_output=2000,
        cost_usd=None,
        model="modelo-ficticio",
        latency_s=12.5,
        copied_example_uuids=[],
    )
    valores.update(overrides)
    return modulo["PlanningOutcome"](**valores)


@pytest.fixture
def rodada(modulo: dict[str, Any]) -> list[Any]:
    """4 planejamentos falsos: 1 válido na 1ª, 1 válido na 2ª, 2 desistências."""
    return [
        _outcome(modulo),
        _outcome(
            modulo,
            index=2,
            attempts=2,
            violations=[[_violacao("regra.puxar_empurrar")], []],
            tokens_input=3000,
            tokens_output=1000,
        ),
        _outcome(
            modulo,
            index=3,
            ok=False,
            attempts=3,
            violations=[
                [_violacao("regra.puxar_empurrar")],
                [_violacao("schema.campo_obrigatorio")],
                [_violacao("regra.puxar_empurrar"), _violacao("schema.campo_obrigatorio")],
            ],
            tokens_input=9000,
            tokens_output=3000,
        ),
        _outcome(
            modulo,
            index=4,
            ok=False,
            attempts=3,
            violations=[
                [_violacao("regra.puxar_empurrar")],
                [_violacao("regra.puxar_empurrar")],
                [_violacao("schema.campo_obrigatorio")],
            ],
            tokens_input=5000,
            tokens_output=1000,
            copied_example_uuids=[UUID_DO_EXEMPLO],
        ),
    ]


def test_summarize_taxas_e_media_de_tentativas(modulo: dict[str, Any], rodada: list[Any]) -> None:
    resumo = modulo["summarize"](rodada)

    assert resumo.n == 4
    assert resumo.valid_first_try == 1
    assert resumo.first_try_rate == pytest.approx(0.25)
    assert resumo.mean_attempts == pytest.approx(2.25)
    assert resumo.give_ups == 2
    assert resumo.give_up_rate == pytest.approx(0.5)


def test_summarize_ranking_de_violacoes_por_codigo(
    modulo: dict[str, Any], rodada: list[Any]
) -> None:
    resumo = modulo["summarize"](rodada)

    assert resumo.top_violations == [
        ("regra.puxar_empurrar", 5),
        ("schema.campo_obrigatorio", 3),
    ]
    assert resumo.violations_total == 8


def test_summarize_tokens_medios_e_uuids_do_exemplo(
    modulo: dict[str, Any], rodada: list[Any]
) -> None:
    resumo = modulo["summarize"](rodada)

    assert resumo.mean_tokens_input == 4500
    assert resumo.mean_tokens_output == 1750
    assert resumo.mean_tokens_total == 6250
    assert resumo.total_tokens == 25000
    assert resumo.plans_with_copied_example_uuids == 1


def test_render_markdown_traz_as_medidas_do_aceite(modulo: dict[str, Any]) -> None:
    dois = [
        _outcome(modulo),
        _outcome(
            modulo,
            index=2,
            attempts=2,
            violations=[[_violacao("regra.puxar_empurrar")], []],
            tokens_input=3000,
            tokens_output=1000,
            cost_usd=0.02,
        ),
    ]
    resumo = modulo["summarize"](dois)

    texto = modulo["render_markdown"](
        resumo,
        when=datetime(2026, 11, 8, 19, 3, tzinfo=FUSO),
        models=["modelo-ficticio"],
    )

    assert "2026-11-08 19:03" in texto
    assert "Válidos na 1ª tentativa: 1/2 (50%)" in texto
    assert "Tentativas médias por planejamento: 1,50" in texto
    assert "Desistência após 3 falhas: 0/2 (0%)" in texto
    assert "regra.puxar_empurrar" in texto
    assert "Tokens médios por planejamento: 3.500" in texto
    assert "UUIDs do exemplo" in texto
    assert "nenhuma resposta reutilizou" in texto


def test_render_markdown_diz_o_custo_por_planejamento(modulo: dict[str, Any]) -> None:
    """T-136: o resumo diz quanto custa, em média, cada planejamento da rodada."""
    dois = [
        _outcome(modulo, cost_usd=0.02),
        _outcome(modulo, index=2, cost_usd=0.04),
    ]
    resumo = modulo["summarize"](dois)

    texto = modulo["render_markdown"](
        resumo,
        when=datetime(2026, 11, 23, 21, 0, tzinfo=FUSO),
        models=["modelo-ficticio"],
    )

    assert "US$ 0,06" in texto, "custo total da rodada"
    assert "US$ 0,03 por planejamento" in texto, "custo médio por planejamento"


def test_render_markdown_diz_custo_real_quando_o_yaml_tem_preco(
    modulo: dict[str, Any],
) -> None:
    """T-136: com preço no YAML (rodada Claude), o número é custo real, não referência."""
    resumo = modulo["summarize"]([_outcome(modulo, cost_usd=0.76)])

    texto = modulo["render_markdown"](
        resumo,
        when=datetime(2026, 11, 23, 21, 0, tzinfo=FUSO),
        models=["modelo-ficticio"],
        cost_is_real=True,
    )

    assert "custo real" in texto
    assert "preço do YAML" in texto
    assert "plano Z.ai" not in texto


def test_render_markdown_mantem_a_nota_do_plano_sem_preco_no_yaml(
    modulo: dict[str, Any],
) -> None:
    """Sem preço no YAML (produção), o custo segue sendo de referência, coberto pelo plano."""
    resumo = modulo["summarize"]([_outcome(modulo, cost_usd=0.01)])

    texto = modulo["render_markdown"](
        resumo,
        when=datetime(2026, 11, 23, 21, 0, tzinfo=FUSO),
        models=["modelo-ficticio"],
    )

    assert "custo de referência" in texto
    assert "plano Z.ai" in texto


def _call(text: str = '{"days": []}', **overrides: Any) -> LlmCallRecord:
    valores: dict[str, Any] = dict(
        alias="planner",
        model="modelo-ficticio",
        ok=True,
        latency_s=1.0,
        tokens_input=100,
        tokens_output=50,
        cost_usd=0.001,
        text=text,
        finished_at=datetime(2026, 11, 8, 19, 0, tzinfo=FUSO),
    )
    valores.update(overrides)
    return LlmCallRecord(**valores)


def _plan_result(calls: list[LlmCallRecord], *, ok: bool = True, attempts: int = 1) -> PlanResult:
    return PlanResult(
        plan=None,
        ok=ok,
        attempts=attempts,
        violations=[[]] * attempts,
        prompt_version="v1",
        alias="planner",
        model="modelo-ficticio",
        calls=calls,
    )


def _spy_plan(visto: dict[str, Any], result: PlanResult) -> Any:
    def plan_falso(
        profile: AthleteProfile, catalog: Any, previous: Any = None, *, llm: Any = None
    ) -> PlanResult:
        visto["profile"] = profile
        visto["catalog"] = catalog
        visto["llm"] = llm
        return result

    return plan_falso


def test_run_round_usa_perfil_ficticio_e_catalogo_real(
    modulo: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    visto: dict[str, Any] = {}
    monkeypatch.setitem(modulo, "plan", _spy_plan(visto, _plan_result([_call()])))
    llm = object()

    resultados = modulo["run_round"](2, llm=llm)

    assert visto["llm"] is llm, "run_round repassa o LLM injetado para plan"
    assert missing_fields(visto["profile"]) == (), "perfil fictício precisa ser completo"
    assert len(visto["catalog"]) > 50, "avaliação roda contra o catálogo real (T-017, ~60)"
    assert [r.index for r in resultados] == [1, 2]
    assert all(r.ok for r in resultados)


def test_run_round_soma_tokens_da_rodada(
    modulo: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    visto: dict[str, Any] = {}
    calls = [
        _call(tokens_input=1500, tokens_output=200),
        _call(tokens_input=500, tokens_output=100),
    ]
    monkeypatch.setitem(modulo, "plan", _spy_plan(visto, _plan_result(calls, attempts=2)))

    resultados = modulo["run_round"](1, llm=object())

    assert resultados[0].tokens_input == 2000
    assert resultados[0].tokens_output == 300
    assert resultados[0].attempts == 2


def test_run_round_marca_resposta_que_copiou_uuid_do_exemplo(
    modulo: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    visto: dict[str, Any] = {}
    com_copia = _call(text=f'{{"exercise_id": "{UUID_DO_EXEMPLO}"}}')
    monkeypatch.setitem(modulo, "plan", _spy_plan(visto, _plan_result([com_copia])))

    resultados = modulo["run_round"](1, llm=object())

    assert resultados[0].copied_example_uuids == [UUID_DO_EXEMPLO]


class _LlmInstavel:
    """Cliente falso para ``run_round`` sem espiar o planejador.

    Responde ``{}`` (o validador real reprova) e falha como um provedor caído na
    chamada ``falhar_na``; sem ``falhar_na``, nunca falha. O catálogo e o perfil
    usados são os reais da rodada, então o ``PlanResult`` sai do planejador de
    verdade — inclusive os registros de ``calls`` com ``ok``.
    """

    def __init__(self, *, falhar_na: int | None = None) -> None:
        self._falhar_na = falhar_na
        self.chamadas = 0

    def complete(
        self,
        alias: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any] | None = None,
    ) -> LlmResponse:
        self.chamadas += 1
        if self._falhar_na is not None and self.chamadas == self._falhar_na:
            raise RuntimeError("provedor fictício fora do ar")
        return LlmResponse(
            text="{}",
            tokens_input=10,
            tokens_output=2,
            latency_s=0.1,
            model="modelo-ficticio",
        )


def test_run_round_erro_do_provedor_na_terceira_e_parada_de_provedor(
    modulo: dict[str, Any],
) -> None:
    """Duas respostas inválidas + erro do provedor na 3ª chamada.

    O encerramento veio do provedor, não da validação: é parada de provedor,
    ainda que as tentativas cheguem a 3 (retorno do revisor, exigência 1).
    """
    llm = _LlmInstavel(falhar_na=3)

    resultados = modulo["run_round"](1, llm=llm)
    resumo = modulo["summarize"](resultados)

    assert llm.chamadas == 3
    assert resultados[0].ok is False
    assert resultados[0].attempts == 3
    violacoes = resultados[0].violations
    assert len(violacoes[0]) > 0 and len(violacoes[1]) > 0, "as duas primeiras reprovam"
    assert violacoes[2] == [], "a falha do provedor não gera violação de validação"
    assert resumo.give_ups == 0, "erro do provedor na 3ª não é desistência"
    assert resumo.provider_stops == 1
    assert resultados[0].ended_by_provider_error is True


def test_run_round_falha_do_provedor_antes_da_terceira_e_parada_de_provedor(
    modulo: dict[str, Any],
) -> None:
    llm = _LlmInstavel(falhar_na=1)

    resultados = modulo["run_round"](1, llm=llm)
    resumo = modulo["summarize"](resultados)

    assert resultados[0].attempts == 1
    assert resumo.provider_stops == 1
    assert resumo.give_ups == 0


def test_run_round_tres_reprovacoes_reais_sao_desistencia(
    modulo: dict[str, Any],
) -> None:
    llm = _LlmInstavel()

    resultados = modulo["run_round"](1, llm=llm)
    resumo = modulo["summarize"](resultados)

    assert llm.chamadas == 3
    assert all(len(tentativa) > 0 for tentativa in resultados[0].violations)
    assert resumo.give_ups == 1
    assert resumo.provider_stops == 0


def test_run_round_sucesso_na_terceira_nao_e_desistencia_nem_parada(
    modulo: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Guarda: plano aceito na 3ª tentativa não conta em nenhuma taxa de fracasso."""
    visto: dict[str, Any] = {}
    calls = [_call(), _call(), _call()]
    monkeypatch.setitem(
        modulo, "plan", _spy_plan(visto, _plan_result(calls, ok=True, attempts=3))
    )

    resultados = modulo["run_round"](1, llm=object())
    resumo = modulo["summarize"](resultados)

    assert resultados[0].ok is True
    assert resultados[0].attempts == 3
    assert resumo.valid_first_try == 0
    assert resumo.give_ups == 0
    assert resumo.provider_stops == 0


def test_main_roda_n_planejamentos_com_padrao_10(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setitem(modulo, "REPO", _repo_com_yaml(tmp_path))
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ZAI_API_KEY", "chave-ficticia")
    chamadas: list[int] = []

    def run_round_falsa(n: int, **kwargs: Any) -> list[Any]:
        chamadas.append(n)
        return [_outcome(modulo)]

    monkeypatch.setitem(modulo, "run_round", run_round_falsa)

    assert modulo["main"]([], out_dir=tmp_path) == 0
    assert modulo["main"](["--n", "3"], out_dir=tmp_path) == 0
    assert chamadas == [10, 3], "o padrão é 10 planejamentos e --n muda isso"


def test_main_grava_json_e_resumo_markdown(
    modulo: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setitem(modulo, "REPO", _repo_com_yaml(tmp_path))
    monkeypatch.setenv("COACH_TESTES_REDE", "1")
    monkeypatch.setenv("ZAI_API_KEY", "chave-ficticia")
    dois = [
        _outcome(modulo),
        _outcome(
            modulo,
            index=2,
            attempts=2,
            violations=[[_violacao("regra.puxar_empurrar")], []],
            tokens_input=3000,
            tokens_output=1000,
        ),
    ]
    monkeypatch.setitem(modulo, "run_round", lambda n, **kwargs: dois)

    codigo = modulo["main"](["--n", "2"], out_dir=tmp_path)

    assert codigo == 0
    gerados = sorted(
        path.name for path in tmp_path.iterdir() if path.name != "config"
    )
    assert len(gerados) == 2, "uma rodada gera exatamente o .json e o .md"
    json_path = tmp_path / gerados[0]
    md_path = tmp_path / gerados[1]
    assert json_path.suffix == ".json"
    assert md_path.suffix == ".md"

    dados = json.loads(json_path.read_text(encoding="utf-8"))
    assert dados["resumo"]["n"] == 2
    assert dados["resumo"]["valid_first_try"] == 1
    assert len(dados["planejamentos"]) == 2
    assert dados["planejamentos"][0]["ok"] is True

    resumo_md = md_path.read_text(encoding="utf-8")
    assert "Válidos na 1ª tentativa: 1/2 (50%)" in resumo_md


def test_perfil_ficticio_completo_e_exemplo_com_uuids(modulo: dict[str, Any]) -> None:
    """Guardas que já nascem verdes: o perfil fictício é completo e as UUIDs do
    exemplo do domínio são conhecidas pelo script."""
    perfil = AthleteProfile.model_validate(modulo["EXAMPLE_PROFILE"])
    assert missing_fields(perfil) == ()
    assert UUID_DO_EXEMPLO in modulo["example_uuids"]()
