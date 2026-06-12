# Restaurant Leads — Multi-Agent Outreach Platform

A containerized backend for the restaurant SMB sector that manages **customers**, sales
**leads**, and **orders** over a REST API — and, on top of that, runs an **automated
multi-agent outreach pipeline** powered by Groq. When a lead enters the system, three
agents collaborate to research it, write a tailored cold-outreach email, and QA-review that
email behind hard guardrails before it is ever shown as "ready to send".

A separate React dashboard — [`restaurant-leads-frontend`](https://github.com/sulumann15/restaurant-leads-frontend) —
visualizes the whole pipeline live.

## The three agents

1. **Research agent** ([`app/agents/research_agent.py`](app/agents/research_agent.py)) reads a
   lead from the database and asks Groq to score its fit 0–100 and write a short, actionable
   research summary (locations, urgency, budget, competitor signals, recommended angle).
2. **Outreach writer agent** ([`app/agents/outreach_agent.py`](app/agents/outreach_agent.py))
   takes that research and drafts a concise, personalized outreach email (subject + body)
   with a clear, low-pressure call to action.
3. **QA / review agent** ([`app/agents/qa_agent.py`](app/agents/qa_agent.py)) reviews the
   draft against deterministic guardrails *and* an LLM-as-judge score, then approves it,
   sends it back for a redraft, or escalates it to a human.

### What each agent does, how they collaborate, what to monitor (the short version)

> **What each does:** the research agent scores and summarizes the lead, the outreach writer
> turns that into a tailored email, and the QA agent gates the email on quality and safety.
> **How they collaborate:** each agent is an independent background job that reads the previous
> agent's output from a shared `outreach_drafts` row in Postgres, writes its own output back,
> and hands off by enqueuing the next agent — with the QA agent looping a rejected draft back
> to the writer (up to a capped number of attempts) before anything is marked approved.
> **What to monitor in production:** the distribution of `pipeline_status` (especially the
> `needs_human` and `failed` rates), QA rejection/redraft rates, Groq call volume vs. the
> hourly rate cap and per-call latency/cost, and RQ queue depth so the worker pool can be
> scaled before backlog builds.

## Architecture

```
                         ┌──────────── shared data store (Postgres) ─────────────┐
                         │   leads · outreach_drafts · agent_events (live log)    │
                         └───────────────────────────────────────────────────────┘
  POST /leads  ─┐                                  ▲ read prev output  ▲ write own output
 (on-create)    ├─▶ RQ "agents" queue ─▶ ① Research ─▶ ② Outreach ─▶ ③ QA ─▶ approved
  scheduler  ───┘        (hand-off via enqueue)        writer       review │   needs_human
 sweep (~60s)                                                     redraft ◀─┘  (attempts < cap)
```

Six Docker Compose services: `db` (Postgres), `redis` (queue broker), `api` (FastAPI),
`worker` (RQ consumer running the agents), and `scheduler` (the automation loop).

- **Hand-off through a shared store.** No agent calls another directly. Each reads from and
  writes to the lead's `outreach_drafts` row, then enqueues the next agent on the `agents`
  queue — so collaboration and state are durable and observable in the database.
- **QA gate before display.** `approved` is the *only* terminal-success status and can be
  set only by the QA agent. The UI presents a draft as ready only when it is `approved`.

## Automation (no manual triggering)

The workflow runs on **both** a schedule and an event:

- **Scheduled sweep** — the `scheduler` service ([`app/scheduler.py`](app/scheduler.py))
  sweeps the database every `PIPELINE_SWEEP_INTERVAL` seconds (default 60), finds any lead
  without an in-flight pipeline (and re-picks `failed` ones under the attempt cap), and
  enqueues the research agent. Seeded leads and anything missed are picked up automatically.
- **On-create event** — `POST /leads` immediately enqueues the pipeline for the new lead.

Every agent and every sweep writes a timestamped entry to the `agent_events` table, surfaced
as a **live activity feed** in the UI and visible in the logs (`docker-compose logs -f worker
scheduler`).

## Guardrails (agents can't run unchecked)

| Guardrail | Where | Effect |
|-----------|-------|--------|
| **Attempt cap** | `AGENT_MAX_ATTEMPTS` (default 2) | Outreach writer can redraft at most N times; then QA routes the lead to `needs_human`. No infinite loops. |
| **QA approval gate** | `qa_agent.py` | A draft is approved only if rule checks pass **and** the LLM-judge score ≥ `QA_PASS_THRESHOLD` (default 70) **and** the judge approves. |
| **Rule checks** | `qa_agent._rule_checks` | Rejects empty/over-length bodies, banned/spammy phrases ("guarantee", "100%", "risk-free", …), missing personalization, or no call to action. |
| **Output length cap** | `OUTREACH_MAX_CHARS` (default 1200) | Generated emails are hard-truncated and re-checked. |
| **Token ceiling** | `GROQ_MAX_TOKENS` (default 700) | Caps every Groq completion. |
| **Global rate cap** | `GROQ_HOURLY_LIMIT` (default 200) | Redis counter caps total Groq calls per rolling hour across all agents; over budget, work defers instead of running up cost. |

## Quick start

Requires Docker + Docker Compose.

```bash
git clone https://github.com/sulumann15/restaurant-leads-backend.git
cd restaurant-leads-backend

cp .env.example .env          # then set GROQ_API_KEY (and tweak credentials/guardrails)

docker-compose up --build -d  # starts db, redis, api, worker, scheduler
                              # the api auto-runs `alembic upgrade head` on boot

docker-compose exec api python scripts/seed.py   # load sample data (the scheduler
                                                  # then auto-runs the pipeline on it)
```

API docs (Swagger UI): http://localhost:8000/docs · Health: http://localhost:8000/health

Watch the agents collaborate in real time:

```bash
docker-compose logs -f worker scheduler
curl http://localhost:8000/api/v1/events       # the activity feed as JSON
curl http://localhost:8000/api/v1/stats        # pipeline funnel + Groq usage
```

Then run the [frontend](https://github.com/sulumann15/restaurant-leads-frontend)
(`npm install && npm run dev`) and open **http://localhost:5173**.

> If host port 8000 is busy, start the API on another port with
> `API_PORT=8001 docker-compose up -d` and point the frontend at it via
> `VITE_API_TARGET=http://localhost:8001 npm run dev`.

## API endpoints

Base path: `/api/v1`

| Method | Path                          | Description                                            |
|--------|-------------------------------|--------------------------------------------------------|
| POST   | `/customers`                  | Create a customer                                      |
| GET    | `/customers`                  | List customers                                         |
| GET    | `/customers/{id}`             | Get one customer                                       |
| POST   | `/leads`                      | **Create a lead → auto-starts the agent pipeline**     |
| GET    | `/leads?status=`              | List leads (filter by status)                          |
| GET    | `/leads/{id}`                 | Get one lead (incl. legacy `score`/`enrichment_summary`)|
| PUT/PATCH | `/leads/{id}`              | Update / advance pipeline status                       |
| GET    | `/outreach`                   | List all outreach drafts (pipeline dashboard)          |
| GET    | `/leads/{id}/outreach`        | Get a lead's research + draft + QA verdict             |
| POST   | `/leads/{id}/run-pipeline`    | Manually (re)trigger the agent pipeline for a lead     |
| GET    | `/events?lead_id=`            | Recent agent/scheduler activity (the live feed)        |
| GET    | `/stats`                      | Pipeline funnel counts + Groq usage                    |
| POST   | `/orders`, GET `/orders`      | Create / list orders                                   |
| GET    | `/health`                     | Liveness probe                                         |

Lead pipeline statuses follow a validated state machine:
`new → contacted → qualified → proposal_sent → won | lost`. The agent pipeline has its own
status on the draft: `queued → researching → drafting → reviewing → approved | needs_human | failed`.

## Scaling to thousands of customers

The design scales horizontally because the agents are stateless background jobs that
coordinate only through Postgres and Redis. To go from a demo to thousands of customers and
tens of thousands of leads, run **many `worker` replicas** consuming the `agents` queue (RQ
scales by simply adding workers), and shard or batch the **scheduler** sweep (e.g. by lead
hash, or switch from a polling sweep to event-driven enqueue plus a periodic reconciliation
job) so it never scans the whole table at once. The per-process hourly Groq counter becomes a
**shared, distributed token-bucket** in Redis with per-tenant quotas, and Groq calls are
**batched and cached** (identical research inputs reuse results) to control cost and stay
within provider rate limits; prompts/outputs move to a cheaper model tier for low-value leads
and a stronger tier for high-value ones. On the data layer, add **read replicas** for the
dashboard's read-heavy `/outreach`, `/events`, and `/stats` queries, partition `agent_events`
by time with a retention policy, and index `outreach_drafts(pipeline_status)` for the sweep.
Finally, `needs_human` and `failed` become real **review/dead-letter queues** with alerting on
their rates, so human reviewers and on-call engineers scale alongside throughput rather than
becoming a bottleneck.

## Configuration & secrets

All configuration lives in `.env` (which is **git-ignored**); `.env.example` documents every
key, including the guardrail knobs and `CORS_ORIGINS` for the frontend. Secrets — the Postgres
password and `GROQ_API_KEY` — are never committed and are injected into the containers via
`env_file`. Groq is only ever called server-side (the frontend never sees the key).

## Project layout

```
app/
  main.py            FastAPI app + routers + CORS + /health
  config.py          settings incl. guardrail + automation knobs
  database.py        SQLAlchemy engine / session / Base
  queue.py           RQ queues: "enrichment" (legacy) + "agents" (pipeline)
  worker.py          RQ worker (consumes agents + enrichment)
  scheduler.py       automation loop (periodic pipeline sweep)
  agents/            common.py + research / outreach / qa agents
  models/            customer, lead, order, outreach_draft, agent_event
  schemas/           Pydantic request/response models
  services/          business logic (leads, outreach, events, stats)
  routers/           customers, leads, orders, outreach, events, stats
  jobs/enrich.py     original single-shot enrichment job (legacy)
alembic/             0001_initial + 0002_agent_pipeline
scripts/seed.py      reproducible sample data
docker-compose.yml   db + redis + api + worker + scheduler
```

## Data store

**PostgreSQL** is the data store: the domain (customers → orders, leads through a pipeline,
and now multi-agent drafts + an event log) is highly relational and benefits from foreign
keys, unique constraints, and a typed schema enforced by SQLAlchemy + Alembic. It runs as a
Compose service for a self-contained local setup, but because access is only ever via
`DATABASE_URL`, the same models and migrations port to a managed Postgres (Neon/Supabase/RDS)
with no code changes.
```
