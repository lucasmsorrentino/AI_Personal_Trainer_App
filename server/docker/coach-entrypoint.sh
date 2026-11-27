#!/bin/sh
# Antes de servir: aplica as migrações do schema coach (alembic.ini em /app).
# Sem o schema coach no banco, o Alembic falha com mensagem clara e o serviço
# não sobe — é o comportamento certo: sem banco migrado, nada de servir.
set -e
alembic upgrade head
exec uvicorn coach.main:app --host 0.0.0.0 --port 8080
