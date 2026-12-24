"""P1: the job queue. Pipeline stages as separate Celery jobs on the API's own Celery app and database.

Run one worker for everything (the API's lifecycle job included):

    celery -A irl_pipeline.worker worker --beat --loglevel=info

Jobs:
- ``irl.pipeline.schedule``  every 5 minutes: queue a collect job for each source that is due.
- ``irl.pipeline.collect``   one source -> new raw_posts, then an extract job per new post.
- ``irl.pipeline.extract``   one raw post -> draft, then a place job when it is an event.
- ``irl.pipeline.place``     one raw post -> venue, event and mention, then trust and publish.
- ``irl.pipeline.feedback``  every 5 minutes: signals and flags into reputation and trust (P7).

A job that raises is retried 3 times with backoff, then written to the dead_letters table with its
arguments and error, so nothing fails silently. ``python -m irl_pipeline.deadletter`` lists them.
"""

from __future__ import annotations

import logging

from celery import Task
from irl_api.db import get_engine
from irl_api.worker import celery_app
from psycopg.types.json import Jsonb
from sqlalchemy import text

from . import feedback
from .collectors import collect_source, due_sources
from .config import get_pipeline_settings
from .extract.stage import extract_post
from .stages import place_and_merge

log = logging.getLogger(__name__)
RETRIES = get_pipeline_settings().job_retries


def record_dead_letter(task_name: str, args, error: str) -> None:
    with get_engine().begin() as conn:
        conn.execute(
            text("INSERT INTO dead_letters (task, args, error) VALUES (:t, :a, :e)"),
            {"t": task_name, "a": Jsonb([str(a) for a in args]), "e": error[:4000]},
        )


class PipelineTask(Task):
    """Retry 3 times with backoff, then land in the dead-letter table."""

    autoretry_for = (Exception,)
    retry_backoff = True
    retry_backoff_max = 600
    retry_jitter = True
    max_retries = RETRIES

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        log.error("job %s failed for good: %s", self.name, exc)
        record_dead_letter(self.name, list(args), f"{type(exc).__name__}: {exc}")


@celery_app.task(name="irl.pipeline.schedule", base=PipelineTask)
def schedule() -> int:
    with get_engine().begin() as conn:
        ids_ = due_sources(conn)
    for sid in ids_:
        collect.delay(str(sid))
    return len(ids_)


@celery_app.task(name="irl.pipeline.collect", base=PipelineTask)
def collect(source_id: str) -> dict:
    with get_engine().begin() as conn:
        result = collect_source(conn, source_id)
    for rid in result["new"]:
        extract.delay(str(rid))
    return {"status": result["status"], "new": len(result["new"])}


@celery_app.task(name="irl.pipeline.extract", base=PipelineTask)
def extract(raw_post_id: str) -> str:
    with get_engine().begin() as conn:
        stage = extract_post(conn, raw_post_id)
    if stage == "extracted":
        place.delay(raw_post_id)
    return stage


@celery_app.task(name="irl.pipeline.place", base=PipelineTask)
def place(raw_post_id: str) -> dict:
    with get_engine().begin() as conn:
        out = place_and_merge(conn, raw_post_id)
    return {k: str(v) for k, v in out.items()}


@celery_app.task(name="irl.pipeline.feedback", base=PipelineTask)
def run_feedback() -> dict:
    with get_engine().begin() as conn:
        return feedback.run(conn)


celery_app.conf.beat_schedule.update(
    {
        "pipeline-schedule-every-5-min": {"task": "irl.pipeline.schedule", "schedule": 300.0},
        "pipeline-feedback-every-5-min": {"task": "irl.pipeline.feedback", "schedule": 300.0},
    }
)
