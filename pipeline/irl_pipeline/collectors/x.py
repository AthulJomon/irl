"""X (Twitter) through the official X API v2 (paid; the spec's default puts X "later", Q7).

Off unless X_BEARER_TOKEN is set. Source config: ``{"user_id": "12345"}`` for the account to read.
"""

from __future__ import annotations

from datetime import datetime

import httpx

from ..config import get_pipeline_settings
from .base import CollectedPost, NotConfigured, Source

API = "https://api.x.com/2"


class XCollector:
    platform = "x"

    def fetch(self, source: Source, client: httpx.Client) -> list[CollectedPost]:
        s = get_pipeline_settings()
        if not s.x_bearer_token:
            raise NotConfigured("X_BEARER_TOKEN is not set (X is paid and planned for later)")
        user_id = source.config.get("user_id")
        if not user_id:
            raise NotConfigured("source config needs user_id")
        r = client.get(
            f"{API}/users/{user_id}/tweets",
            params={
                "max_results": int(source.config.get("limit", 50)),
                "tweet.fields": "created_at",
                "expansions": "attachments.media_keys",
                "media.fields": "url,type",
                "exclude": "retweets,replies",
            },
            headers={"Authorization": f"Bearer {s.x_bearer_token}"},
        )
        r.raise_for_status()
        j = r.json()
        media = {m["media_key"]: m for m in (j.get("includes") or {}).get("media", [])}
        out = []
        for t in j.get("data", []):
            keys = (t.get("attachments") or {}).get("media_keys", [])
            images = [
                media[k]["url"] for k in keys if k in media and media[k].get("type") == "photo" and "url" in media[k]
            ]
            ts = t.get("created_at")
            out.append(
                CollectedPost(
                    external_id=t["id"],
                    text=t.get("text", ""),
                    url=f"https://x.com/{source.handle.lstrip('@')}/status/{t['id']}",
                    image_urls=images,
                    posted_at=datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None,
                )
            )
        return out
