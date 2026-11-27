#!/usr/bin/env bash
# Backup diário do banco inteiro (schemas public, powersync e coach):
# pg_dump -> age -> rclone, com retenção de 30 dias só no remoto.
#
# Variáveis (do .env ou do compose):
#   BACKUP_DB_HOST / BACKUP_DB_PORT   Postgres de origem (default: db / 5432)
#   POSTGRES_USER / _PASSWORD / _DB   credenciais do banco
#   BACKUP_AGE_RECIPIENT              chave pública age que cifra o dump
#   BACKUP_RCLONE_REMOTE              destino no rclone, o remote do .env
#   BACKUP_RETENTION_DAYS             retenção no remoto (default: 30)
#   BACKUP_TZ                         fuso do nome do arquivo (default: America/Sao_Paulo)
#   NTFY_URL                          se definido, recebe as falhas (opcional)
#   RCLONE_CONFIG                     rclone.conf (default: /run/backup/rclone.conf)
#
# --retention-only: roda só a retenção, sem dump (usado pelo teste do T-028).

set -Eeuo pipefail

RETENCAO_DIAS=${BACKUP_RETENTION_DAYS:-30}
FUSO=${BACKUP_TZ:-America/Sao_Paulo}
RCLONE=${RCLONE_CONFIG:-/run/backup/rclone.conf}

log() { printf '%s %s\n' "$(TZ=$FUSO date +'%F %T %Z')" "$*"; }

avisar() {
    if [ -n "${NTFY_URL:-}" ]; then
        curl -fsS -m 15 -H 'Title: backup' -H 'Tags: warning' \
            -d "$1" "$NTFY_URL" > /dev/null 2>&1 \
            || log "aviso: não consegui chamar o ntfy"
    fi
}

TRABALHO=""
ao_sair() {
    codigo=$?
    rm -rf "${TRABALHO:-}"
    if [ "$codigo" -ne 0 ]; then
        log "BACKUP FALHOU (exit $codigo)"
        avisar "Falha no backup diário (exit $codigo): ver os logs do container backup"
    fi
}
trap ao_sair EXIT

retencao() {
    # Apaga no remoto — e só nele — os backups com mais de RETENCAO_DIAS dias.
    # --drive-use-trash=false: no Google Drive a deleção não passa pela lixeira
    # do provedor; nos outros remotos o rclone ignora a bandeira.
    rclone delete "$BACKUP_RCLONE_REMOTE" \
        --config "$RCLONE" \
        --include '*.dump.age' \
        --min-age "${RETENCAO_DIAS}d" \
        --drive-use-trash=false \
        --verbose
}

if [ "${1:-}" = "--retention-only" ]; then
    : "${BACKUP_RCLONE_REMOTE:?BACKUP_RCLONE_REMOTE não definido}"
    retencao
    log "retenção concluída: >${RETENCAO_DIAS}d apagados em ${BACKUP_RCLONE_REMOTE}"
    exit 0
fi

: "${POSTGRES_USER:?POSTGRES_USER não definido}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD não definido}"
: "${POSTGRES_DB:?POSTGRES_DB não definido}"
: "${BACKUP_AGE_RECIPIENT:?BACKUP_AGE_RECIPIENT não definido}"
: "${BACKUP_RCLONE_REMOTE:?BACKUP_RCLONE_REMOTE não definido}"

HOST=${BACKUP_DB_HOST:-db}
PORTA=${BACKUP_DB_PORT:-5432}
export PGPASSWORD="$POSTGRES_PASSWORD"
TRABALHO=$(mktemp -d)

NOME="wger-$(TZ=$FUSO date +%F_%H%M).dump"

log "dump de postgres://${HOST}:${PORTA}/${POSTGRES_DB} (banco inteiro)"
pg_dump -h "$HOST" -p "$PORTA" -U "$POSTGRES_USER" \
    --format=custom --no-owner --no-privileges \
    "$POSTGRES_DB" > "$TRABALHO/$NOME"

# Dump truncado ou corrompido não passa na leitura do sumário.
pg_restore --list "$TRABALHO/$NOME" > /dev/null

log "criptografando com age e enviando por rclone para ${BACKUP_RCLONE_REMOTE}"
age -r "$BACKUP_AGE_RECIPIENT" -o "$TRABALHO/$NOME.age" "$TRABALHO/$NOME"
rm -f "$TRABALHO/$NOME"

rclone copy "$TRABALHO/$NOME.age" "$BACKUP_RCLONE_REMOTE" --config "$RCLONE" --verbose

retencao
log "backup OK: ${NOME}.age"
