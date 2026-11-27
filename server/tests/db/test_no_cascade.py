"""Sem apagar nada: nenhuma FK do schema ``coach`` carrega cascata de deleção."""

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from coach.db import models

F1_TABLES = frozenset(
    {
        "athlete_profile",
        "plan_version",
        "routine_snapshot",
        "llm_call",
    }
)

EXPECTED_FKS = frozenset(
    {
        ("plan_version", "athlete_profile_id", "athlete_profile"),
        ("routine_snapshot", "plan_version_id", "plan_version"),
        ("llm_call", "plan_version_id", "plan_version"),
    }
)


def _metadata_fks() -> set[tuple[str, str, str]]:
    found = set()
    for table in models.Base.metadata.tables.values():
        for fk in table.foreign_keys:
            found.add((table.name, fk.parent.name, fk.column.table.name))
    return found


def test_f1_tables_live_in_coach_schema() -> None:
    """As quatro tabelas da F1 estão declaradas no schema ``coach``."""
    schemas = {table.name: table.schema for table in models.Base.metadata.tables.values()}

    for name in F1_TABLES:
        assert schemas.get(name) == "coach", f"{name} deveria estar no schema coach"


def test_expected_fks_exist_without_delete_cascade() -> None:
    """As três FKs da F1 existem — nem a mais, nem a menos — e sem ``ondelete``."""
    assert _metadata_fks() == EXPECTED_FKS

    for table in models.Base.metadata.tables.values():
        for fk in table.foreign_keys:
            assert fk.ondelete is None, f"{table.name}.{fk.parent.name} definiu ondelete"
            assert fk.onupdate is None, f"{table.name}.{fk.parent.name} definiu onupdate"


def test_create_table_ddl_has_no_delete_or_cascade() -> None:
    """O DDL gerado para o Postgres não contém ``ON DELETE`` nem ``CASCADE``."""
    dialect = postgresql.dialect()
    for table in models.Base.metadata.tables.values():
        ddl = str(CreateTable(table).compile(dialect=dialect))

        assert "ON DELETE" not in ddl, f"DDL de {table.name} traz ON DELETE:\n{ddl}"
        assert "CASCADE" not in ddl, f"DDL de {table.name} traz CASCADE:\n{ddl}"
