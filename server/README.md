# personal-server

Servidor do projeto **AI Personal Trainer**: aqui vive o serviço Coach (`coach/`), que planeja, valida e regula o treino no [wger](https://wger.de), junto do compose (wger, Postgres, PowerSync), do catálogo de exercícios, dos prompts e dos scripts de backup. A especificação normativa do projeto é [`docs/spec.md`](docs/spec.md); a observação de privacidade sobre o que vai ao modelo de linguagem está em [`docs/PRIVACIDADE.md`](docs/PRIVACIDADE.md).

## Stack

Python 3.12+, [uv](https://docs.astral.sh/uv/), Pydantic v2, pytest, ruff, mypy. As dependências de runtime (FastAPI, LiteLLM, SQLAlchemy, APScheduler) entram em ticket próprio.

## Como desenvolver

```bash
uv sync             # cria o .venv e instala as dependências
uv run pytest -q    # testes
uv run ruff check . # lint
uv run mypy coach   # tipos
```

## Estrutura

- `coach/` — pacote do serviço Coach
- `tests/` — testes, espelhando `coach/` (sem `__init__.py`; pytest em modo `importlib`)
- `docs/` — especificação e imagens do projeto

## Licença

[AGPL-3.0](LICENSE).
