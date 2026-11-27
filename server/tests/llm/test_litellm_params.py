"""Os aliases do ``config/litellm.yaml`` passam pelo LiteLLM sem tocar a rede (T-194).

O LiteLLM do lock (1.108.3) só aceita ``thinking`` nos modelos da Z.ai que a
tabela dele marca como de raciocínio. Modelo que ainda não está na tabela — o
GLM-5.4 em 26/11/2026 — recebe ``UnsupportedParamsError`` antes de qualquer
chamada à rede, e a primeira reserva do planner caía direto no Flash. Com
``allowed_openai_params: [thinking]`` na entrada do YAML, o parâmetro passa.

Dois cuidados para o teste valer sem rede e dar sempre o mesmo veredito:

- **sem rede no import.** O LiteLLM baixa a tabela de modelos no primeiro
  ``import``, que acontece na coleta, antes do bloqueio de socket do
  ``conftest.py``. Este módulo põe ``LITELLM_LOCAL_MODEL_COST_MAP=True`` antes
  de importá-lo, e a suíte não precisa de configuração de ambiente;
- **a tabela do lock.** A tabela da rede muda sem passar pelo lock e um dia
  reconhece o GLM-5.4; aí o teste de regressão ficaria verde sem o conserto.
  Cada chamada validada aqui passa por ``_complete_through_litellm``, que põe
  no lugar a tabela que veio no lock.

Os testes rodam o ``LlmClient`` e o LiteLLM de verdade, sob o socket bloqueado
do ``conftest.py``. A chamada leva ``schema`` porque é assim que o planejador
chama o alias dele e cada reserva: é o maior conjunto de argumentos que o
cliente monta. A resposta real de cada provedor fica para a conferência no
deploy.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Coroutine, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

from coach.llm.aliases import load_aliases, resolve
from coach.llm.client import LlmClient, LlmProviderError, LlmResponse

# O LiteLLM baixa a tabela de modelos logo no primeiro import, a menos que a
# variável mande usar a cópia que veio no pacote (a do lock). Como este módulo
# importa o LiteLLM no topo, a linha vale também para a coleta — o bloqueio de
# socket do conftest.py só existe durante cada teste — e fica para a suíte toda.
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"

import litellm  # noqa: E402
from litellm.litellm_core_utils.get_model_cost_map import adopt_model_cost_map  # noqa: E402

LITELLM_YAML = Path(__file__).resolve().parents[2] / "config" / "litellm.yaml"
GLM54_FALLBACK_ALIAS = "planner-fallback-glm54"
# Mensagem do LiteLLM, copiada do erro real de 26/11/2026.
LITELLM_REFUSAL = "does not support parameters: ['thinking']"

# Programa do processo isolado: bloqueia a rede antes de qualquer import e
# roda este arquivo de teste inteiro, menos a prova que o lança (senão ela se
# lança sem parar). No fim imprime um relatório em uma linha, para o teste pai.
_FRESH_PROCESS_PROGRAM = """\
import json
import socket
import sys
from collections import Counter

LOOPBACK = {None, "", "127.0.0.1", "localhost", "::1"}
attempts: Counter[str] = Counter()


def block(owner, name, address_index):
    # Troca ``owner.name`` por uma versão que recusa tudo fora do loopback.
    original = getattr(owner, name)

    def guarded(*args, **kwargs):
        address = args[address_index] if len(args) > address_index else kwargs.get("address")
        host = address[0] if isinstance(address, tuple) and address else address
        if host in LOOPBACK:
            return original(*args, **kwargs)
        attempts[name] += 1
        raise OSError(f"rede bloqueada: {name}")

    setattr(owner, name, guarded)


block(socket, "getaddrinfo", 0)
block(socket, "create_connection", 0)
block(socket.socket, "connect", 1)
block(socket.socket, "connect_ex", 1)

import pytest


class Tally:
    def __init__(self):
        self.collected = 0
        self.outcomes = Counter()

    def pytest_collection_finish(self, session):
        self.collected = len(session.items)

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        outcome = yield
        report = outcome.get_result()
        if report.when == "call" or report.failed:
            self.outcomes[report.outcome] += 1


tally = Tally()
status = pytest.main(
    [sys.argv[1], "-q", "-p", "no:cacheprovider", "-k", "not fresh_process"],
    plugins=[tally],
)
report = {
    "status": int(status),
    "collected": tally.collected,
    "outcomes": tally.outcomes,
    "network_attempts": sum(attempts.values()),
}
print("FRESH_PROCESS_REPORT " + json.dumps(report))
sys.exit(int(status))
"""
_FRESH_PROCESS_REPORT_PREFIX = "FRESH_PROCESS_REPORT "

# A primeira chamada real ao completion() faz o pydantic avisar, um por tipo,
# sobre os TypedDict com ReadOnly que o próprio LiteLLM define. É ruído da
# biblioteca: fica calado aqui, e só ele.
pytestmark = pytest.mark.filterwarnings(
    "ignore:Items? .* on TypedDict class .* (are|is) using the `ReadOnly` qualifier:UserWarning"
)

_MESSAGES = [{"role": "user", "content": "ping"}]
_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
# Resposta de chat no formato OpenAI, que é o que o endpoint da Z.ai devolve.
_RESPONSE = {
    "id": "chatcmpl-teste",
    "object": "chat.completion",
    "created": 0,
    "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}}],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
}


class _ImmediateLoop:
    """Duble do loop de eventos: roda a corrotina até o fim, na hora.

    Depois da chamada ao provedor, o log de serviço do LiteLLM pede um loop ao
    ``asyncio``. Com o socket bloqueado, o loop do Windows não termina de nascer
    e deixa um aviso de ``__del__`` cair em outro teste; este dublê não usa socket.
    """

    def is_closed(self) -> bool:
        return False

    def is_running(self) -> bool:
        return False

    def run_until_complete(self, coro: Coroutine[Any, Any, Any]) -> None:
        try:
            coro.send(None)
        except StopIteration:
            return
        finally:
            coro.close()


def _yaml_aliases() -> list[str]:
    return list(load_aliases(LITELLM_YAML))


def _mock_transport(**kwargs: Any) -> Any:
    """``completion`` do LiteLLM com resposta fixa: ele não pula a validação de parâmetros."""
    return litellm.completion(**kwargs, mock_response="ok")


def _yaml_without_the_allowed_param(target: Path) -> Path:
    """Cópia do YAML sem o ``allowed_openai_params`` da reserva: o YAML do dia do bug."""
    raw: Any = yaml.safe_load(LITELLM_YAML.read_text(encoding="utf-8"))
    for item in raw["model_list"]:
        if item["model_name"] == GLM54_FALLBACK_ALIAS:
            item["litellm_params"].pop("allowed_openai_params", None)
    target.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return target


def _model_table_from_the_lock() -> dict[str, Any]:
    """A tabela de modelos que veio no LiteLLM do lock, como o import a carrega."""
    return litellm.get_model_cost_map(url=litellm.model_cost_map_url)


def _table_that_knows(model: str) -> dict[str, Any]:
    """A tabela do lock no dia em que o LiteLLM publicar ``model``.

    A entrada nova copia a de um modelo do mesmo provedor que o lock já marca
    como de raciocínio: é isso que basta ao LiteLLM para aceitar o ``thinking``.
    """
    table = _model_table_from_the_lock()
    provider = model.partition("/")[0]
    reasoning_entry = next(
        entry
        for entry in table.values()
        if entry.get("litellm_provider") == provider and entry.get("supports_reasoning")
    )
    return {**table, model: dict(reasoning_entry)}


@contextmanager
def _using_model_table(table: dict[str, Any]) -> Iterator[None]:
    """Põe ``table`` como a tabela de modelos do LiteLLM e devolve a anterior no fim."""
    previous = litellm.model_cost
    adopt_model_cost_map(table)
    try:
        yield
    finally:
        adopt_model_cost_map(previous)


def _complete_through_litellm(
    alias: str,
    config_path: Path | str = LITELLM_YAML,
    *,
    transport: Callable[..., Any] | None = None,
) -> LlmResponse:
    """``LlmClient.complete`` pelo LiteLLM de verdade, com a tabela do lock em uso.

    É a costura dos testes daqui: o cliente monta os argumentos e o LiteLLM os
    valida contra a tabela que veio no lock, não contra uma que outro módulo
    possa ter baixado da rede antes.
    """
    with _using_model_table(_model_table_from_the_lock()):
        client = LlmClient(config_path, transport=transport)
        return client.complete(alias, _MESSAGES, schema=_SCHEMA)


@pytest.mark.parametrize("alias", _yaml_aliases())
def test_every_alias_passes_litellm_param_validation(alias: str) -> None:
    config = resolve(load_aliases(LITELLM_YAML), alias)

    response = _complete_through_litellm(alias, transport=_mock_transport)

    assert response.text == "ok"
    # Quem respondeu foi o modelo do próprio alias, não uma reserva dele.
    assert response.model == config.model


def test_glm54_fallback_sends_thinking_to_the_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    config = resolve(load_aliases(LITELLM_YAML), GLM54_FALLBACK_ALIAS)
    monkeypatch.setenv(config.api_key_env, "chave-ficticia")
    monkeypatch.setattr(asyncio, "get_event_loop", lambda: _ImmediateLoop())
    sent_requests: list[httpx.Request] = []
    real_send = httpx.Client.send

    # Só o POST ao endpoint do alias recebe a resposta pronta; qualquer outro
    # pedido do LiteLLM (se ele buscou a tabela em segundo plano, repete a
    # busca) segue para o envio de verdade.
    def patched_send(self: httpx.Client, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        if request.method == "POST" and str(request.url).startswith(config.api_base):
            sent_requests.append(request)
            return httpx.Response(200, json=_RESPONSE, request=request)
        return real_send(self, request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", patched_send)

    response = _complete_through_litellm(GLM54_FALLBACK_ALIAS)

    assert response.text == "ok"
    assert len(sent_requests) == 1
    request = sent_requests[0]
    assert str(request.url) == f"{config.api_base}/chat/completions"
    body = json.loads(request.content)
    assert body["model"] == config.model.removeprefix("zai/")
    assert body["thinking"] == {"type": "disabled"}


def test_regression_stays_red_even_if_the_loaded_table_knows_the_model(tmp_path: Path) -> None:
    """Sem ``allowed_openai_params``, a reserva cai mesmo se a tabela já conhece o modelo.

    O LiteLLM troca a tabela dele pela da rede no primeiro import, e a da rede
    muda sem passar pelo lock. No dia em que ela publicar o modelo da reserva,
    o teste de regressão ficaria verde sem o conserto — a menos que a validação
    rode contra a tabela que veio no lock.
    """
    yaml_without_the_fix = _yaml_without_the_allowed_param(tmp_path / "litellm.yaml")
    config = resolve(load_aliases(LITELLM_YAML), GLM54_FALLBACK_ALIAS)

    # Em cena, uma tabela que já conhece o modelo. Sem trava, o YAML sem o
    # conserto passa pela validação: é o falso verde que este teste fecha.
    with _using_model_table(_table_that_knows(config.model)):
        LlmClient(yaml_without_the_fix, transport=_mock_transport).complete(
            GLM54_FALLBACK_ALIAS, _MESSAGES, schema=_SCHEMA
        )

        # Com a tabela do lock em uso — o que os testes de regressão fazem —,
        # e ainda com a tabela hostil em cena, o YAML sem o conserto cai com a
        # mensagem do LiteLLM.
        with pytest.raises(LlmProviderError, match=re.escape(LITELLM_REFUSAL)):
            _complete_through_litellm(
                GLM54_FALLBACK_ALIAS, yaml_without_the_fix, transport=_mock_transport
            )


def test_fresh_process_imports_and_runs_without_the_network() -> None:
    """Num processo novo, este arquivo importa e roda sem uma tentativa de rede.

    O LiteLLM baixa a tabela de modelos no primeiro ``import``, que acontece na
    coleta — antes do bloqueio de socket do ``conftest.py``, que só vale durante
    cada teste. Aqui a rede é bloqueada antes de qualquer import e o ambiente
    pede a tabela remota (``LITELLM_LOCAL_MODEL_COST_MAP=False``): a proteção
    tem de vir do próprio módulo, sem configuração manual.
    """
    run = subprocess.run(
        [sys.executable, "-", str(Path(__file__).resolve())],
        input=_FRESH_PROCESS_PROGRAM,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "LITELLM_LOCAL_MODEL_COST_MAP": "False", "PYTHONIOENCODING": "utf-8"},
        timeout=300,
        check=False,
    )
    output = f"{run.stdout}\n{run.stderr}"
    report_lines = [
        line for line in run.stdout.splitlines() if line.startswith(_FRESH_PROCESS_REPORT_PREFIX)
    ]
    assert report_lines, f"o processo isolado não chegou ao fim:\n{output}"
    report = json.loads(report_lines[-1].removeprefix(_FRESH_PROCESS_REPORT_PREFIX))
    attempts = report["network_attempts"]

    assert attempts == 0, f"o LiteLLM foi à rede {attempts} vez(es) no processo isolado:\n{output}"
    assert report["status"] == 0, f"status {report['status']} no processo isolado:\n{output}"
    assert report["collected"] > 0
    assert report["outcomes"] == {"passed": report["collected"]}
