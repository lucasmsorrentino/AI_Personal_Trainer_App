"""Migração inicial do Alembic: cria as quatro tabelas da F1 e volta limpa.

O schema ``coach`` não é criado aqui — ele vem da inicialização do Postgres da
stack (T-004); sem ele, o Alembic falha com mensagem clara.
"""

import pytest

F1_TABLES = frozenset(
    {
        "athlete_profile",
        "plan_version",
        "routine_snapshot",
        "llm_call",
    }
)


@pytest.mark.docker
def test_upgrade_head_creates_the_four_f1_tables(database) -> None:
    """``upgrade head`` num banco com o schema ``coach`` cria as quatro tabelas."""
    database.downgrade_base()
    database.upgrade_head()

    assert database.tables_in_schema() >= F1_TABLES


@pytest.mark.docker
def test_downgrade_base_leaves_schema_without_f1_tables(database) -> None:
    """``downgrade base`` devolve o schema sem nenhuma tabela da F1."""
    database.upgrade_head()
    database.downgrade_base()

    assert F1_TABLES.isdisjoint(database.tables_in_schema())


@pytest.mark.docker
def test_upgrade_without_coach_schema_fails_with_clear_message(bare_database) -> None:
    """Sem o schema ``coach``, o Alembic para antes de criar qualquer tabela."""
    with pytest.raises(RuntimeError, match="schema 'coach' não existe"):
        bare_database.upgrade_head()

    assert bare_database.tables_in_schema() == set()
