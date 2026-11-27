#!/bin/sh
# Cria a coluna da carga em texto na série do wger (T-128, RF-20):
# `manager_workoutlog.weight_text`, texto de até 60 caracteres, anulável.
#
# Uso, da raiz do repositório, com o banco de pé e o schema `coach` migrado:
#   sh deploy/wger/add-weight-text-column.sh
#
# O SQL roda dentro do container `db` (psql pelo socket local: não pede senha),
# numa transação só: primeiro o snapshot das rotinas em `coach.routine_snapshot`
# (deploy/wger/routine-snapshot.sql), depois a coluna. Se o snapshot não for
# gravado, nada é escrito no wger e o script sai com erro. Espera no máximo 5 s
# por um lock; passou disso, desiste sem escrever (rode de novo).
#
# Idempotente: com a coluna já criada, não muda nada no wger (o snapshot é
# gravado a cada execução). Não há migração do Django para essa coluna: ela vem
# deste SQL, para não disputar número de migração com o wger a cada versão
# (docs/DEPLOY.md, «wger com a coluna de texto»).
#
# Imprime a definição da coluna; sai com erro se ela existir com outra definição.
set -eu

here=$(dirname "$0")
expected_definition='weight_text character varying(60) NULL'
reason='deploy/wger/add-weight-text-column.sh: coluna manager_workoutlog.weight_text'

if ! column_definition=$({
    cat <<'SQL'
SET client_min_messages = warning;
BEGIN;
SET LOCAL lock_timeout = '5s';
SQL
    cat "$here/routine-snapshot.sql"
    cat <<'SQL'
ALTER TABLE manager_workoutlog
ADD COLUMN IF NOT EXISTS weight_text varchar(60) NULL;
COMMIT;
SELECT column_name || ' ' || data_type || '(' || character_maximum_length || ') '
       || CASE is_nullable WHEN 'YES' THEN 'NULL' ELSE 'NOT NULL' END
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name = 'manager_workoutlog'
  AND column_name = 'weight_text';
SQL
} | docker compose exec -T db sh -c \
    'exec psql -X -q -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -v snapshot_reason="$1"' \
    sh "$reason"); then
    echo "ERRO: nada foi escrito no wger: o snapshot em coach.routine_snapshot ou a coluna" >&2
    echo "      falhou (veja o erro do psql acima). Confira que o schema coach está migrado" >&2
    echo "      e rode de novo." >&2
    exit 1
fi

if [ "$column_definition" != "$expected_definition" ]; then
    echo "ERRO: manager_workoutlog.weight_text existe com outra definição: '$column_definition'" >&2
    echo "      esperado: '$expected_definition'. Nada foi alterado; revise à mão." >&2
    exit 1
fi
echo "$column_definition"
