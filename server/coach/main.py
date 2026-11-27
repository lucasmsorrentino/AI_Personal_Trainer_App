"""App FastAPI do Coach: rotas que o compose e o Tailscale alcançam."""

from fastapi import FastAPI

import coach

app = FastAPI(title="Coach", version=coach.__version__)


@app.get("/health")
def health() -> dict[str, str]:
    """Saúde do serviço: `{"status": "ok", "version": <coach.__version__>}`."""
    return {"status": "ok", "version": coach.__version__}
