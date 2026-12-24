"""Reddit through its official Data API (OAuth, application-only).

Needs a Reddit "script" or "web" app's client id and secret (REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET)
and a descriptive User-Agent, as Reddit's API rules require. Source handle: ``r/bangalore``.
Optional config: ``{"query": "event OR gig", "limit": 100}`` to search the subreddit instead of
reading its newest posts.
"""

from __future__ import annotations

import html
from datetime import UTC, datetime

import httpx

from ..config import get_pipeline_settings
from .base import CollectedPost, NotConfigured, Source

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
API = "https://oauth.reddit.com"


class RedditCollector:
    platform = "reddit"

    def _token(self, client: httpx.Client) -> str:
        s = get_pipeline_settings()
        if not s.reddit_client_id or not s.reddit_client_secret:
            raise NotConfigured("REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET are not set")
        r = client.post(
            TOKEN_URL,
            data={"grant_type": "client_credentials"},
            auth=(s.reddit_client_id, s.reddit_client_secret),
            headers={"User-Agent": s.reddit_user_agent},
        )
        r.raise_for_status()
        return r.json()["access_token"]

    def fetch(self, source: Source, client: httpx.Client) -> list[CollectedPost]:
        s = get_pipeline_settings()
        sub = source.handle.removeprefix("r/").strip("/")
        token = self._token(client)
        limit = int(source.config.get("limit", 100))
        headers = {"Authorization": f"bearer {token}", "User-Agent": s.reddit_user_agent}
        if source.config.get("query"):
            r = client.get(
                f"{API}/r/{sub}/search",
                params={"q": source.config["query"], "restrict_sr": 1, "sort": "new", "limit": limit},
                headers=headers,
            )
        else:
            r = client.get(f"{API}/r/{sub}/new", params={"limit": limit}, headers=headers)
        r.raise_for_status()
        out = []
        for child in r.json().get("data", {}).get("children", []):
            d = child.get("data", {})
            images = []
            if d.get("post_hint") == "image" and d.get("url"):
                images.append(d["url"])
            else:
                for img in (d.get("preview") or {}).get("images", [])[:1]:
                    src = (img.get("source") or {}).get("url")
                    if src:
                        images.append(html.unescape(src))
            out.append(
                CollectedPost(
                    external_id=d.get("name") or f"t3_{d['id']}",
                    text=f"{d.get('title', '')}\n\n{d.get('selftext', '')}".strip(),
                    url=f"https://www.reddit.com{d['permalink']}" if d.get("permalink") else None,
                    image_urls=images,
                    posted_at=datetime.fromtimestamp(d["created_utc"], UTC) if d.get("created_utc") else None,
                )
            )
        return out
