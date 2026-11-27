# Imagem derivada do wger: a série ganha a coluna de texto da carga (T-128, RF-20).
#
# Parte da imagem original e aplica os dois pontos `# PERSONAL:` de patch.py
# (lista em UPSTREAM_DIFF.md). O remendo confere o contexto antes de escrever:
# se a versão do wger mudou o código ao redor, o build FALHA aqui. Sem pacotes
# novos e sem migração do Django (a coluna vem de add-weight-text-column.sh).
#
# A cada atualização do wger: trocar a versão abaixo e a tag `image:` dos
# serviços web, celery_worker e celery_beat no compose.yaml, reconstruir e rodar
# o teste de contrato antes de subir (docs/DEPLOY.md, «wger com a coluna de texto»).
FROM docker.io/wger/server:2.7.0

COPY patch.py /tmp/wger-patch.py
RUN python3 /tmp/wger-patch.py
