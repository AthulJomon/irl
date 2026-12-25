"""B9: event status lifecycle.

- A user drop goes from pending to live after 2 confirms from different users, or when its host
  verifies it. The dropper earns a scout point when it goes live (Q18).
- live (or pending) goes to ended at ends_at, or 4 hours after starts_at when ends_at is null.
- live goes to flagged when its flags reach the threshold (Q9 default: 3), pending hand review.
  Once an admin approves an event, the flags it had are reviewed: only flags made after
  ``reviewed_at`` count towards the threshold again.

Pipeline events (no dropped_by) go live through the trust score, which is the Pipeline agent's
job (P6); this module never publishes them.

``after_signal`` and ``after_flag`` run inside the request, so the effect is immediate.
``run_all`` is the periodic job (Celery beat, every 5 minutes) that also catches time-based
changes.
"""

from sqlalchemy import Connection, text

from .. import cache, clock
from ..config import get_settings
from .presenters import effective_end_sql

# Flags that count towards hiding event ``e``: those made since an admin last approved it.
UNREVIEWED_FLAGS_SQL = (
    "(SELECT count(*) FROM flags f WHERE f.event_id = e.id AND (e.reviewed_at IS NULL OR f.created_at > e.reviewed_at))"
)


def _publish_drop(conn: Connection, event_id) -> bool:
    s = get_settings()
    row = conn.execute(
        text("""
            UPDATE events e SET status = 'live', updated_at = :now
            WHERE e.id = :id AND e.status = 'pending' AND e.dropped_by IS NOT NULL
              AND (e.verified_by IS NOT NULL
                   OR (SELECT count(*) FROM signals s WHERE s.event_id = e.id AND s.type = 'confirm') >= :n)
            RETURNING e.dropped_by
        """),
        {"id": event_id, "n": s.drop_confirms_to_live, "now": clock.now()},
    ).first()
    if row is None:
        return False
    cache.tonight_changed(conn)
    conn.execute(
        text("UPDATE users SET scout_points = scout_points + :p WHERE id = :u"),
        {"p": s.scout_points_per_live_drop, "u": row.dropped_by},
    )
    return True


_hooks: list = []


def add_hook(fn) -> None:
    """Register ``fn(conn, event_id, kind)``, called after every signal, flag and verify.

    The pipeline uses it to recompute an event's trust score straight away (P6).
    """
    if fn not in _hooks:
        _hooks.append(fn)


def _run_hooks(conn: Connection, event_id, kind: str) -> None:
    for fn in list(_hooks):
        fn(conn, event_id, kind)


def after_signal(conn: Connection, event_id, signal_type: str) -> None:
    """Hook after a going, saved or confirm."""
    if signal_type == "confirm":
        _publish_drop(conn, event_id)
    _run_hooks(conn, event_id, signal_type)


def after_verify(conn: Connection, event_id) -> None:
    _publish_drop(conn, event_id)
    _run_hooks(conn, event_id, "verify")


def after_flag(conn: Connection, event_id) -> None:
    s = get_settings()
    hidden = conn.execute(
        text(f"""
            UPDATE events e SET status = 'flagged', updated_at = :now
            WHERE e.id = :id AND e.status IN ('live', 'pending')
              AND {UNREVIEWED_FLAGS_SQL} >= :n
        """),
        {"id": event_id, "n": s.flags_to_hide, "now": clock.now()},
    ).rowcount
    if hidden:
        cache.tonight_changed(conn)
    _run_hooks(conn, event_id, "flag")


def run_all(conn: Connection) -> dict[str, int]:
    """The periodic job. Returns how many events moved in each way."""
    s = get_settings()
    now = clock.now()
    published = 0
    for (eid,) in conn.execute(text("SELECT id FROM events WHERE status = 'pending' AND dropped_by IS NOT NULL")).all():
        published += int(_publish_drop(conn, eid))
    ended = conn.execute(
        text(f"""
            UPDATE events e SET status = 'ended', updated_at = :now
            WHERE e.status IN ('live', 'pending') AND {effective_end_sql(s.default_duration_hours)} <= :now
        """),
        {"now": now},
    ).rowcount
    flagged = conn.execute(
        text(f"""
            UPDATE events e SET status = 'flagged', updated_at = :now
            WHERE e.status IN ('live', 'pending')
              AND {UNREVIEWED_FLAGS_SQL} >= :n
        """),
        {"n": s.flags_to_hide, "now": now},
    ).rowcount
    if ended or flagged:
        cache.tonight_changed(conn)
    return {"published": published, "ended": ended, "flagged": flagged}
