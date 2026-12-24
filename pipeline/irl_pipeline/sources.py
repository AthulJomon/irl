"""Stage 1: sources, set by hand in Phase 0.

    python -m irl_pipeline.sources load sources.json     # add or update sources from a file
    python -m irl_pipeline.sources list                  # health and last run of each source
    python -m irl_pipeline.sources collect <platform> <handle>   # run one collect now, no queue

A sources file is a list of objects: platform (listing, reddit, instagram, x), handle, is_partner,
reputation (0 to 1, default 0.5), active, and config (no secrets: name the environment variable that
holds a token, e.g. "token_env": "IG_TOKEN_SOMEVENUE"). See sources.sample.json.
"""

from __future__ import annotations

import json
import sys

from irl_api import ids
from psycopg.types.json import Jsonb
from sqlalchemy import Connection, text

PLATFORMS = ("listing", "reddit", "instagram", "x", "meetup")
SECRET_WORDS = ("token", "secret", "password", "key")


def upsert_source(conn: Connection, item: dict):
    platform = item["platform"]
    if platform not in PLATFORMS:
        raise ValueError(f"platform must be one of {PLATFORMS}")
    config = item.get("config") or {}
    for k, v in config.items():
        if any(w in k.lower() for w in SECRET_WORDS) and not k.endswith("_env"):
            raise ValueError(f"config key {k!r} looks like a secret; put it in an env var and use {k}_env")
        if not isinstance(v, str | int | float | bool):
            raise ValueError(f"config value for {k!r} must be plain")
    rep = float(item.get("reputation", 0.5))
    if not 0 <= rep <= 1:
        raise ValueError("reputation must be between 0 and 1")
    return conn.execute(
        text("""INSERT INTO sources (id, platform, handle, reputation, is_partner, active, config)
                VALUES (:id, CAST(:p AS platform), :h, :r, :partner, :active, :cfg)
                ON CONFLICT (platform, handle) DO UPDATE SET is_partner = EXCLUDED.is_partner,
                     active = EXCLUDED.active, config = EXCLUDED.config
                RETURNING id"""),
        {
            "id": ids.new_uuid(),
            "p": platform,
            "h": item["handle"],
            "r": rep,
            "partner": bool(item.get("is_partner", False)),
            "active": bool(item.get("active", True)),
            "cfg": Jsonb(config),
        },
    ).scalar_one()


def main(argv: list[str]) -> int:
    from irl_api.db import get_engine

    if not argv:
        print(__doc__)
        return 2
    cmd = argv[0]
    with get_engine().begin() as conn:
        if cmd == "load":
            items = json.load(open(argv[1]))
            for item in items:
                upsert_source(conn, item)
            print(f"{len(items)} sources loaded")
        elif cmd == "list":
            rows = conn.execute(
                text("""SELECT platform::text AS p, handle, is_partner, reputation, active, failures,
                               unhealthy_until, last_collected_at, last_error FROM sources ORDER BY platform, handle""")
            ).all()
            for r in rows:
                health = f"paused until {r.unhealthy_until:%d %b %H:%M}" if r.unhealthy_until else "ok"
                print(
                    f"{r.p:10} {r.handle:30} rep {r.reputation:.2f} {'partner ' if r.is_partner else ''}"
                    f"{'' if r.active else 'inactive '}{health} last run {r.last_collected_at or 'never'}"
                    f"{' error: ' + r.last_error if r.last_error else ''}"
                )
        elif cmd == "collect":
            from .collectors import collect_source

            sid = conn.execute(
                text("SELECT id FROM sources WHERE platform = CAST(:p AS platform) AND handle = :h"),
                {"p": argv[1], "h": argv[2]},
            ).scalar()
            if sid is None:
                print("no such source")
                return 1
            out = collect_source(conn, sid)
            print(f"{out['status']}: {len(out['new'])} new posts {out.get('error') or ''}")
        else:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
