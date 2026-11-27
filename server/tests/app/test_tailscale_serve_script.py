"""O ``deploy/tailscale-serve.sh`` publica sem apagar nem sobrescrever rotas.

No notebook rodam serviços que não são desta stack (o ``hermes`` na 8642 do IP
do tailnet). Por isso a publicação do T-029 nunca usa ``tailscale serve reset``
— que apagaria a configuração inteira do serve — e, desde a revisão 1 (R2),
decide o que fazer com cada rota **antes** de escrever qualquer coisa, lendo
``tailscale serve status --json``:

- porta livre → publica;
- rota já aponta para o destino desta stack → não faz nada (idempotente);
- rota aponta para outro destino → sai com erro citando a rota, **sem
  publicar nada** (nenhuma escrita parcial).

Desde a volta da revisão 2 (V1), a idempotência é pela **identidade da rota**:
conta como «desta stack» somente TCP em HTTPS, uma única chave de ``Web`` na
porta, handler único no caminho ``/``, só o campo ``Proxy`` apontando para o
destino desta stack e sem Funnel. Qualquer outra coisa na porta — handler
``Path``/``Text``/``Redirect``, proxy só num subcaminho, ``TCPForward``, Funnel
ligado — é conflito e aborta antes de qualquer publicação.

Os testes de comportamento rodam o script de verdade com um ``tailscale``
simulado no ``PATH``: um executável falso que grava cada chamada e devolve o
``--json`` completo do caso. Os casos V2/E1 rodam numa raiz sintética com
``.env`` opcional: a fonte de cada porta é decidida pela **presença** — a
variável definida no ambiente vence, mesmo vazia; senão vale a última linha
``NOME=`` do ``.env``, mesmo vazia; senão o padrão — e o valor escolhido
sempre passa pela validação: vazio é erro de configuração, não padrão (E1,
diferença deliberada do Compose, que aplicaria o padrão).
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO / "deploy" / "tailscale-serve.sh"
_FQDN = "notebook.tailnet.ts.net"
_PORTAS_ENV = ("WGER_HTTP_PORT", "POWERSYNC_HTTP_PORT", "COACH_HTTP_PORT")

_FAKE_TAILSCALE = """\
#!/bin/sh
printf '%s\\n' "$*" >> "$T029_CALLS"
case "$*" in
  "serve status --json") cat "$T029_STATUS" ;;
  "serve status") echo "(tailscale simulado)" ;;
esac
exit 0
"""

_FAKE_PYTHON3 = """\
#!/bin/sh
exec "$T029_PYTHON" "$@"
"""


def test_serve_script_never_resets() -> None:
    """O script não contém ``tailscale serve reset`` em nenhum lugar."""
    assert "serve reset" not in _SCRIPT.read_text(encoding="utf-8")


def test_serve_script_lists_status_before_publishing() -> None:
    """O ``serve status`` aparece antes do primeiro ``serve --bg`` do script."""
    texto = _SCRIPT.read_text(encoding="utf-8")
    idx_status = texto.find("serve status")
    idx_publicacao = texto.find("serve --bg")
    assert idx_status != -1, "script deve listar tailscale serve status antes de publicar"
    assert idx_publicacao != -1, "script deve publicar com tailscale serve --bg"
    assert idx_status < idx_publicacao


def test_serve_script_aponta_o_coach_para_o_loopback() -> None:
    """R1: o destino do Coach é o loopback do host, sem ``docker inspect``.

    O IP do container muda a cada recriação; a porta publicada pelo compose em
    ``127.0.0.1`` (``COACH_HTTP_PORT``) é fixa.
    """
    texto = _SCRIPT.read_text(encoding="utf-8")
    assert "COACH_HTTP_PORT" in texto, "o destino do Coach vem de COACH_HTTP_PORT"
    assert "127.0.0.1" in texto, "o destino do Coach é o loopback do host"
    assert "docker inspect" not in texto
    assert "docker compose" not in texto


def _rodar_script(
    tmp_path: Path,
    status: dict[str, object],
    env_extra: dict[str, str] | None = None,
    env_arquivo: str | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Roda o script com ``tailscale`` simulado que devolve o JSON completo.

    O script roda numa raiz sintética (``cwd``) que pode ter um ``.env``
    sintético — as portas do ambiente são limpas para o caso ser determinístico.
    """
    sh = shutil.which("sh") or shutil.which("bash")
    if sh is None:
        pytest.skip("sem sh/bash para rodar deploy/tailscale-serve.sh (script POSIX)")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for nome, conteudo in (
        ("tailscale", _FAKE_TAILSCALE),
        ("python3", _FAKE_PYTHON3),
    ):
        falso = bin_dir / nome
        falso.write_text(conteudo, encoding="utf-8", newline="\n")
        falso.chmod(0o755)
    status_file = tmp_path / "status.json"
    status_file.write_text(json.dumps(status), encoding="utf-8")
    calls = tmp_path / "calls.log"
    calls.touch()
    raiz = tmp_path / "raiz"
    raiz.mkdir()
    if env_arquivo is not None:
        (raiz / ".env").write_text(env_arquivo, encoding="utf-8", newline="\n")
    env = os.environ.copy()
    for nome in _PORTAS_ENV:
        env.pop(nome, None)
    env.update(env_extra or {})
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    env["T029_CALLS"] = str(calls)
    env["T029_STATUS"] = str(status_file)
    env["T029_PYTHON"] = sys.executable
    proc = subprocess.run(
        [sh, _SCRIPT.as_posix()],
        cwd=raiz,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    publicacoes = [
        linha
        for linha in calls.read_text(encoding="utf-8").splitlines()
        if "--bg" in linha
    ]
    return proc, publicacoes


def _status_nossa(rotas: dict[str, str]) -> dict[str, object]:
    """Retrato completo de um serve que é exatamente o desta stack."""
    return {
        "TCP": {porta: {"HTTPS": True} for porta in rotas},
        "Web": {
            f"{_FQDN}:{porta}": {"Handlers": {"/": {"Proxy": destino}}}
            for porta, destino in rotas.items()
        },
    }


def _rodar_script_com_status(
    tmp_path: Path, rotas: dict[str, str]
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Roda o script com o retrato realista das rotas dadas (porta → destino)."""
    return _rodar_script(tmp_path, _status_nossa(rotas))


def test_rota_de_outro_destino_aborta_sem_publicar_nada(tmp_path: Path) -> None:
    """R2: rota alheia na 8443 → saída != 0, zero publicações, erro cita a rota."""
    proc, publicacoes = _rodar_script_com_status(
        tmp_path, {"8443": "http://127.0.0.1:9999"}
    )
    assert proc.returncode != 0, "conflito de rota deve abortar o script"
    assert publicacoes == [], "nenhuma rota pode ser publicada quando há conflito"
    saida = proc.stdout + proc.stderr
    assert "8443" in saida, "o erro deve citar a porta em conflito"
    assert "9999" in saida, "o erro deve citar o destino já publicado na porta"


def test_portas_livres_publica_as_tres_rotas(tmp_path: Path) -> None:
    """R2: sem rotas no serve, as três portas da stack são publicadas."""
    proc, publicacoes = _rodar_script_com_status(tmp_path, {})
    assert proc.returncode == 0, proc.stderr
    assert sorted(publicacoes) == [
        "serve --bg --https=10000 http://127.0.0.1:8083",
        "serve --bg --https=443 http://127.0.0.1:8081",
        "serve --bg --https=8443 http://127.0.0.1:8082",
    ]


def test_rotas_da_propria_stack_nao_publica_de_novo(tmp_path: Path) -> None:
    """R2: rotas já apontando para esta stack → saída 0 e zero publicações."""
    proc, publicacoes = _rodar_script_com_status(
        tmp_path,
        {
            "443": "http://127.0.0.1:8081",
            "8443": "http://127.0.0.1:8082",
            "10000": "http://127.0.0.1:8083",
        },
    )
    assert proc.returncode == 0, proc.stderr
    assert publicacoes == [], "rota já certa não pode ser publicada de novo"


@pytest.mark.parametrize(
    "handler",
    [
        {"Path": "/srv/outro-servico"},
        {"Text": "outro-servico"},
        {"Redirect": "https://outro.tailnet.ts.net"},
    ],
    ids=["path", "text", "redirect"],
)
def test_handler_sem_proxy_na_raiz_e_conflito(
    tmp_path: Path, handler: dict[str, str]
) -> None:
    """V1: handler Path/Text/Redirect no `/` não é rota livre nem desta stack."""
    status = {
        "TCP": {"443": {"HTTPS": True}},
        "Web": {_FQDN + ":443": {"Handlers": {"/": handler}}},
    }
    proc, publicacoes = _rodar_script(tmp_path, status)
    assert proc.returncode != 0, "handler sem Proxy na raiz deve abortar"
    assert publicacoes == [], "conflito não pode publicar nada"
    saida = proc.stdout + proc.stderr
    assert "443" in saida, "o erro deve citar a porta"
    tipo = next(iter(handler))
    assert tipo in saida, "o erro deve citar o tipo do handler"
    assert handler[tipo] in saida, "o erro deve citar o valor do handler"


def test_proxy_sozinho_em_subcaminho_e_conflito(tmp_path: Path) -> None:
    """V1: proxy do destino desta stack só em `/sub/`, sem o `/`, não basta."""
    status = {
        "TCP": {"443": {"HTTPS": True}},
        "Web": {
            _FQDN + ":443": {
                "Handlers": {"/sub/": {"Proxy": "http://127.0.0.1:8081"}}
            }
        },
    }
    proc, publicacoes = _rodar_script(tmp_path, status)
    assert proc.returncode != 0, "proxy em subcaminho não é a rota desta stack"
    assert publicacoes == [], "conflito não pode publicar nada"
    saida = proc.stdout + proc.stderr
    assert "443" in saida and "/sub/" in saida


def test_texto_na_raiz_com_proxy_em_subcaminho_e_conflito(tmp_path: Path) -> None:
    """V1: `/` com Text mais `/sub/` com o proxy certo continua conflito."""
    status = {
        "TCP": {"443": {"HTTPS": True}},
        "Web": {
            _FQDN + ":443": {
                "Handlers": {
                    "/": {"Text": "outro-servico"},
                    "/sub/": {"Proxy": "http://127.0.0.1:8081"},
                }
            }
        },
    }
    proc, publicacoes = _rodar_script(tmp_path, status)
    assert proc.returncode != 0, "raiz servindo Text é conflito"
    assert publicacoes == [], "conflito não pode publicar nada"
    saida = proc.stdout + proc.stderr
    assert "443" in saida and "Text" in saida


def test_tcp_forward_na_porta_e_conflito(tmp_path: Path) -> None:
    """V1: porta em modo TCPForward (não HTTPS) é conflito, não rota livre."""
    status = {"TCP": {"8443": {"TCPForward": "127.0.0.1:9999"}}}
    proc, publicacoes = _rodar_script(tmp_path, status)
    assert proc.returncode != 0, "TCPForward na porta deve abortar"
    assert publicacoes == [], "conflito não pode publicar nada"
    saida = proc.stdout + proc.stderr
    assert "8443" in saida, "o erro deve citar a porta"
    assert "TCPForward" in saida, "o erro deve citar o modo do TCP"


def test_funnel_ligado_na_porta_e_conflito(tmp_path: Path) -> None:
    """V1: rota idêntica à desta stack com Funnel ligado é conflito."""
    status = _status_nossa(
        {
            "443": "http://127.0.0.1:8081",
            "8443": "http://127.0.0.1:8082",
            "10000": "http://127.0.0.1:8083",
        }
    )
    status["AllowFunnel"] = {_FQDN + ":443": True}
    proc, publicacoes = _rodar_script(tmp_path, status)
    assert proc.returncode != 0, "Funnel ligado na porta deve abortar"
    assert publicacoes == [], "conflito não pode publicar nada"
    saida = proc.stdout + proc.stderr
    assert "443" in saida and "Funnel" in saida


def test_duas_chaves_web_na_mesma_porta_e_conflito(tmp_path: Path) -> None:
    """V1: duas chaves de Web terminando na porta não são «uma única chave»."""
    destino = "http://127.0.0.1:8081"
    status = {
        "TCP": {"443": {"HTTPS": True}},
        "Web": {
            _FQDN + ":443": {"Handlers": {"/": {"Proxy": destino}}},
            "outro.tailnet.ts.net:443": {"Handlers": {"/": {"Proxy": destino}}},
        },
    }
    proc, publicacoes = _rodar_script(tmp_path, status)
    assert proc.returncode != 0, "mais de uma chave de Web na porta deve abortar"
    assert publicacoes == [], "conflito não pode publicar nada"


def test_proxy_com_barra_no_fim_e_nossa_rota(tmp_path: Path) -> None:
    """V1: destino publicado com `/` no fim é aceito como a rota desta stack."""
    proc, publicacoes = _rodar_script_com_status(
        tmp_path,
        {
            "443": "http://127.0.0.1:8081/",
            "8443": "http://127.0.0.1:8082",
            "10000": "http://127.0.0.1:8083",
        },
    )
    assert proc.returncode == 0, proc.stderr
    assert publicacoes == [], "rota já certa não pode ser publicada de novo"


def test_porta_do_env_publica_o_destino_dela(tmp_path: Path) -> None:
    """V2: COACH_HTTP_PORT=18083 só no `.env` publica a 10000 nele (E2)."""
    proc, publicacoes = _rodar_script(
        tmp_path,
        _status_nossa({}),
        env_arquivo="COACH_HTTP_PORT=18083\n",
    )
    assert proc.returncode == 0, proc.stderr
    assert "serve --bg --https=10000 http://127.0.0.1:18083" in publicacoes
    assert "serve --bg --https=443 http://127.0.0.1:8081" in publicacoes
    assert "serve --bg --https=8443 http://127.0.0.1:8082" in publicacoes
    assert len(publicacoes) == 3


def test_porta_do_env_com_rota_ja_nele_e_idempotente(tmp_path: Path) -> None:
    """V2: rota já publicada na porta do `.env` → zero publicações, saída 0."""
    proc, publicacoes = _rodar_script(
        tmp_path,
        _status_nossa(
            {
                "443": "http://127.0.0.1:8081",
                "8443": "http://127.0.0.1:8082",
                "10000": "http://127.0.0.1:18083",
            }
        ),
        env_arquivo="COACH_HTTP_PORT=18083\n",
    )
    assert proc.returncode == 0, proc.stderr
    assert publicacoes == [], "rota já certa não pode ser publicada de novo"


def test_porta_exportada_vence_o_env_arquivo(tmp_path: Path) -> None:
    """V2: a variável exportada no ambiente vence a linha do `.env` (guarda)."""
    proc, publicacoes = _rodar_script(
        tmp_path,
        _status_nossa({}),
        env_extra={"COACH_HTTP_PORT": "8083"},
        env_arquivo="COACH_HTTP_PORT=18083\n",
    )
    assert proc.returncode == 0, proc.stderr
    assert "serve --bg --https=10000 http://127.0.0.1:8083" in publicacoes
    assert "serve --bg --https=10000 http://127.0.0.1:18083" not in publicacoes


def test_porta_invalida_do_env_aborta_sem_publicar(tmp_path: Path) -> None:
    """V2: valor fora de 1–65535 aborta antes de qualquer publicação."""
    proc, publicacoes = _rodar_script(
        tmp_path,
        _status_nossa({}),
        env_arquivo="COACH_HTTP_PORT=70000\n",
    )
    assert proc.returncode != 0, "porta inválida deve abortar"
    assert publicacoes == [], "porta inválida não pode publicar nada"
    saida = proc.stdout + proc.stderr
    assert "COACH_HTTP_PORT" in saida and "70000" in saida


def test_porta_do_env_com_aspas_e_fim_de_linha_crlf(tmp_path: Path) -> None:
    """V2: aspas em volta do valor e `\\r` no fim do `.env` são tolerados."""
    proc, publicacoes = _rodar_script(
        tmp_path,
        _status_nossa({}),
        env_arquivo='COACH_HTTP_PORT="18083"\r\n',
    )
    assert proc.returncode == 0, proc.stderr
    assert "serve --bg --https=10000 http://127.0.0.1:18083" in publicacoes


@pytest.mark.parametrize("env_name", _PORTAS_ENV)
def test_empty_exported_port_variable_is_error_even_with_valid_env_line(
    tmp_path: Path, env_name: str
) -> None:
    """E1: variável exportada vazia vale o valor dela; o `.env` nem é consultado.

    Diferença deliberada do Compose (que aplicaria o padrão): valor vazio é
    erro de configuração — saída 1 e zero publicações, antes de qualquer coisa.
    """
    proc, publish_calls = _rodar_script(
        tmp_path,
        _status_nossa({}),
        env_extra={env_name: ""},
        env_arquivo=f"{env_name}=18083\n",
    )
    assert proc.returncode == 1, "variável definida vazia deve abortar com saída 1"
    assert publish_calls == [], "erro de porta não pode publicar nada"
    output = proc.stdout + proc.stderr
    assert env_name in output, "o erro deve citar o nome da variável"
    assert "18083" not in output, "com a variável definida, o .env não é consultado"


@pytest.mark.parametrize("env_name", _PORTAS_ENV)
def test_blank_port_line_in_env_file_is_error_without_exported_variable(
    tmp_path: Path, env_name: str
) -> None:
    """E1: linha `NOME=` vazia no `.env`, sem variável no ambiente, é erro."""
    proc, publish_calls = _rodar_script(
        tmp_path,
        _status_nossa({}),
        env_arquivo=f"{env_name}=\n",
    )
    assert proc.returncode == 1, "linha vazia no .env deve abortar com saída 1"
    assert publish_calls == [], "erro de porta não pode publicar nada"
    output = proc.stdout + proc.stderr
    assert env_name in output, "o erro deve citar o nome da variável"
