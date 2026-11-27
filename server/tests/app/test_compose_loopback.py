"""Os três serviços publicam portas só no loopback do host (revisão 1, R1).

O ``tailscale serve`` aponta para ``127.0.0.1`` — destino fixo, que não muda
quando os containers são recriados. O Coach era a exceção: o serve apontava
para o IP do container, que muda a cada recriação. Desde a R1, o ``coach``
publica ``127.0.0.1:${COACH_HTTP_PORT:-8083}:8080`` como wger e PowerSync.
"""

import re
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_COMPOSE = _REPO / "compose.yaml"
_ENV_EXAMPLE = _REPO / ".env.example"


def _bloco_do_servico(nome: str) -> str:
    """O trecho do ``compose.yaml`` entre ``  <nome>:`` e o serviço seguinte."""
    texto = _COMPOSE.read_text(encoding="utf-8")
    casou = re.search(rf"^  {re.escape(nome)}:\n(.*?)(?=^  \S|\Z)", texto, re.M | re.S)
    assert casou, f"serviço {nome} não encontrado no compose"
    return casou.group(0)


def test_coach_publica_porta_sozinha_no_loopback() -> None:
    """R1: o serviço coach publica ``127.0.0.1:${COACH_HTTP_PORT:-8083}:8080``."""
    bloco = _bloco_do_servico("coach")
    assert '"127.0.0.1:${COACH_HTTP_PORT:-8083}:8080"' in bloco, (
        "o coach precisa publicar a porta apenas no loopback do host, com "
        "COACH_HTTP_PORT configurável, como fazem wger e PowerSync"
    )


def test_env_example_traz_a_porta_do_coach_junto_das_outras() -> None:
    """R1: ``COACH_HTTP_PORT=8083`` aparece junto das outras portas loopback."""
    texto = _ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "WGER_HTTP_PORT=8081" in texto
    assert "POWERSYNC_HTTP_PORT=8082" in texto
    assert "COACH_HTTP_PORT=8083" in texto, (
        "a porta do coach no host precisa estar documentada no .env.example"
    )
