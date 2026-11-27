"""O vigia do Wi-Fi reconecta o wlo1 quando o NetworkManager desiste (T-193).

Costura: o próprio instalador, ``deploy/wifi-watchdog-install.sh``. O teste extrai
dele o trecho do vigia — o heredoc de ``/usr/local/sbin/wifi-watchdog`` — e o roda
com ``sh``, com ``nmcli``, ``sleep`` e ``logger`` falsos no ``PATH``, que gravam
cada chamada num registro. O registro do ``nmcli`` traz a chamada inteira, com os
argumentos, e os testes conferem que consulta e reconexão recebem o ``wlo1`` —
nunca outra interface. O ``nmcli`` falso responde à consulta de estado com a
próxima linha de um roteiro, no formato do comando real (``60 (need-auth)``); o
número chega ao vigia pelo ``cut`` dele, como no notebook.

Oráculo: a tabela de estados do NetworkManager (``NMDeviceState``), escrita à mão:
20 indisponível, 30 desconectado, 40–90 conectando (60 = ``need-auth``, esperando a
senha), 100 conectado.

Não cobre: o NetworkManager real e o systemd. A conferência é no notebook, depois
da instalação (``docs/DEPLOY.md`` §0).
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_INSTALLER = Path(__file__).resolve().parents[2] / "deploy" / "wifi-watchdog-install.sh"
_OPENING = "cat > /usr/local/sbin/wifi-watchdog <<'EOF'"
_MARK = "t193-fakes"

# Cada falso grava uma linha por chamada no registro: o nmcli com os argumentos
# recebidos, o sleep e o logger como foram chamados.
_FAKES = {
    "nmcli": """\
#!/bin/sh
# `device show` (a consulta de estado) devolve a próxima linha do roteiro;
# `device connect` sai com T193_CONNECT_STATUS. Os dois gravam a chamada inteira
# no registro, com os argumentos: o teste prova que a interface é o wlo1.
case "$*" in
  *"device show"*)
    printf 'nmcli %s\\n' "$*" >> "$T193_CALLS"
    n=$(( $(cat "$T193_QUERIES") + 1 ))
    printf '%s\\n' "$n" > "$T193_QUERIES"
    sed -n "${n}p" "$T193_STATES"
    ;;
  *"device connect"*)
    printf 'nmcli %s\\n' "$*" >> "$T193_CALLS"
    exit "$T193_CONNECT_STATUS"
    ;;
  *)
    printf 'nmcli falso: comando inesperado (%s)\\n' "$*" >&2
    exit 99
    ;;
esac
""",
    "sleep": """\
#!/bin/sh
printf 'sleep %s\\n' "$*" >> "$T193_CALLS"
""",
    "logger": """\
#!/bin/sh
printf 'journal %s\\n' "$*" >> "$T193_CALLS"
""",
}

# Os três comandos têm de resolver para a pasta marcada. O caminho não serve para
# conferir: o sh do Git enxerga a pasta temporária com outro nome.
_FAKES_ON_PATH = (
    "for name in nmcli sleep logger; do "
    'dir=$(dirname "$(command -v "$name")") || exit 1; '
    f'[ "$(cat "$dir/{_MARK}")" = T-193 ] || exit 1; '
    "done"
)


def _watchdog() -> str:
    """O trecho do vigia: o heredoc que o instalador grava em ``/usr/local/sbin/wifi-watchdog``."""
    lines = _INSTALLER.read_text(encoding="utf-8").splitlines()
    openings = [index for index, line in enumerate(lines) if line == _OPENING]
    assert len(openings) == 1, (
        f"o instalador grava /usr/local/sbin/wifi-watchdog em {len(openings)} heredoc(s); "
        "o teste extrai um"
    )
    start = openings[0] + 1
    try:
        end = lines.index("EOF", start)
    except ValueError as error:
        raise AssertionError("o heredoc do vigia não fecha com EOF") from error
    body = lines[start:end]
    assert body[0] == "#!/bin/sh", "o vigia é um script POSIX, que o serviço roda com sh"
    return "\n".join(body) + "\n"


def _run_watchdog(tmp_path: Path, states: list[str], connect_status: int = 0) -> list[str]:
    """Roda o vigia com os falsos no ``PATH``; devolve o registro, uma chamada por linha.

    ``states`` é o roteiro: o que cada consulta de estado devolve, na ordem.
    ``connect_status`` é a saída da reconexão pedida ao NetworkManager (0: deu certo).
    """
    sh = shutil.which("sh") or shutil.which("bash")
    if sh is None:
        pytest.skip("sem sh/bash para rodar o vigia do Wi-Fi (script POSIX)")
    fake_dir = tmp_path / "bin"
    fake_dir.mkdir()
    for name, content in _FAKES.items():
        fake = fake_dir / name
        fake.write_text(content, encoding="utf-8", newline="\n")
        fake.chmod(0o755)
    (fake_dir / _MARK).write_text("T-193\n", encoding="utf-8", newline="\n")
    calls = tmp_path / "calls.log"
    calls.touch()
    queries = tmp_path / "queries"
    queries.write_text("0\n", encoding="utf-8", newline="\n")
    states_file = tmp_path / "states"
    states_file.write_text(
        "".join(f"{state}\n" for state in states), encoding="utf-8", newline="\n"
    )
    watchdog = tmp_path / "wifi-watchdog"
    watchdog.write_text(_watchdog(), encoding="utf-8", newline="\n")

    env = os.environ.copy()
    env["PATH"] = str(fake_dir) + os.pathsep + env.get("PATH", "")
    env["T193_CALLS"] = calls.as_posix()
    env["T193_QUERIES"] = queries.as_posix()
    env["T193_STATES"] = states_file.as_posix()
    env["T193_CONNECT_STATUS"] = str(connect_status)

    # Antes de qualquer execução do vigia: sem os falsos no lugar, ele chamaria o
    # nmcli da máquina que roda o teste.
    found = subprocess.run(
        [sh, "-c", _FAKES_ON_PATH],
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    assert found.returncode == 0, (
        f"nmcli, sleep ou logger não resolvem para os falsos de {fake_dir}:\n{found.stderr}"
    )
    proc = subprocess.run(
        [sh, watchdog.as_posix()],
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    # O vigia é um oneshot do systemd: sai com 0 sempre que dá conta do estado.
    assert proc.returncode == 0, f"o vigia saiu com {proc.returncode}:\n{proc.stderr}"
    return calls.read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        pytest.param(
            ["100 (connected)"],
            ["nmcli -g GENERAL.STATE device show wlo1"],
            id="100-activated-does-nothing",
        ),
        pytest.param(
            ["50 (config)"],
            ["nmcli -g GENERAL.STATE device show wlo1"],
            id="50-connecting-does-nothing",
        ),
        pytest.param(
            ["60 (need-auth)", "100 (connected)"],
            [
                "nmcli -g GENERAL.STATE device show wlo1",
                "sleep 60",
                "nmcli -g GENERAL.STATE device show wlo1",
            ],
            id="60-that-becomes-100-only-waits",
        ),
        pytest.param(
            ["60 (need-auth)", "60 (need-auth)"],
            [
                "nmcli -g GENERAL.STATE device show wlo1",
                "sleep 60",
                "nmcli -g GENERAL.STATE device show wlo1",
                "journal -t wifi-watchdog wlo1 no estado 60; pedindo reconexão",
                "nmcli device connect wlo1",
                "journal -t wifi-watchdog wlo1 reconectado",
            ],
            id="60-that-stays-60-reconnects",
        ),
        pytest.param(
            ["30 (disconnected)"],
            [
                "nmcli -g GENERAL.STATE device show wlo1",
                "journal -t wifi-watchdog wlo1 no estado 30; pedindo reconexão",
                "nmcli device connect wlo1",
                "journal -t wifi-watchdog wlo1 reconectado",
            ],
            id="30-disconnected-reconnects",
        ),
        pytest.param(
            ["20 (unavailable)"],
            [
                "nmcli -g GENERAL.STATE device show wlo1",
                "journal -t wifi-watchdog wlo1 no estado 20; pedindo reconexão",
                "nmcli device connect wlo1",
                "journal -t wifi-watchdog wlo1 reconectado",
            ],
            id="20-unavailable-reconnects",
        ),
        pytest.param(
            [""],
            [
                "nmcli -g GENERAL.STATE device show wlo1",
                "journal -t wifi-watchdog wlo1 no estado desconhecido; pedindo reconexão",
                "nmcli device connect wlo1",
                "journal -t wifi-watchdog wlo1 reconectado",
            ],
            id="empty-output-reconnects",
        ),
    ],
)
def test_the_watchdog_decides_by_the_device_state(
    tmp_path: Path, states: list[str], expected: list[str]
) -> None:
    assert _run_watchdog(tmp_path, states) == expected


def test_query_and_reconnection_target_the_wlo1_interface(tmp_path: Path) -> None:
    """Consulta e reconexão falam com o wlo1; nenhuma das duas usa outra interface."""
    calls = _run_watchdog(tmp_path, ["30 (disconnected)"])
    assert [line for line in calls if line.startswith("nmcli ")] == [
        "nmcli -g GENERAL.STATE device show wlo1",
        "nmcli device connect wlo1",
    ]


def test_a_failed_reconnection_is_logged_as_failed(tmp_path: Path) -> None:
    """Sem a rede de volta, o journal diz que a tentativa falhou: não anuncia sucesso."""
    assert _run_watchdog(tmp_path, ["30 (disconnected)"], connect_status=1) == [
        "nmcli -g GENERAL.STATE device show wlo1",
        "journal -t wifi-watchdog wlo1 no estado 30; pedindo reconexão",
        "nmcli device connect wlo1",
        "journal -t wifi-watchdog reconexão de wlo1 falhou; nova tentativa em 2 minutos",
    ]
