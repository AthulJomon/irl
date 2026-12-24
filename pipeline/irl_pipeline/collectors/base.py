"""Stage 2: collect. Shared rules for every collector (P2).

- Official APIs and partner feeds only. No scraping, nothing behind a login (spec risk note).
- A failed fetch is retried 3 times with backoff; then the source is marked unhealthy for a day.
- Posts are stored as-is in raw_posts; a post seen before (same source and external id) is skipped.
- Secrets never live in the database: a source's config names the environment variable that holds
  its token (for example ``"token_env": "IG_TOKEN_SOMEVENUE"``).
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

import httpx
from irl_api import clock, ids
from sqlalchemy import Connection, text

from ..config import get_pipeline_settings

log = logging.getLogger(__name__)


@dataclass
class CollectedPost:
    external_id: str
    text: str
    url: str | None = None
    image_urls: list[str] = field(default_factory=list)
    posted_at: datetime | None = None


@dataclass
class Source:
    id: object
    platform: str
    handle: str
    is_partner: bool
    config: dict
    last_collected_at: datetime | None


class CollectorError(RuntimeError):
    pass


class NotConfigured(CollectorError):
    """A key or token the collector needs is not set. The source is skipped, not marked unhealthy."""


class Collector(Protocol):
    platform: str

    def fetch(self, source: Source, client: httpx.Client) -> list[CollectedPost]: ...


def secret_from_env(source: Source, key: str = "token_env") -> str:
    name = source.config.get(key)
    if not name:
        raise NotConfigured(f"source {source.platform}:{source.handle} has no {key} in its config")
    value = os.environ.get(name, "")
    if not value:
        raise NotConfigured(f"environment variable {name} is not set")
    return value


def registry() -> dict[str, Collector]:
    from .instagram import InstagramCollector
    from .listings import ListingCollector
    from .reddit import RedditCollector
    from .x import XCollector

    return {c.platform: c for c in (ListingCollector(), RedditCollector(), InstagramCollector(), XCollector())}


def load_source(conn: Connection, source_id) -> tuple[Source, object] | None:
    r = conn.execute(
        text("""SELECT id, platform::text AS platform, handle, is_partner, config, last_collected_at,
                       active, unhealthy_until
                FROM sources WHERE id = :id"""),
        {"id": source_id},
    ).first()
    if r is None:
        return None
    return Source(r.id, r.platform, r.handle, r.is_partner, dict(r.config or {}), r.last_collected_at), r


def due_sources(conn: Connection) -> list:
    """Sources whose next run is due: partners every 30 minutes, the rest every 2 hours."""
    p = get_pipeline_settings()
    now = clock.now()
    rows = conn.execute(
        text("""SELECT id FROM sources
                WHERE active AND platform <> 'user'
                  AND (unhealthy_until IS NULL OR unhealthy_until <= :now)
                  AND (last_collected_at IS NULL
                       OR last_collected_at <= :now - make_interval(mins => CASE WHEN is_partner THEN :pm ELSE :om END))
                ORDER BY last_collected_at NULLS FIRST"""),
        {"now": now, "pm": p.collect_every_minutes_partner, "om": p.collect_every_minutes_other},
    ).all()
    return [r.id for r in rows]


def collect_source(
    conn: Connection,
    source_id,
    collectors: dict[str, Collector] | None = None,
    transport: httpx.BaseTransport | None = None,
    sleep=time.sleep,
) -> dict:
    """Fetch one source and store new posts. Returns {"status", "new": [raw_post ids]}."""
    p = get_pipeline_settings()
    loaded = load_source(conn, source_id)
    if loaded is None:
        return {"status": "missing", "new": []}
    source, row = loaded
    now = clock.now()
    if not row.active:
        return {"status": "inactive", "new": []}
    if row.unhealthy_until and row.unhealthy_until > now:
        return {"status": "paused", "new": []}
    collector = (collectors or registry()).get(source.platform)
    if collector is None:
        return {"status": "no_collector", "new": []}

    posts: list[CollectedPost] | None = None
    error = None
    for attempt in range(p.collect_retries):
        try:
            with httpx.Client(timeout=p.http_timeout_seconds, transport=transport) as client:
                posts = collector.fetch(source, client)
            break
        except NotConfigured as e:
            log.info("skipping %s:%s: %s", source.platform, source.handle, e)
            return {"status": "not_configured", "new": [], "error": str(e)}
        except (httpx.HTTPError, CollectorError, ValueError, KeyError) as e:
            error = f"{type(e).__name__}: {e}"
            if attempt < p.collect_retries - 1:
                sleep(2**attempt)  # 1 s, 2 s, ...

    if posts is None:
        conn.execute(
            text("""UPDATE sources SET failures = failures + 1, last_error = :err, unhealthy_until = :until
                    WHERE id = :id"""),
            {"id": source.id, "err": error, "until": now + timedelta(hours=p.collect_unhealthy_hours)},
        )
        return {"status": "unhealthy", "new": [], "error": error}

    new_ids = []
    for post in posts:
        rid = ids.new_uuid()
        inserted = conn.execute(
            text("""INSERT INTO raw_posts (id, source_id, external_id, url, raw_text, image_urls, posted_at, stage)
                    VALUES (:id, :s, :x, :u, :t, :imgs, :at, 'collected')
                    ON CONFLICT (source_id, external_id) DO NOTHING RETURNING id"""),
            {
                "id": rid,
                "s": source.id,
                "x": post.external_id,
                "u": post.url,
                "t": post.text,
                "imgs": post.image_urls,
                "at": post.posted_at,
            },
        ).first()
        if inserted:
            new_ids.append(rid)
    conn.execute(
        text(
            "UPDATE sources SET failures = 0, last_error = NULL, unhealthy_until = NULL, last_collected_at = :now "
            "WHERE id = :id"
        ),
        {"id": source.id, "now": now},
    )
    return {"status": "ok", "new": new_ids, "seen": len(posts)}
