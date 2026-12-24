"""Stage 4 and 5 on one raw post, and the straight line that runs one post through every stage.

Each function takes a connection and ids, reads what the previous stage wrote, and writes its own
result, so a stage can be re-run alone (for example after a threshold change).
"""

from __future__ import annotations

from irl_api import clock
from irl_api.services.extractor import ExtractedDraft
from sqlalchemy import Connection, text

from . import trust
from .embed import Embedder
from .extract.schema import parse_draft
from .merge import merge_draft
from .place import place_draft


def draft_from_row(d: dict) -> ExtractedDraft:
    return parse_draft({k: d.get(k) for k in (
        "is_event", "title", "category", "starts_at", "ends_at", "venue_name", "locality", "price_inr", "vibe",
        "confidence")})  # fmt: skip


def place_and_merge(conn: Connection, raw_post_id, geocoder=None, embedder: Embedder | None = None) -> dict:
    """Stage 4: venue, then attach to an event or make a pending one. Then stage 5 on that event."""
    row = conn.execute(
        text("""SELECT rp.id, rp.stage, rp.draft, rp.url, rp.raw_text, s.platform::text AS platform
                FROM raw_posts rp JOIN sources s ON s.id = rp.source_id WHERE rp.id = :id FOR UPDATE OF rp"""),
        {"id": raw_post_id},
    ).first()
    if row is None:
        return {"stage": "missing"}
    if row.stage not in ("extracted", "unplaced"):
        return {"stage": row.stage}
    draft = draft_from_row(row.draft)
    venue_id = place_draft(conn, draft, geocoder)
    now = clock.now()
    if venue_id is None:
        conn.execute(
            text("UPDATE raw_posts SET stage = 'unplaced', processed_at = :now WHERE id = :id"),
            {"id": raw_post_id, "now": now},
        )
        return {"stage": "unplaced"}
    event_id, created = merge_draft(
        conn,
        draft,
        venue_id,
        row.platform,
        row.url,
        row.raw_text,
        raw_post_id=row.id,
        embedder=embedder,
        extra_json={"extractor": (row.draft or {}).get("extractor")},
    )
    conn.execute(
        text("UPDATE raw_posts SET stage = 'placed', event_id = :e, processed_at = :now WHERE id = :id"),
        {"id": raw_post_id, "e": event_id, "now": now},
    )
    score, published = trust.recompute(conn, event_id)
    return {"stage": "placed", "event_id": event_id, "created": created, "trust": score, "published": published}
