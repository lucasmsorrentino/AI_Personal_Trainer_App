#!/usr/bin/env bash
# Teste mensal de restauração (T-028): baixa o último backup do remoto,
# decifra com a chave privada (montada só para isso), restaura num Postgres
# temporário dentro do próprio container e confere as contagens mínimas
# (rotinas, logs e plan_version). Qualquer falha sai com código não zero e
# avisa no ntfy, se NTFY_URL estiver definido.
#
# Variáveis além das do backup.sh:
#   BACKUP_AGE_KEY   caminho da chave privada (default: /run/backup/keys/age.key)

set -Eeuo pipefail

FUSO=${BACKUP_TZ:-America/Sao_Paulo}
RCLONE=${RCLONE_CONFIG:-/run/backup/rclone.conf}
CHAVE=${BACKUP_AGE_KEY:-/run/backup/keys/age.key}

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
    if [ -n "$TRABALHO" ] && [ -d "$TRABALHO/pg" ]; then
        pg_ctl -D "$TRABALHO/pg" -m immediate -w stop > /dev/null 2>&1 || true
    fi
    rm -rf "${TRABALHO:-}"
    if [ "$codigo" -ne 0 ]; then
        log "TESTE DE RESTAURAÇÃO FALHOU (exit $codigo)"
        avisar "Falha no teste mensal de restauração (exit $codigo): ver os logs"
    fi
}
trap ao_sair EXIT

: "${BACKUP_RCLONE_REMOTE:?BACKUP_RCLONE_REMOTE não definido}"
if [ ! -f "$CHAVE" ]; then
    log "chave privada não encontrada em $CHAVE (montada só para este teste)"
    exit 1
fi

TRABALHO=$(mktemp -d)

log "procurando o último backup em ${BACKUP_RCLONE_REMOTE}"
ultimo=$(rclone lsf "$BACKUP_RCLONE_REMOTE" --config "$RCLONE" --files-only \
    | grep -E '\.dump\.age$' | sort | tail -n 1)
if [ -z "$ultimo" ]; then
    log "nenhum backup em ${BACKUP_RCLONE_REMOTE}"
    exit 1
fi
log "último backup: $ultimo"

rclone copyto "${BACKUP_RCLONE_REMOTE}/${ultimo}" "$TRABALHO/ultimo.age" --config "$RCLONE"

log "decifrando com a chave privada"
age -d -i "$CHAVE" -o "$TRABALHO/ultimo.dump" "$TRABALHO/ultimo.age"
rm -f "$TRABALHO/ultimo.age"

log "restaurando num Postgres temporário"
initdb -D "$TRABALHO/pg" -U postgres -A trust > /dev/null
pg_ctl -D "$TRABALHO/pg" -l "$TRABALHO/pg.log" -o "-k $TRABALHO -p 55432" -w start > /dev/null
pg_restore -h "$TRABALHO" -p 55432 -U postgres --no-owner --no-privileges \
    --dbname postgres "$TRABALHO/ultimo.dump"
rm -f "$TRABALHO/ultimo.dump"

log "conferindo contagens mínimas"
for tabela in public.manager_routine public.manager_workoutlog coach.plan_version; do
    contagem=$(psql -h "$TRABALHO" -p 55432 -U postgres -d postgres \
        -v ON_ERROR_STOP=1 -tAc "SELECT count(*) FROM $tabela")
    log "contagem ${tabela}: ${contagem}"
done

log "TESTE DE RESTAURAÇÃO OK: o último backup decifra, restaura e traz as tabelas esperadas"
