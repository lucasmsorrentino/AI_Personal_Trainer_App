# Migrações do schema `coach`

Migrações Alembic do Postgres do Coach. A URL do banco não fica em arquivo
versionado: o `migrations/env.py` lê `COACH_DATABASE_URL` do ambiente (o
compose injeta pelo `.env`), e os testes injetam `sqlalchemy.url` pela API.

## Regras

- **O schema `coach` não é criado aqui.** Ele nasce na primeira inicialização
  do Postgres da stack (`deploy/postgres/01-init-schemas.sh`, T-004). Sem ele,
  qualquer comando falha antes de escrever qualquer coisa, com mensagem clara
  apontando o script que cria o schema.
- **A tabela `alembic_version` mora no schema `coach`** (`version_table_schema`),
  porque o usuário do Coach não tem `USAGE` em nenhum outro schema.
- **Só cria; nada apaga.** Sem `DELETE` e sem `ON DELETE CASCADE` — snapshot e
  registro de chamadas são histórico (a guarda está em `tests/db/test_no_cascade.py`).

## Comandos

```bash
# aplica tudo (o container do Coach roda isto antes do uvicorn)
alembic upgrade head

# estado atual e histórico
alembic current
alembic history

# nova migração a partir dos modelos de coach/db/models.py
alembic revision --autogenerate -m "descricao curta"
```

## Pegadinha conhecida (custou um debug)

No `env.py`, qualquer `SELECT` antes do `context.configure` abre a transação
implícita da conexão. O Alembic passa a tratar a transação como externa (de
quem chamou), não comita, e o rollback no `close` apaga a migração inteira em
silêncio — `upgrade head` termina sem erro e sem tabelas. Por isso a checagem
do schema roda **dentro** de `context.begin_transaction()`, nunca antes.
