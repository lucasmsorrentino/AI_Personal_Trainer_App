#!/bin/sh
# Cria uma unidade de carga no catálogo do wger (`core_weightunit`) e imprime o id.
# A carga em texto (T-128, RF-20) usa a unidade de nome exato `texto`.
#
# Uso, da raiz do repositório, com o banco de pé e o schema `coach` migrado:
#   sh deploy/wger/add-weight-unit.sh texto
#
# O SQL roda dentro do container `db` (psql pelo socket local: não pede senha),
# numa transação só: primeiro o snapshot das rotinas em `coach.routine_snapshot`
# (deploy/wger/routine-snapshot.sql), depois a unidade. Se o snapshot não for
# gravado, nada é escrito no wger e o script sai com erro. Espera no máximo 5 s
# por um lock; passou disso, desiste sem escrever (rode de novo).
#
# Idempotente: com a unidade já criada, não duplica e imprime o mesmo id (o
# snapshot é gravado a cada execução). O `name` do wger não é único; o LOCK
# impede que duas execuções ao mesmo tempo criem duas linhas. Se já houver
# duplicatas, imprime o menor id e não as mexe. O id vem da sequência do banco:
# nunca fixe o número no app ou no Coach.
set -eu

here=$(dirname "$0")
unit_name="${1:?uso: $0 <nome-da-unidade> (ex.: texto)}"
reason="deploy/wger/add-weight-unit.sh: unidade de carga '$unit_name'"

if ! unit_id=$({
    cat <<'SQL'
BEGIN;
SET LOCAL lock_timeout = '5s';
LOCK TABLE core_weightunit IN SHARE ROW EXCLUSIVE MODE;
SQL
    cat "$here/routine-snapshot.sql"
    cat <<'SQL'
INSERT INTO core_weightunit(name)
SELECT :'unit_name'
WHERE NOT EXISTS (SELECT 1 FROM core_weightunit WHERE name = :'unit_name');
SELECT id FROM core_weightunit WHERE name = :'unit_name' ORDER BY id LIMIT 1;
COMMIT;
SQL
} | docker compose exec -T db sh -c \
    'exec psql -X -q -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -v unit_name="$1" -v snapshot_reason="$2"' \
    sh "$unit_name" "$reason"); then
    echo "ERRO: nada foi escrito no wger: o snapshot em coach.routine_snapshot ou a unidade" >&2
    echo "      falhou (veja o erro do psql acima). Confira que o schema coach está migrado" >&2
    echo "      e rode de novo." >&2
    exit 1
fi
echo "$unit_id"
