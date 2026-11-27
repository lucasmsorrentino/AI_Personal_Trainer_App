"""Engine e sessão do banco do Coach a partir de ``COACH_DATABASE_URL``.

A URL nasce no ``.env`` do notebook e chega pelo ambiente (compose); testes
passam URL explícita. Sem URL não há engine: o erro diz o que falta.
"""

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from coach.settings import Settings


def build_engine(database_url: str | None = None, *, settings: Settings | None = None) -> Engine:
    """Cria a engine do Postgres; a URL explícita ganha de ``COACH_DATABASE_URL``."""
    url = database_url
    if url is None:
        url = (settings or Settings()).database_url
    if not url:
        raise ValueError("COACH_DATABASE_URL não definido: informe a URL do Postgres do Coach.")
    return create_engine(url, pool_pre_ping=True)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Fábrica de sessões ligada à engine; leitura pós-commit sem nova consulta."""
    return sessionmaker(bind=engine, expire_on_commit=False)
