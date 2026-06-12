"""Shared RQ queues bound to Redis.

The API process (and the scheduler) enqueue jobs here; the worker process
(``app/worker.py``) pops and runs them off the request path.

- ``queue`` (``enrichment``) — the original single-shot lead enrichment job.
- ``agents_queue`` (``agents``) — the multi-agent outreach pipeline. Each agent
  enqueues the next one onto this queue, handing off through the database.
"""
from redis import Redis
from rq import Queue

from app.config import settings

redis_conn = Redis.from_url(settings.redis_url)
queue = Queue("enrichment", connection=redis_conn)
agents_queue = Queue("agents", connection=redis_conn)
