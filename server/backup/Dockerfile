# Imagem do serviço de backup (T-028).
#
# Tudo o que o ciclo precisa, sem amarrar provedor: pg_dump/pg_restore/psql
# (client 17, compatível com o Postgres 15 do compose), o servidor Postgres
# para o cluster temporário do teste de restauração (com o contrib de onde vêm
# btree_gin e pg_trgm, extensões que o dump do wger cria), age para cifrar e
# rclone para enviar. O destino é o remote do .env, nunca um nome aqui.
FROM docker.io/alpine:3.21

RUN apk add --no-cache \
        age \
        bash \
        coreutils \
        curl \
        postgresql17 \
        postgresql17-client \
        postgresql17-contrib \
        rclone \
        tzdata \
    && addgroup -S backup \
    && adduser -S -G backup -h /home/backup backup

COPY backup.sh restore_test.sh scheduler.sh /usr/local/bin/
RUN chmod 0755 /usr/local/bin/backup.sh \
               /usr/local/bin/restore_test.sh \
               /usr/local/bin/scheduler.sh

# O initdb do teste de restauração se recusa a rodar como root.
USER backup
WORKDIR /home/backup

CMD ["scheduler.sh"]
