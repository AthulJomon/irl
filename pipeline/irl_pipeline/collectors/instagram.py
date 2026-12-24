"""Partner Instagram accounts through the official Instagram Graph API.

Only accounts that grant access: each partner (a venue or host with a professional account) connects
it to our Meta app, and we keep their long-lived token in an environment variable. Source config:
``{"ig_user_id": "1784...", "token_env": "IG_TOKEN_SOMEVENUE"}``. Nothing else on Instagram is read.
"""

from __future__ import annotations

from datetime import datetime

import httpx

from ..config import get_pipeline_settings
from .base import CollectedPost, NotConfigured, Source, secret_from_env

FIELDS = "id,caption,media_type,media_url,permalink,timestamp,children{media_type,media_url}"


class InstagramCollector:
    platform = "instagram"

    def fetch(self, source: Source, client: httpx.Client) -> list[CollectedPost]:
        s = get_pipeline_settings()
        user_id = source.config.get("ig_user_id")
        if not user_id:
            raise NotConfigured("source config needs ig_user_id")
        token = secret_from_env(source)
        r = client.get(
            f"https://graph.facebook.com/{s.instagram_graph_version}/{user_id}/media",
            params={"fields": FIELDS, "limit": int(source.config.get("limit", 25)), "access_token": token},
        )
        r.raise_for_status()
        out = []
        for m in r.json().get("data", []):
            images = []
            if m.get("media_type") == "IMAGE" and m.get("media_url"):
                images.append(m["media_url"])
            for c in (m.get("children") or {}).get("data", []):
                if c.get("media_type") == "IMAGE" and c.get("media_url"):
                    images.append(c["media_url"])
            ts = m.get("timestamp")
            out.append(
                CollectedPost(
                    external_id=m["id"],
                    text=m.get("caption") or "",
                    url=m.get("permalink"),
                    image_urls=images[:4],
                    posted_at=datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S%z") if ts else None,
                )
            )
        return out
