"""P5: attach a placed draft to an existing event, or start a new pending one.

Two drafts are the same event when all three hold (starting values, in config, for the Tester to tune):
- same venue, or venues within 150 m;
- starts within 60 minutes of each other;
- title embeddings with cosine similarity of 0.85 or more.
"""

from __future__ import annotations

from datetime import timedelta

from irl_api import clock, ids
from irl_api.routers.drops import normalise_url
from irl_api.services.extractor import ExtractedDraft
from psycopg.types.json import Jsonb
from sqlalchemy import Connection, text

from .config import get_pipeline_settings
from .embed import Embedder, make_embedder, to_pgvector
from .extract.schema import draft_to_json


def find_duplicate(conn: Connection, venue_id, starts_at, embedding: list[float]):
    s = get_pipeline_settings()
    row = conn.execute(
        text("""
            SELECT e.id, 1 - (e.title_embedding <=> CAST(:emb AS vector)) AS sim
            FROM events e JOIN venues v ON v.id = e.venue_id
            WHERE e.status IN ('pending', 'live')
              AND e.title_embedding IS NOT NULL
              AND e.starts_at BETWEEN :lo AND :hi
              AND (e.venue_id = :vid OR ST_DWithin(v.location, (SELECT location FROM venues WHERE id = :vid), :m))
            ORDER BY e.title_embedding <=> CAST(:emb AS vector)
            LIMIT 1
        """),
        {
            "emb": to_pgvector(embedding),
            "lo": starts_at - timedelta(minutes=s.merge_start_minutes),
            "hi": starts_at + timedelta(minutes=s.merge_start_minutes),
            "vid": venue_id,
            "m": s.merge_distance_metres,
        },
    ).first()
    if row is not None and row.sim >= s.merge_title_similarity:
        return row.id, float(row.sim)
    return None, float(row.sim) if row is not None else None


def merge_draft(
    conn: Connection,
    draft: ExtractedDraft,
    venue_id,
    platform: str,
    url: str | None,
    raw_text: str | None,
    raw_post_id=None,
    embedder: Embedder | None = None,
    extra_json: dict | None = None,
) -> tuple[object, bool]:
    """Returns (event uuid, created). Writes one source_mentions row (unless the link is already known)."""
    embedder = embedder or make_embedder()
    now = clock.now()
    norm_url = normalise_url(url) if url else None
    if norm_url:
        known = conn.execute(text("SELECT event_id FROM source_mentions WHERE url = :u"), {"u": norm_url}).scalar()
        if known is not None:
            return known, False
    title = draft.title or draft.venue_name or "Event"
    emb = embedder.embed([title])[0]
    event_id, _ = find_duplicate(conn, venue_id, draft.starts_at, emb)
    created = event_id is None
    if created:
        event_id = ids.new_uuid()
        conn.execute(
            text("""INSERT INTO events (id, title, category, vibe, starts_at, ends_at, venue_id, price_inr,
                                        status, title_embedding, created_at, updated_at)
                    VALUES (:id, :t, CAST(:c AS event_category), :vibe, :s, :e, :v, :p, 'pending',
                            CAST(:emb AS vector), :now, :now)"""),
            {
                "id": event_id,
                "t": title[:200],
                "c": draft.category or "Meetups",
                "vibe": draft.vibe,
                "s": draft.starts_at,
                "e": draft.ends_at,
                "v": venue_id,
                "p": draft.price_inr,
                "emb": to_pgvector(emb),
                "now": now,
            },
        )
    else:
        # A later mention can fill gaps, never overwrite what an earlier one said.
        conn.execute(
            text("""UPDATE events SET ends_at = COALESCE(ends_at, :e), price_inr = COALESCE(price_inr, :p),
                                      vibe = COALESCE(vibe, :vibe), updated_at = :now
                    WHERE id = :id"""),
            {"id": event_id, "e": draft.ends_at, "p": draft.price_inr, "vibe": draft.vibe, "now": now},
        )
    conn.execute(
        text("""INSERT INTO source_mentions
                       (id, event_id, raw_post_id, platform, url, raw_text, extracted_json, seen_at)
                VALUES (:id, :e, :rp, CAST(:pl AS platform), :u, :rt, :j, :now)"""),
        {
            "id": ids.new_uuid(),
            "e": event_id,
            "rp": raw_post_id,
            "pl": platform,
            "u": norm_url,
            "rt": raw_text,
            "j": Jsonb({**draft_to_json(draft), **(extra_json or {})}),
            "now": now,
        },
    )
    return event_id, created
