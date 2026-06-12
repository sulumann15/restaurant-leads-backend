# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A containerized backend for the restaurant SMB sector: a FastAPI CRUD API over PostgreSQL for
**customers**, sales **leads**, and **orders**, plus an **automated multi-agent outreach
pipeline** (research → outreach writer → QA review) powered by Groq via Redis/RQ. A separate
React app (`restaurant-leads-frontend`) is the dashboard.

## Commands

Everything runs through Docker Compose (`docker-compose` and `docker compose` both work here).

```bash
cp .env.example .env                 # then set GROQ_API_KEY before running
docker-compose up --build -d         # start db + redis + api + worker + scheduler (api runs `alembic upgrade head` on boot)
docker-compose exec api python scripts/seed.py   # load reproducible sample data (idempotent)
docker-compose logs -f worker scheduler          # watch agents + the automation sweep
docker-compose down                  # stop (add -v to also wipe the pgdata volume)
```

If host port 8000 is taken, run the API on another port: `API_PORT=8001 docker-compose up -d`
(the mapping is `${API_PORT:-8000}:8000`).

API docs at http://localhost:8000/docs, health at `/health`.

Migrations (run from inside the api container so `DATABASE_URL` resolves the `db` host):
```bash
docker-compose exec api alembic revision -m "describe change"   # new migration
docker-compose exec api alembic upgrade head                    # apply
docker-compose exec api alembic downgrade -1                    # roll back one
```

There is **no automated test suite**. Verify end-to-end by hitting the running API: seed (or
`POST /api/v1/leads`), then poll `GET /api/v1/outreach` / `GET /api/v1/events` and watch the
pipeline advance to `approved` (or `needs_human`).

The Docker daemon may need starting in this environment: `sudo service docker start`.

## Architecture

The async boundary and the multi-agent hand-off are the key things to understand:

- **`POST /api/v1/leads`** writes the lead, then `lead_service.create()` calls
  `enqueue_pipeline()`, which enqueues `app.agents.research_agent.run_research(lead_id)` onto the
  RQ `agents` queue (`app/queue.py`). Enqueue failures are caught/logged so Redis outages never
  break the request.
- The **scheduler** (`app/scheduler.py`, its own compose service) is the automation backstop: it
  sweeps the DB every `PIPELINE_SWEEP_INTERVAL`s and enqueues the pipeline for any lead without an
  in-flight draft (or `failed` ones under the attempt cap).
- The **worker** (`app/worker.py`) consumes the `agents` (and legacy `enrichment`) queues. The
  three agents in `app/agents/` each open their **own** `SessionLocal()`, read the previous
  agent's output from the lead's `outreach_drafts` row, write their own output back, append an
  `agent_events` log row, and enqueue the next agent. Groq is called only from the agents, always
  via `app/agents/common.py::call_groq_json` (which centralizes the rate limit, `max_tokens` cap,
  and JSON-retry). The QA agent (`qa_agent.py`) is the guardrail gate: rule checks + LLM-judge,
  with a redraft loop capped by `AGENT_MAX_ATTEMPTS` before escalating to `needs_human`.

Layering is consistent across all resources — **router → service → model**:
- `app/routers/*` — thin HTTP layer (FastAPI path/query params, response models).
- `app/services/*` — all business logic and DB access. Routers must not query the DB directly.
- `app/models/*` — SQLAlchemy ORM. `app/models/__init__.py` imports every model so
  `Base.metadata` (and therefore Alembic autogenerate) sees all tables.

Leads enforce a **forward-only status state machine** defined by `STATUS_TRANSITIONS` in
`app/models/lead.py` and validated in `lead_service.update()` (`new → contacted → qualified →
proposal_sent → won|lost`); invalid moves raise HTTP 400.

Config is centralized in `app/config.py` (pydantic-settings, reads `.env`): `database_url`,
`redis_url`, `groq_api_key`, `groq_model`. Compose injects these via `env_file: .env`.

## Postgres enum conventions (easy to break)

Two non-obvious things keep the SQLAlchemy enums and the Postgres enum types in sync — preserve both
when touching `LeadStatus` / `EnrichmentStatus` / `PipelineStatus` or their migration:

1. Enum **columns** in `app/models/lead.py` use
   `Enum(..., values_callable=lambda e: [m.value for m in e])`. Without this, SQLAlchemy binds the
   member *name* (`WON`) instead of the lowercase *value* (`won`) and inserts fail.
2. In the **migration**, the enum types are declared with `postgresql.ENUM(..., create_type=False)`
   and created explicitly via `.create(checkfirst=True)`. Otherwise `create_table` emits a second
   `CREATE TYPE` and the migration fails with "type already exists".

## Containers

The `api`, `worker`, and `scheduler` services share one image (`Dockerfile`). `api` uses
`entrypoint.sh` (migrate → uvicorn); `worker` overrides the entrypoint to `python -m app.worker`
and `scheduler` to `python -m app.scheduler` so they don't also start the API. All `depend_on`
`db` and `redis` being healthy.

The `frontend` (separate repo) is a Vite/React app; its dev server proxies `/api` to the API and
the API allows it via CORS (`CORS_ORIGINS`, default `http://localhost:5173`).

## Data store note

Postgres runs as a compose service for a self-contained local setup, but access is only ever via
`DATABASE_URL` — repointing it at a managed Postgres (Neon/RDS/Supabase) needs no code changes.
