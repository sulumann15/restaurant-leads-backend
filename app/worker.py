"""RQ worker launcher.

Runs as its own container/process and consumes the ``enrichment`` queue using
the same Redis connection the API enqueues to (driven by ``REDIS_URL``).
"""
from rq import Worker

from app.queue import redis_conn


def main() -> None:
    worker = Worker(["enrichment"], connection=redis_conn)
    worker.work(with_scheduler=True)


if __name__ == "__main__":
    main()
