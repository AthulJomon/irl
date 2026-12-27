"""Celery app (Q1: FastAPI with Celery).

For now it runs one periodic job, the B9 status lifecycle, every 5 minutes. The Pipeline agent's
stages (P1 onwards) can register their tasks on this same app so everything shares one queue
and one database.

Run: celery -A irl_api.worker worker --beat --loglevel=info
"""

from celery import Celery

from . import cache
from .config import get_settings
from .db import get_engine
from .services import lifecycle

settings = get_settings()
celery_app = Celery("irl", broker=settings.redis_url, backend=None)
celery_app.conf.update(
    timezone="Asia/Kolkata",
    task_acks_late=True,
    beat_schedule={
        "lifecycle-every-5-min": {"task": "irl.lifecycle.run", "schedule": 300.0},
    },
)


@celery_app.task(name="irl.lifecycle.run", autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def run_lifecycle() -> dict:
    with get_engine().connect() as conn:
        moved = lifecycle.run_all(conn)
        conn.commit()
        cache.after_commit(conn)
    return moved
