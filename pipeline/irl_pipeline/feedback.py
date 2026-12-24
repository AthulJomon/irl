"""P7: user feedback into source reputation, then trust.

One job run does all of it, so "a confirm raises, an upheld flag lowers, both within one job run":
- each going or confirm on an event nudges up the reputation of every source that mentioned it;
- an upheld flag (the event was taken down: status flagged, by the flag limit or by an admin) nudges
  every source that mentioned it down; if an admin later puts the event back, that is given back;
- an event that ended with no flags counts as accurate for each of its sources.
Every credit is one row in reputation_ledger with a unique key, so re-running the job never counts
anything twice. Touched events get their trust score recomputed afterwards.
"""

from __future__ import annotations

from datetime import timedelta

from irl_api import clock
from sqlalchemy import Connection, text

from . import trust
from .config import get_pipeline_settings

# Each query yields (kind, event_id, source_id, user_id) rows that may deserve a credit.
CANDIDATES = {
    "going": """
        SELECT DISTINCT 'going', sg.event_id, rp.source_id, sg.user_id
        FROM signals sg
        JOIN source_mentions m ON m.event_id = sg.event_id
        JOIN raw_posts rp ON rp.id = m.raw_post_id
        WHERE sg.type = 'going' AND sg.created_at >= :since""",
    "confirm": """
        SELECT DISTINCT 'confirm', sg.event_id, rp.source_id, sg.user_id
        FROM signals sg
        JOIN source_mentions m ON m.event_id = sg.event_id
        JOIN raw_posts rp ON rp.id = m.raw_post_id
        WHERE sg.type = 'confirm' AND sg.created_at >= :since""",
    "flag_upheld": """
        SELECT DISTINCT 'flag_upheld', e.id, rp.source_id, CAST(NULL AS uuid)
        FROM events e
        JOIN source_mentions m ON m.event_id = e.id
        JOIN raw_posts rp ON rp.id = m.raw_post_id
        WHERE e.status = 'flagged' AND e.updated_at >= :since""",
    "accurate": """
        SELECT DISTINCT 'accurate', e.id, rp.source_id, CAST(NULL AS uuid)
        FROM events e
        JOIN source_mentions m ON m.event_id = e.id
        JOIN raw_posts rp ON rp.id = m.raw_post_id
        WHERE e.status = 'ended' AND e.updated_at >= :since
          AND NOT EXISTS (SELECT 1 FROM flags f WHERE f.event_id = e.id)""",
    # An admin put a taken-down event back on the map: give back what the takedown cost.
    "flag_overturned": """
        SELECT DISTINCT 'flag_overturned', l.event_id, l.source_id, CAST(NULL AS uuid)
        FROM reputation_ledger l JOIN events e ON e.id = l.event_id
        WHERE l.kind = 'flag_upheld' AND e.status IN ('live', 'ended')""",
}


def deltas() -> dict[str, float]:
    p = get_pipeline_settings()
    return {
        "going": p.rep_going,
        "confirm": p.rep_confirm,
        "flag_upheld": p.rep_flag_upheld,
        "flag_overturned": -p.rep_flag_upheld,
        "accurate": p.rep_accurate,
    }


def run(conn: Connection) -> dict[str, int]:
    p = get_pipeline_settings()
    since = clock.now() - timedelta(days=p.feedback_lookback_days)
    d = deltas()
    counts = {k: 0 for k in CANDIDATES}
    touched: set = set()
    sources: set = set()
    for kind, sql in CANDIDATES.items():
        rows = conn.execute(
            text(f"""
                WITH cand(kind, event_id, source_id, user_id) AS ({sql}),
                ins AS (
                  INSERT INTO reputation_ledger (kind, event_id, source_id, user_id, delta)
                  SELECT kind, event_id, source_id, user_id, :delta FROM cand
                  ON CONFLICT DO NOTHING
                  RETURNING event_id, source_id, delta
                )
                SELECT event_id, source_id, delta FROM ins
            """),
            {"since": since, "delta": d[kind]},
        ).all()
        for r in rows:
            conn.execute(
                text("UPDATE sources SET reputation = LEAST(:hi, GREATEST(:lo, reputation + :d)) WHERE id = :id"),
                {"d": r.delta, "id": r.source_id, "lo": p.rep_min, "hi": p.rep_max},
            )
            touched.add(r.event_id)
            sources.add(r.source_id)
        counts[kind] = len(rows)
    # A source's new reputation changes the score of its other open events too.
    if sources:
        affected = conn.execute(
            text("""SELECT DISTINCT m.event_id FROM source_mentions m
                    JOIN raw_posts rp ON rp.id = m.raw_post_id
                    JOIN events e ON e.id = m.event_id
                    WHERE e.status IN ('pending', 'live') AND rp.source_id = ANY(:sources)"""),
            {"sources": list(sources)},
        ).all()
        touched |= {r.event_id for r in affected}
    published = 0
    for eid in touched:
        _, pub = trust.recompute(conn, eid)
        published += int(pub)
    counts["rescored"] = len(touched)
    counts["published"] = published
    return counts
