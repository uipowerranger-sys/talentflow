"""Run background work on the Redis/RQ worker when one is configured, otherwise within the request.

Serverless hosts such as Vercel have no long-running worker, so there REDIS_URL is left empty and
work such as resume analysis finishes before the response is sent.
"""

import logging

from app.core.config import settings

logger = logging.getLogger(__name__)
QUEUE_NAME = "talentflow-resumes"


def enqueue(func, *args, timeout: int = 300) -> None:
    if settings.redis_url:
        try:
            from redis import Redis
            from rq import Queue
            Queue(QUEUE_NAME, connection=Redis.from_url(settings.redis_url)).enqueue(func, *args, job_timeout=timeout)
            return
        except Exception:
            logger.warning("Could not queue %s; running it now", getattr(func, "__name__", func))
    func(*args)
