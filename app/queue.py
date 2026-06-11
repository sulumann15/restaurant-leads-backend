"""Shared RQ queue bound to Redis.

The API process enqueues jobs here; the worker process (``rq worker``) pops and
runs them off the request path.
"""
from redis import Redis
from rq import Queue

from app.config import settings

redis_conn = Redis.from_url(settings.redis_url)
queue = Queue("enrichment", connection=redis_conn)
