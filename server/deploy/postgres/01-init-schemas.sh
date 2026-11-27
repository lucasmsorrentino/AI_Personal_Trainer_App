#!/bin/bash
# Inicialização do Postgres da stack: roda uma vez, no primeiro start com volume vazio
# (docker-entrypoint-initdb.d), como superuser (POSTGRES_USER) no banco POSTGRES_DB.
#
# Derivado de wger-project/docker@bd7851e dev-postgres/initdb/03-powersync.sql, estendido
# com o schema e o usuário do Coach. As senhas vêm do .env via ambiente do container:
#   POWERSYNC_DB_PASSWORD  senha do usuário powersync_storage
#   COACH_DB_PASSWORD      senha do usuário coach
set -e

: "${POWERSYNC_DB_PASSWORD:?POWERSYNC_DB_PASSWORD não definido no .env}"
: "${COACH_DB_PASSWORD:?COACH_DB_PASSWORD não definido no .env}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
-- PowerSync: usuário e schema próprios para o bucket storage, como o wger 2.6+ pede
-- (as tabelas do wger ficam no schema public; a replicação conecta como POSTGRES_USER).
CREATE USER powersync_storage WITH PASSWORD '${POWERSYNC_DB_PASSWORD}';
CREATE SCHEMA powersync AUTHORIZATION powersync_storage;
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO powersync_storage;

-- Coach: usuário e schema próprios, sem leitura em nenhum outro schema.
-- CREATE SCHEMA concede USAGE ao PUBLIC; revogamos e isolamos cruzadamente.
CREATE USER coach WITH PASSWORD '${COACH_DB_PASSWORD}';
CREATE SCHEMA coach AUTHORIZATION coach;
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO coach;

REVOKE USAGE ON SCHEMA public FROM powersync_storage, coach;
REVOKE ALL ON SCHEMA powersync FROM PUBLIC, coach;
REVOKE ALL ON SCHEMA coach FROM PUBLIC, powersync_storage;
EOSQL

echo "init-schemas: usuários powersync_storage e coach criados com schemas próprios"
