"""Redis cache for hot "Tonight" map results.

The spec asks for GET /v1/events results in the Tonight window to be cached for 60 seconds.
The key is the request snapped to a ~100 m grid (bbox rounded to 3 decimals) plus the filters,
so pans by a few pixels share an entry. Only anonymous, un-personalised parts are cached: the
caller's own going/saved state is added after the cache, and requests with `near` (distance
ranking) skip the cache. Redis holds nothing that is not in Postgres. If Redis is down the API
carries on without it.
"""

import hashlib
import json
import logging
from functools import lru_cache

import redis

from .config import get_settings

log = logging.getLogger(__name__)

_client_override: object | None = None


def set_client(client) -> None:
    """Tests can plug in fakeredis, or None to turn the cache off."""
    global _client_override
    _client_override = client if client is not None else False


@lru_cache
def _real_client():
    url = get_settings().redis_url
    if not url:
        return None
    return redis.Redis.from_url(url, socket_timeout=0.2, socket_connect_timeout=0.2)


def client():
    if _client_override is False:
        return None
    if _client_override is not None:
        return _client_override
    return _real_client()


def key(parts: dict) -> str:
    raw = json.dumps(parts, sort_keys=True, default=str)
    return "irl:events:tonight:" + hashlib.sha1(raw.encode()).hexdigest()


def get(k: str):
    c = client()
    if c is None:
        return None
    try:
        v = c.get(k)
    except redis.RedisError as e:  # pragma: no cover - depends on infra
        log.warning("redis get failed: %s", e)
        return None
    return json.loads(v) if v else None


def put(k: str, value, ttl: int) -> None:
    c = client()
    if c is None:
        return
    try:
        c.setex(k, ttl, json.dumps(value, default=str))
    except redis.RedisError as e:  # pragma: no cover
        log.warning("redis set failed: %s", e)


TONIGHT_PATTERN = "irl:events:tonight:*"
_STALE = "irl_tonight_stale"


def clear_tonight() -> None:
    """Drop every cached Tonight answer, so a status change shows on the map at once."""
    c = client()
    if c is None:
        return
    try:
        keys = list(c.scan_iter(match=TONIGHT_PATTERN, count=500))
        if keys:
            c.delete(*keys)
    except redis.RedisError as e:  # pragma: no cover
        log.warning("redis clear failed: %s", e)


def tonight_changed(conn) -> None:
    """Call when an event joins or leaves the map inside ``conn``'s transaction.

    The cache is cleared now and again once the transaction commits (see ``after_commit``), so a
    request that refilled it between the two with the old answer cannot keep that answer for 60 s.
    """
    conn.info[_STALE] = True
    clear_tonight()


def after_commit(conn) -> None:
    """Run by whoever commits ``conn`` (the request dependency and the lifecycle job)."""
    if conn.info.pop(_STALE, False):
        clear_tonight()


def forget_changes(conn) -> None:
    """The transaction rolled back, so nothing changed on the map."""
    conn.info.pop(_STALE, None)
