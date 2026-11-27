# AI Personal Trainer App

> **Resumo (PT-BR):** treinador pessoal com IA construído sobre o [wger](https://wger.de): o LLM
> planeja os mesociclos, regras em código validam tudo antes de chegar ao treino, e o app Flutter
> treina offline no Android. Este repositório é o portfólio público do projeto, montado por um
> script de publicação a partir dos repositórios de trabalho — só código de produto vem para cá.
> Sob a AGPL-3.0.

A personal strength coach that lives in my home. [wger](https://wger.de) keeps the training data,
a Python service plans and regulates the training with an LLM, and a Flutter app trains offline on
Android. This repository is assembled by a publishing script from two working repositories — only
product code lands here.

## Why

My training philosophy is general strength, mobility and balance, in a broad sense: stability,
symmetry and longevity. Hypertrophy comes as a consequence, not a target. Today my priority is body
recomposition; that is a phase, not the philosophy.

Neither is hard-coded. The athlete profile states the philosophy and the current priority in plain
words and gives each goal a weight; the AI layer reads them when it plans, and the code rules stay
the same for any profile.

## The principle: AI proposes, code rules validate

No number leaves the LLM and reaches a workout without passing a validator
(schema → exercise catalog → engine rules). Nothing is deleted either: changing a plan means
creating a new version, always after a snapshot. Big changes wait for approval.

## Architecture

![The app trains offline; the home server plans, syncs and stores everything](img/architecture.svg)

The app records everything in local SQLite and syncs through PowerSync when there is network.
Only the Coach service talks to the LLM and writes routines into wger.

## Status: what works today

Spec-first project, built in phases; each phase ships when its acceptance criterion holds.
No dates, and no promises beyond what is in the tree:

| Phase | Scope | Status |
| --- | --- | --- |
| **F0 · Foundation** | wger 2.7, PostgreSQL and PowerSync on Docker Compose, reached over Tailscale; app fork builds and trains offline | 🚧 in progress — the stack rises from Docker Compose and the fork trains offline with sync; the first deployment on the home server is still ahead |
| **F1 · Planner** | Coach service: the LLM proposes mesocycles, the validator enforces the rules, approved plans land in wger | 🚧 in progress — the full loop is in the tree: the LLM proposes, the validator enforces, approving a plan creates the routine in wger; deploying it and training the first real week come next |
| **F2 · Training app** | Rest timer with alerts, session checklist, per-side logging | planned |
| **F3 · Autoregulation** | Rule engine adjusts loads and explains every decision ("why?") | planned |
| **F4 · Personal tab** | Chat with tools, approval cards, weekly reports | planned |
| **F5 · Watch data** | Heart-rate curve and readiness via Health Connect | planned |
| **F6 · Live HR** (optional) | BLE heart-rate profile on the training screen | planned |

## Stack

- **server/** — Python 3.12, FastAPI, Pydantic v2, LiteLLM, SQLAlchemy; uv, pytest, ruff, mypy.
  Runs next to wger 2.7 (Django + REST), PostgreSQL and PowerSync, all in Docker Compose.
  APScheduler is planned for later phases; it is not a dependency yet.
- **app/** — Flutter, fork of the wger app (tag 2.1.2); Riverpod, local SQLite, offline sync.

## Running

- **server/** — the whole stack (wger, PostgreSQL, PowerSync, Coach) rises from Docker
  Compose. Prerequisites: Docker with the compose plugin, and the environment from the
  runbook — an `.env` with the secrets (`server/deploy/generate-env.sh` creates it, API keys
  are pasted in) and the `TIME_ZONE` set before the first boot, because it never changes
  afterwards. Then:

  ```bash
  docker compose config -q      # validate the compose file and the .env
  docker compose up -d --wait   # start everything; wait until all services are healthy
  ```

  After the first boot, `docker compose ps` lists the services and
  `python3 server/deploy/smoke.py` checks that wger, PowerSync and the Coach service answer.
  Step-by-step runbook: [server/docs/DEPLOY.md](server/docs/DEPLOY.md). Using the planner —
  generate, inspect, approve or reject a plan:
  [server/docs/OPERACAO.md](server/docs/OPERACAO.md). For development (`uv sync`,
  `uv run pytest -q`): [server/README.md](server/README.md).
- **app/** — a standard Flutter project: instructions in [app/README.md](app/README.md).

## Credits

- [wger, server](https://github.com/wger-project/wger) (AGPL-3.0) — workout data model, REST API,
  offline sync via PowerSync. The base this project stands on.
- [wger Flutter app](https://github.com/wger-project/flutter) (AGPL-3.0 with a store exception) —
  `app/` is a fork of tag 2.1.2.
- [LiteLLM](https://litellm.vercel.app) (MIT) — the LLM gateway the Coach service calls.
- [wger-api-client](https://github.com/wger-project/api-client) (Apache-2.0) — reference for
  the wger REST API; not a dependency of the Coach service.
- [LiftLog](https://github.com/LiamMorrow/LiftLog), [Liftosaur](https://github.com/astashov/liftosaur)
  and [Flexify](https://github.com/aricodeine/Flexify) — references for the plan schema,
  progression rules and timers.

## License

[AGPL-3.0](LICENSE). The `server/` code is AGPL-3.0; `app/` keeps the upstream wger licensing
(AGPL-3.0 with a store exception).
