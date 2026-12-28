# Jooya: build and run

## Tools

Python 3.14 with [uv](https://docs.astral.sh/uv/), Node.js 24, pnpm (the version in `package.json`), Docker with Compose and Buildx.

## Settings

Copy `.env.example` to `.env` and set both private values.

- `CORE_CLIENT_SECRET`: the secret Core has for `jooya-api`. Openings, sending and AI go through Core and need it.
- `SESSION_SECRET`: at least 32 random characters for the web app's cookies.

`JOOYA_KILL_SWITCH=1` stops every outgoing application of every person. Without `KAFKA_BOOTSTRAP` events stay in the outbox. Without a bot token the mini app sign-in answers 503.

## Everything in Docker

```sh
export JOOYA_POSTGRES_PORT=5434 JOOYA_VALKEY_PORT=6381
docker compose up --build
```

| Service | What | Port |
|---|---|---|
| `postgres`, `valkey` | storage | 5432, 6379 |
| `migrate` | `alembic upgrade head`, then ends | |
| `api` | REST at `/v1`, MCP at `/mcp/` | 9340 |
| `chat` | chat turns on their own | 9341 |
| `agent` | every hour the searches that are due; on Friday the weekly report | |
| `apply` | sends when the time to call back is over | |
| `relay`, `consumer` | events | |
| `web` | the web app | 3340 |

Core runs in its own checkout on port 8080. The development containers reach it through `host.docker.internal`. The browser uses `http://localhost:8080` and the registered callback `http://localhost:3340/api/auth/callback`. The host storage ports above avoid Core’s published ports. Internal PostgreSQL and Valkey ports stay 5432 and 6379.

## Source processes with private development stores

```sh
export JOOYA_POSTGRES_PORT=5434 JOOYA_VALKEY_PORT=6381
docker compose up -d postgres valkey
# Set DATABASE_URL and VALKEY_URL for these host ports in the API shell.
export CORE_ISSUER=http://localhost:8080 CORE_API_URL=http://localhost:8080
uv sync --all-packages && uv run alembic upgrade head
uv run python -m jooya_api      # 9340
uv run python -m jooya_apply    # needed to send
pnpm install --frozen-lockfile && pnpm --filter web dev --port 3340
```

## Contract between API and web

After a change to a route, write `apps/api/openapi.json` again from `jooya_api.main:app` and run `pnpm --filter web api:types`. The types in `src/lib/api/schema.d.ts` are generated. `pnpm --filter web reference` writes the feature guide from `apps/web/scripts/guides.json`.

## AI

Core calls the models. Jooya holds no provider key and names no model: it asks for the routes `fast` and `smart`.

| Task | Where | Without a model |
|---|---|---|
| Rewrite a letter | `jooya_api/ai/letter.py`, prompt in `prompts/jooya/letter` | the letter made from the facts stays, and the page says AI is unavailable |
| Answer in the chat | `jooya_api/ai/answer.py` | the fixed commands go on working |
| Voice to text | `jooya_chat/voice` | the person is asked to type |

Personal details are masked before a request leaves (`jooya_api/ai/pii.py`). Matching and its reasons are computed, not generated.

## Checks

CI runs `ruff`, `mypy` and `pytest` for Python; type check, `eslint`, `vitest` and a production build for the web app; the bake file and `helm lint`. The browser journey is not in CI because it needs a running Core; see the README for how to run it.

## Kubernetes

The chart is `deploy/helm/jooya`. The web app is served at `/`, its own handlers at `/api`. The REST API has no public route: the web server calls it inside the cluster. `/mcp` goes to the API and `/v1/chat` to the chat service. Secrets come from the store path `products/jooya`.

CronJobs: every hour the searches that are due, every five minutes the approved applications whose time to cancel is over, and on Friday at 10:00 the weekly report, Tehran time.

For production on one server, updates, backup and rollback see [the runbook](../runbooks/production.md).
