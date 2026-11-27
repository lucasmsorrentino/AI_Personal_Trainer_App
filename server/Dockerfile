FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY coach/ coach/
RUN uv sync --frozen --no-dev


FROM python:3.12-slim AS runtime

RUN groupadd --system coach && useradd --system --gid coach --create-home coach

WORKDIR /app
COPY --from=build --chown=coach:coach /app/.venv /app/.venv
COPY --from=build --chown=coach:coach /app/coach /app/coach
COPY --chown=coach:coach alembic.ini ./
COPY --chown=coach:coach migrations ./migrations/
COPY --chown=coach:coach catalog/ ./catalog/
COPY --chown=coach:coach config/ ./config/
COPY --chown=coach:coach prompts/ ./prompts/
COPY docker/coach-entrypoint.sh /usr/local/bin/coach-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/coach-entrypoint.sh \
    && chmod +x /usr/local/bin/coach-entrypoint.sh

USER coach
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8080
ENTRYPOINT ["coach-entrypoint.sh"]
