# Restaurant SMB Backend

A containerized backend for the restaurant SMB sector: manage **customers**, sales
**leads**, and **orders** over a REST API, with a **background worker** that scores and
enriches every new lead using Groq — off the request path.

## Data store

**PostgreSQL** was chosen as the data store because the domain (customers → orders, leads
moving through a sales pipeline) is highly relational and transactional, and benefits from
foreign keys, unique constraints, and a typed schema enforced by SQLAlchemy + Alembic
migrations. It runs as a Docker Compose service (`postgres:16`) so the whole stack is
self-contained and reproducible locally with a single command. Because access goes through
SQLAlchemy and the connection string is just an environment variable, the exact same models
and migrations port to a managed Postgres (Neon, Supabase, AWS RDS) by changing only
`DATABASE_URL`.

## Architecture

```
            ┌──────────┐      enqueue       ┌─────────┐
  client ──▶│   api    │ ─────────────────▶ │  redis  │
            │ FastAPI  │                    │ (queue) │
            └────┬─────┘                    └────┬────┘
                 │ read/write                    │ pop job
                 ▼                               ▼
            ┌──────────┐                    ┌─────────┐   Groq API
            │ postgres │ ◀───── write ───── │ worker  │ ───────────▶ scores + summary
            └──────────┘   score/summary    │  (RQ)   │
                                            └─────────┘
```

Four services: `db` (Postgres), `redis` (queue broker), `api` (FastAPI), and `worker`
(RQ consumer that calls Groq).

## Quick start

Requires Docker + Docker Compose.

```bash
git clone https://github.com/sulumann15/restaurant-leads-backend.git
cd restaurant-leads-backend

cp .env.example .env          # then set GROQ_API_KEY (and tweak credentials)

docker-compose up --build -d  # starts db, redis, api, worker
                              # the api auto-runs `alembic upgrade head` on boot

docker-compose exec api python scripts/seed.py   # load sample data
```

API docs (Swagger UI): http://localhost:8000/docs · Health: http://localhost:8000/health

> Use `docker compose` (v2 plugin) or `docker-compose` (v2 standalone) — both work.

## API endpoints

Base path: `/api/v1`

| Method | Path                  | Description                                            |
|--------|-----------------------|--------------------------------------------------------|
| POST   | `/customers`          | Create a customer                                      |
| GET    | `/customers`          | List customers (pagination)                            |
| GET    | `/customers/{id}`     | Get one customer                                       |
| POST   | `/leads`              | **Create a lead → enqueues async Groq enrichment**     |
| GET    | `/leads?status=`      | List leads (filter by pipeline status, pagination)     |
| GET    | `/leads/{id}`         | Get one lead (shows `score` + `enrichment_summary`)    |
| PUT    | `/leads/{id}`         | Replace a lead                                          |
| PATCH  | `/leads/{id}`         | Update fields / advance pipeline status                |
| POST   | `/orders`             | Create an order for a customer                         |
| GET    | `/orders?customer_id=`| List orders (filter by customer, pagination)           |
| GET    | `/health`             | Liveness probe                                         |

Lead pipeline statuses follow a validated state machine:
`new → contacted → qualified → proposal_sent → won | lost`.

### Example

```bash
# Create a lead — returns immediately with enrichment_status "pending"
curl -X POST http://localhost:8000/api/v1/leads \
  -H 'Content-Type: application/json' \
  -d '{"first_name":"Maria","last_name":"Garcia","email":"maria@bistro.com",
       "company":"Bella Bistro","notes":"3 downtown locations, wants online ordering"}'

# A moment later the worker has scored it via Groq:
curl http://localhost:8000/api/v1/leads/<lead_id>
# -> { ..., "score": 82, "enrichment_summary": "...", "enrichment_status": "done" }
```

## Background job

On `POST /leads`, the API enqueues an `enrich_lead` job onto Redis and responds right away.
The `worker` service ([`app/worker.py`](app/worker.py)) pops the job and runs
[`app/jobs/enrich.py`](app/jobs/enrich.py): it sets the lead to `processing`, asks Groq
(`llama-3.3-70b-versatile`) to return a JSON `{score 0-100, summary}`, writes the result
back, and marks the lead `done` (or `failed` on error). Watch it work with:

```bash
docker-compose logs -f worker
```

## Configuration & secrets

All configuration lives in `.env` (which is **git-ignored**); `.env.example` documents
every key. Secrets — the Postgres password and `GROQ_API_KEY` — are never committed and are
injected into the containers via `env_file`. Copy the example and fill it in before running:

```bash
cp .env.example .env
```

## Project layout

```
app/
  main.py            FastAPI app + routers + /health
  config.py          pydantic-settings (DATABASE_URL, REDIS_URL, GROQ_API_KEY)
  database.py        SQLAlchemy engine / session / Base
  queue.py           RQ queue bound to Redis
  worker.py          RQ worker launcher
  models/            customer, lead (+ enrichment fields), order
  schemas/           Pydantic request/response models
  services/          business logic (incl. lead status state machine)
  routers/           customers, leads, orders
  jobs/enrich.py     Groq lead-scoring background task
alembic/             migration env + 0001_initial (customers, leads, orders)
scripts/seed.py      reproducible sample data
Dockerfile           api/worker image
docker-compose.yml   db + redis + api + worker
```

## Local development without Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# point DATABASE_URL/REDIS_URL at local services, then:
alembic upgrade head
uvicorn app.main:app --reload          # API
python -m app.worker                   # worker (separate terminal)
```
