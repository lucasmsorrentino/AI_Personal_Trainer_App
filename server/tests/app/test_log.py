"""Contrato do log do Coach: JSON numa linha por evento, nível da configuração."""

import json
import logging

from coach.log import configure_logging


def test_log_line_is_json_with_level_from_config(capsys) -> None:
    try:
        configure_logging("warning")

        logging.getLogger("coach.prova").info("evento abaixo do nível")
        logging.getLogger("coach.prova").warning("evento de aviso")

        linhas = capsys.readouterr().err.strip().splitlines()
        assert len(linhas) == 1, linhas
        evento = json.loads(linhas[0])
        assert evento["level"] == "WARNING"
        assert evento["event"] == "evento de aviso"
        assert "time" in evento
    finally:
        logging.getLogger().handlers.clear()
        logging.getLogger().setLevel(logging.NOTSET)
