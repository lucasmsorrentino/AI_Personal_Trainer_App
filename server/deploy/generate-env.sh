#!/bin/sh
# Gera o .env do notebook a partir do .env.example, criando os segredos na própria
# máquina (eles nunca saem do notebook e nunca vão ao git).
#
# Uso, sempre da raiz do repositório:
#   ./deploy/generate-env.sh <fqdn-magicdns>
# Ex.: ./deploy/generate-env.sh notebook.tailnet.ts.net
#
# Preenche: SECRET_KEY, senhas do Postgres (wger, powersync_storage, coach),
# COACH_API_TOKEN, SITE_URL, POWERSYNC_URL, CSRF_TRUSTED_ORIGINS, URIs do banco
# e as chaves JWT (par RS256 gerado pelo próprio wger, via docker compose run).
# ZAI_API_KEY (chave do plano Z.ai do Lucas) fica em branco para colar à mão.
set -eu

fqdn="${1:?uso: $0 <fqdn-magicdns> (ex.: notebook.tailnet.ts.net)}"
case "$fqdn" in
    *://*) echo "ERRO: passe só o nome, sem https:// ('$fqdn')" >&2; exit 1 ;;
esac

[ -f .env.example ] || { echo "ERRO: rode da raiz do repositório (.env.example ausente)" >&2; exit 1; }
[ -f .env ] && { echo "ERRO: .env já existe; mova-o antes de gerar de novo" >&2; exit 1; }

# Segredo aleatório alfanumérico (sem caracteres que quebrem sed ou aspas SQL)
segredo() { head -c 32 /dev/urandom | base64 | tr -d '\n=+/' | cut -c1-40; }

senha_wger=$(segredo)
senha_powersync=$(segredo)
senha_coach=$(segredo)
token_coach=$(segredo)

umask 077
# O serviço de backup (T-028) interpola ${BACKUP_RCLONE_CONFIG:?…}: linha vazia
# reprova qualquer `docker compose`, e o remote de verdade só existe na F1 (T-030).
# Até lá o valor é /dev/null — montagem que sempre existe, config vazia para o
# rclone, e o agendador segue no ar (a falha do backup diário é só logada).
backup_rclone_config=/dev/null

# As linhas JWT_ do template saem: as chaves de verdade (par RS256) são geradas pelo
# próprio wger logo abaixo, ANTES do primeiro `up` — com elas no .env desde a primeira
# migração, o PowerSync valida tokens com a chave certa desde o início. O
# --entrypoint '' pula o pre-boot da imagem (migrate/collectstatic).
sed \
    -e "s|^SECRET_KEY=.*|SECRET_KEY=$(segredo)|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$senha_wger|" \
    -e "s|^POWERSYNC_DB_PASSWORD=.*|POWERSYNC_DB_PASSWORD=$senha_powersync|" \
    -e "s|^COACH_DB_PASSWORD=.*|COACH_DB_PASSWORD=$senha_coach|" \
    -e "s|^COACH_API_TOKEN=.*|COACH_API_TOKEN=$token_coach|" \
    -e "s|^SITE_URL=.*|SITE_URL=https://$fqdn|" \
    -e "s|^POWERSYNC_URL=.*|POWERSYNC_URL=https://$fqdn:8443|" \
    -e "s|^CSRF_TRUSTED_ORIGINS=.*|CSRF_TRUSTED_ORIGINS=https://$fqdn|" \
    -e "s|^PS_DATABASE_URI=.*|PS_DATABASE_URI=postgres://wger:$senha_wger@db:5432/wger|" \
    -e "s|^PS_STORAGE_PG_URI=.*|PS_STORAGE_PG_URI=postgres://powersync_storage:$senha_powersync@db:5432/wger|" \
    -e "s|^COACH_DATABASE_URL=.*|COACH_DATABASE_URL=postgresql+psycopg://coach:$senha_coach@db:5432/wger|" \
    -e "s|^BACKUP_RCLONE_CONFIG=.*|BACKUP_RCLONE_CONFIG=$backup_rclone_config|" \
    -e "/^JWT_/d" \
    .env.example > .env

docker compose run --rm --no-deps --entrypoint '' web \
    python3 ./manage.py generate-jwt-keys | grep '^JWT_' > .env.jwt
[ "$(wc -l < .env.jwt)" -eq 2 ] || {
    echo "ERRO: saída inesperada do generate-jwt-keys (esperava 2 linhas JWT_)" >&2
    rm -f .env .env.jwt
    exit 1
}
cat .env.jwt >> .env
rm .env.jwt

chmod 600 .env
echo "OK: .env gerado (permissão 600)."
echo "Confira antes do primeiro up:"
echo "  - TIME_ZONE=America/Sao_Paulo (definido ANTES da primeira migração; nunca muda)"
echo "  - ZAI_API_KEY ainda está em branco (chave do plano Z.ai do Lucas)"
echo "  - BACKUP_RCLONE_CONFIG=$backup_rclone_config (placeholder da F0; na F1 (T-030)"
echo "    troque pelo caminho real do rclone.conf — docs/BACKUP.md)"
