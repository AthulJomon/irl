"""P6: trust score and auto-publish.

score = best source reputation among the event's mentions (a user drop starts at 0.3)
      + 0.1 for each further distinct source (up to +0.3)
      + 0.4 when the host or venue verified it
      + 0.1 per user confirm (up to +0.3)
      - 0.15 per flag
clamped to 0..1. All weights are in config.

A pipeline event (not a user drop) goes live when its score reaches the publish threshold
(Q9 default 0.7), it has not ended, it is under the flag limit, and at least one mention was
extracted with confidence 0.6 or more (below that the spec keeps it pending for review).
User drops keep their own rule (2 confirms or host verify, in the API's lifecycle job); their
score is still kept up to date for ranking.
"""

from __future__ import annotations

from irl_api import clock
from irl_api.config import get_settings
from irl_api.services.presenters import effective_end_sql
from sqlalchemy import Connection, text

from .config import get_pipeline_settings


def compute(conn: Connection, event_id) -> float | None:
    p = get_pipeline_settings()
    e = conn.execute(
        text("SELECT dropped_by, verified_by FROM events WHERE id = :id"),
        {"id": event_id},
    ).first()
    if e is None:
        return None
    sources = conn.execute(
        text("""SELECT DISTINCT s.id, s.reputation
                FROM source_mentions m
                JOIN raw_posts rp ON rp.id = m.raw_post_id
                JOIN sources s ON s.id = rp.source_id
                WHERE m.event_id = :id"""),
        {"id": event_id},
    ).all()
    user_mentions = conn.execute(
        text("SELECT count(*) FROM source_mentions WHERE event_id = :id AND raw_post_id IS NULL"),
        {"id": event_id},
    ).scalar_one()
    counts = conn.execute(
        text("""SELECT (SELECT count(*) FROM signals WHERE event_id = :id AND type = 'confirm') AS confirms,
                       (SELECT count(*) FROM flags WHERE event_id = :id) AS flags"""),
        {"id": event_id},
    ).one()
    reps = [float(r.reputation) for r in sources]
    base = max(reps) if reps else p.trust_user_drop_base
    distinct = len(reps) + (1 if user_mentions else 0)
    score = base
    score += min(p.trust_mention_bonus * max(distinct - 1, 0), p.trust_mention_bonus_max)
    if e.verified_by:
        score += p.trust_verified_bonus
    score += min(p.trust_confirm_bonus * counts.confirms, p.trust_confirm_bonus_max)
    score -= p.trust_flag_penalty * counts.flags
    return round(max(0.0, min(1.0, score)), 4)


def recompute(conn: Connection, event_id) -> tuple[float | None, bool]:
    """Store the score and publish when it passes. Returns (score, published_now)."""
    score = compute(conn, event_id)
    if score is None:
        return None, False
    p = get_pipeline_settings()
    s = get_settings()
    now = clock.now()
    conn.execute(text("UPDATE events SET trust_score = :t WHERE id = :id"), {"t": score, "id": event_id})
    published = conn.execute(
        text(f"""
            UPDATE events e SET status = 'live', updated_at = :now
            WHERE e.id = :id AND e.status = 'pending' AND e.dropped_by IS NULL
              AND e.trust_score >= :th - 0.000001  -- trust_score is a 4-byte real
              AND {effective_end_sql(s.default_duration_hours)} > :now
              AND (SELECT count(*) FROM flags f WHERE f.event_id = e.id) < :flags
              AND EXISTS (SELECT 1 FROM source_mentions m WHERE m.event_id = e.id
                          AND COALESCE((m.extracted_json->>'confidence')::real, 1) >= :minconf)
            RETURNING e.id
        """),
        {
            "id": event_id,
            "now": now,
            "th": p.publish_threshold,
            "flags": s.flags_to_hide,
            "minconf": p.extract_min_confidence,
        },
    ).first()
    return score, published is not None


def on_signal(conn: Connection, event_id, kind: str) -> None:
    """Hook the API calls after every signal, flag and verify, so the score never waits for a job."""
    recompute(conn, event_id)
