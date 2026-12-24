"""Plugs the pipeline into the API process (the API calls ``install()`` at start-up when installed).

1. Drop previews (B7 calls the shared extract code): ``LinkExtractor`` reads the one link a user
   pasted. It fetches that public page once, uses its schema.org Event data when the page has it,
   and otherwise gives the page's title, description and text to the configured extractor.
   Instagram and X pages that need a login to show content just fail, and the app switches to
   manual entry, as the spec allows.
2. Trust: a hook so every signal, flag and verify recomputes the event's trust score at once (P6).
"""

from __future__ import annotations

import html as htmlmod
import logging
import re

import httpx
from irl_api import clock
from irl_api.services import extractor as api_extractor
from irl_api.services import lifecycle
from irl_api.services.extractor import ExtractedDraft

from . import trust
from .collectors.listings import jsonld_events, jsonld_to_fields
from .config import get_pipeline_settings
from .extract.models import PostExtractor, make_extractor
from .extract.prompt import PostInput
from .extract.stage import is_public_http_url

log = logging.getLogger(__name__)
MAX_PAGE_BYTES = 2 * 1024 * 1024


def _meta(html_text: str, prop: str) -> str | None:
    m = re.search(
        rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']*)["\']', html_text, re.I
    ) or re.search(
        rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']', html_text, re.I
    )
    return htmlmod.unescape(m.group(1)).strip() if m else None


def page_text(html_text: str) -> str:
    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html_text, flags=re.S | re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    return re.sub(r"\s+", " ", htmlmod.unescape(body)).strip()[:4000]


class LinkExtractor:
    """Implements the API's Extractor protocol: ``extract_url(url) -> ExtractedDraft | None``."""

    def __init__(self, extractor: PostExtractor | None = None, transport: httpx.BaseTransport | None = None):
        self._extractor = extractor
        self.transport = transport

    @property
    def extractor(self) -> PostExtractor:
        if self._extractor is None:
            s = get_pipeline_settings()
            self._extractor = make_extractor(s.extractor, s.extractor_model)
        return self._extractor

    def fetch(self, url: str) -> str | None:
        if self.transport is None and not is_public_http_url(url):
            return None
        try:
            with httpx.Client(timeout=6.0, transport=self.transport, follow_redirects=True, max_redirects=3) as c:
                r = c.get(url, headers={"User-Agent": "irl-events/0.1 (reads one link a user shared)"})
            r.raise_for_status()
        except httpx.HTTPError as e:
            log.info("drop link fetch failed: %s", e)
            return None
        if "html" not in r.headers.get("content-type", "") or len(r.content) > MAX_PAGE_BYTES:
            return None
        return r.text

    def extract_url(self, url: str) -> ExtractedDraft | None:
        page = self.fetch(url)
        if not page:
            return None
        events = jsonld_events(page)
        if events:
            f = jsonld_to_fields(events[0])
            if f["title"] and f["starts"]:
                return ExtractedDraft(
                    is_event=True,
                    title=f["title"],
                    category=None,  # the app asks the user to pick; a guess comes from the extractor below
                    starts_at=f["starts"],
                    ends_at=f["ends"],
                    venue_name=f["venue"],
                    locality=f["locality"],
                    price_inr=f["price"],
                    confidence=0.9,
                )
        title = _meta(page, "og:title") or (re.search(r"<title>(.*?)</title>", page, re.S | re.I) or [None, ""])[1]
        desc = _meta(page, "og:description") or _meta(page, "description") or ""
        text_ = "\n".join(t for t in (title, desc, page_text(page)) if t)
        if not text_.strip():
            return None
        result = self.extractor.extract(PostInput(text=text_, posted_at=clock.now(), platform="link"))
        return result.draft


def install() -> None:
    s = get_pipeline_settings()
    if not s.pipeline_in_api:
        return
    api_extractor.set_extractor(LinkExtractor())
    lifecycle.add_hook(trust.on_signal)
