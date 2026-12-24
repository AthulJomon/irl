"""Stage 3 on one raw_posts row: caption plus poster text in, a checked draft out.

Outcomes, written to raw_posts.stage:
- ``extracted``: a draft with a date in the future; the next stage places and merges it.
- ``not_event``: the model said it is not an event, or gave no date, or the start is already past.
- ``failed``: the reply never matched the schema (after one retry). Nothing is guessed.
A call that fails outright (network, rate limit) raises, so the job queue retries it.
"""

from __future__ import annotations

import ipaddress
import logging
import socket
from datetime import datetime
from urllib.parse import urlsplit

import httpx
from irl_api import clock
from psycopg.types.json import Jsonb
from sqlalchemy import Connection, text

from ..config import get_pipeline_settings
from .models import PostExtractor, make_extractor
from .ocr import OcrReader, make_ocr
from .prompt import Image, PostInput
from .schema import draft_to_json

log = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif")
RERUNNABLE = ("collected", "failed", "not_event", "extracted")


class ExtractCallFailed(RuntimeError):
    """The model or OCR call failed outright; the job should be retried."""


def is_public_http_url(url: str) -> bool:
    """Only fetch http(s) URLs whose host resolves to public addresses (no internal network)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parts.hostname, None)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            return False
    return True


def fetch_images(urls: list[str], transport: httpx.BaseTransport | None = None) -> list[Image]:
    s = get_pipeline_settings()
    out: list[Image] = []
    for url in urls[: s.max_images_per_post]:
        if transport is None and not is_public_http_url(url):
            continue
        try:
            with httpx.Client(timeout=s.http_timeout_seconds, transport=transport, follow_redirects=False) as c:
                r = c.get(url)
            r.raise_for_status()
        except httpx.HTTPError as e:
            log.info("poster image fetch failed: %s", e)
            continue
        kind = r.headers.get("content-type", "").split(";")[0].strip()
        if kind in IMAGE_TYPES and len(r.content) <= MAX_IMAGE_BYTES:
            out.append(Image(r.content, kind))
    return out


def build_input(row, images: list[Image], ocr: OcrReader | None, extractor: PostExtractor) -> PostInput:
    poster_text = None
    if images and ocr is not None:
        try:
            poster_text = "\n".join(t for t in (ocr.read(i.data) for i in images) if t) or None
        except Exception as e:
            raise ExtractCallFailed(f"OCR failed: {e}") from e
    send_images = images if (ocr is None and extractor.reads_images) else []
    return PostInput(
        text=row.raw_text or "",
        posted_at=row.posted_at or row.collected_at,
        platform=row.platform,
        poster_text=poster_text,
        images=send_images,
    )


def decide(draft, now: datetime) -> str:
    if draft is None:
        return "failed"
    if not draft.is_event or draft.starts_at is None or draft.starts_at < now:
        return "not_event"
    return "extracted"


def extract_post(
    conn: Connection,
    raw_post_id,
    extractor: PostExtractor | None = None,
    ocr: OcrReader | None | str = "config",
    image_loader=fetch_images,
) -> str:
    s = get_pipeline_settings()
    row = conn.execute(
        text("""SELECT rp.id, rp.raw_text, rp.image_urls, rp.posted_at, rp.collected_at, rp.stage,
                       s.platform::text AS platform
                FROM raw_posts rp JOIN sources s ON s.id = rp.source_id WHERE rp.id = :id FOR UPDATE OF rp"""),
        {"id": raw_post_id},
    ).first()
    if row is None:
        return "missing"
    if row.stage not in RERUNNABLE:
        return row.stage  # already placed: re-extracting would not undo the merge
    extractor = extractor or make_extractor(s.extractor, s.extractor_model)
    if ocr == "config":
        ocr = make_ocr(s.ocr)
    reads_posters = (ocr is not None and ocr.name != "none") or (ocr is None and extractor.reads_images)
    wants_images = bool(row.image_urls) and reads_posters
    images = image_loader(list(row.image_urls or [])) if wants_images else []
    post = build_input(row, images, ocr, extractor)
    result = extractor.extract(post)
    if result.transient:
        raise ExtractCallFailed(result.error or "extractor call failed")
    now = clock.now()
    stage = decide(result.draft, now)
    conn.execute(
        text("""UPDATE raw_posts SET stage = :st, draft = :d, confidence = :c, error = :err, processed_at = :now
                WHERE id = :id"""),
        {
            "id": raw_post_id,
            "st": stage,
            "d": Jsonb({**draft_to_json(result.draft), "poster_text": post.poster_text, "extractor": extractor.name})
            if result.draft
            else None,
            "c": result.draft.confidence if result.draft else None,
            "err": result.error,
            "now": now,
        },
    )
    return stage
