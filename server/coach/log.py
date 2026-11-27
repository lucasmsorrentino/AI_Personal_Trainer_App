"""Log estruturado do Coach: um JSON por linha, com fuso America/Sao_Paulo.

RNF Observabilidade da spec (logs em JSON, sem stack de monitoramento na v1);
o nível vem da configuração (``COACH_LOG_LEVEL``).
"""

import json
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

_TIMEZONE = ZoneInfo("America/Sao_Paulo")


class JsonFormatter(logging.Formatter):
    """Formata cada evento como uma linha única de JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, str] = {
            "time": datetime.now(_TIMEZONE).isoformat(timespec="seconds"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(log_level: str = "INFO") -> None:
    """Instala o log JSON na raiz com o nível vindo da configuração."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(log_level.upper())
