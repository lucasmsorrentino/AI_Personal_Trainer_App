#!/usr/bin/env bash
# Agendador do serviço de backup (T-028): roda backup.sh todo dia às
# BACKUP_HORA (default 02:00) no fuso BACKUP_TZ (default America/Sao_Paulo).
# No dia 1º do mês, roda restore_test.sh se a chave privada estiver montada;
# sem a chave, avisa no ntfy para o teste mensal não sumir em silêncio.
#
#   --proximo  imprime o epoch do próximo disparo e sai (usado pelo teste)
#
# BACKUP_DATA_TESTE (só para teste, T-038): quando definida (ex.: 2026-03-01),
# fixa a data da checagem do dia 1º e executa UM único ciclo, sem esperar a
# hora nem entrar em loop. Sem ela, o comportamento é o de sempre.

set -Eeuo pipefail

HORA=${BACKUP_HORA:-02:00}
FUSO=${BACKUP_TZ:-America/Sao_Paulo}
CHAVE=${BACKUP_AGE_KEY:-/run/backup/keys/age.key}
DATA_TESTE=${BACKUP_DATA_TESTE:-}

log() { printf '%s %s\n' "$(TZ=$FUSO date +'%F %T %Z')" "$*"; }

avisar() {
    if [ -n "${NTFY_URL:-}" ]; then
        curl -fsS -m 15 -H 'Title: backup' -H 'Tags: warning' \
            -d "$1" "$NTFY_URL" > /dev/null 2>&1 \
            || log "aviso: não consegui chamar o ntfy"
    fi
}

proximo_disparo() {
    local agora alvo
    agora=$(date +%s)
    alvo=$(TZ=$FUSO date -d "$(TZ=$FUSO date +%F) ${HORA}" +%s)
    if [ "$alvo" -le "$agora" ]; then
        alvo=$(TZ=$FUSO date -d "tomorrow ${HORA}" +%s)
    fi
    printf '%s\n' "$alvo"
}

# Dia do mês: o da data injetada quando BACKUP_DATA_TESTE está definida (T-038),
# o de hoje no caso normal.
dia_corrente() {
    if [ -n "$DATA_TESTE" ]; then
        TZ=$FUSO date -d "$DATA_TESTE" +%d
    else
        TZ=$FUSO date +%d
    fi
}

if [ "${1:-}" = "--proximo" ]; then
    proximo_disparo
    exit 0
fi

log "agendador no ar: backup diário às ${HORA} ${FUSO}; teste de restauração no dia 1º"

while true; do
    if [ -z "$DATA_TESTE" ]; then
        alvo=$(proximo_disparo)
        log "próximo backup: $(TZ=$FUSO date -d "@${alvo}" '+%F %T %Z')"
        sleep $((alvo - $(date +%s)))
    fi

    if backup.sh; then
        log "backup do dia concluído"
    else
        log "backup do dia FALHOU; próxima tentativa amanhã"
    fi

    if [ "$(dia_corrente)" = "01" ]; then
        if [ -f "$CHAVE" ]; then
            if restore_test.sh; then
                log "teste mensal de restauração OK"
            else
                log "teste mensal de restauração FALHOU"
            fi
        else
            log "dia 1º sem a chave privada em ${CHAVE}: teste mensal não rodou"
            avisar "Teste mensal de restauração não rodou: chave privada não montada"
        fi
    fi

    if [ -n "$DATA_TESTE" ]; then
        log "BACKUP_DATA_TESTE=${DATA_TESTE}: ciclo único executado, saindo"
        exit 0
    fi
done
