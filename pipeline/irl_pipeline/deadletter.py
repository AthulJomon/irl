"""List jobs that failed 3 times (P1), and re-queue one.

python -m irl_pipeline.deadletter            # newest 50
python -m irl_pipeline.deadletter retry <id> # send it back to the queue and remove it
"""

from __future__ import annotations

import sys

from irl_api.db import get_engine
from sqlalchemy import text


def main(argv: list[str]) -> int:
    with get_engine().begin() as conn:
        if argv[:1] == ["retry"] and len(argv) == 2:
            row = conn.execute(
                text("DELETE FROM dead_letters WHERE id = :id RETURNING task, args"), {"id": int(argv[1])}
            ).first()
            if row is None:
                print("no such dead letter")
                return 1
            from irl_api.worker import celery_app

            from . import worker  # noqa: F401  (registers the tasks)

            celery_app.send_task(row.task, args=list(row.args))
            print(f"re-queued {row.task}{tuple(row.args)}")
            return 0
        rows = conn.execute(text("SELECT id, task, args, error, failed_at FROM dead_letters ORDER BY id DESC LIMIT 50"))
        for r in rows:
            print(f"#{r.id} {r.failed_at:%d %b %H:%M} {r.task}{tuple(r.args)}: {r.error}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
