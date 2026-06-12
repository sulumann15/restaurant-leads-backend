"""RQ worker launcher.

Runs as its own container/process and consumes both job queues using the same
Redis connection the API and scheduler enqueue to (driven by ``REDIS_URL``):

- ``agents`` — the multi-agent outreach pipeline (research -> outreach -> QA).
- ``enrichment`` — the original single-shot lead enrichment job (legacy).

``agents`` is listed first so pipeline work is prioritized.
"""
from rq import Worker

from app.queue import redis_conn


def main() -> None:
    worker = Worker(["agents", "enrichment"], connection=redis_conn)
    worker.work(with_scheduler=True)


if __name__ == "__main__":
    main()
