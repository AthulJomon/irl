"""B11: load Phase 0 hosts (sources) and venues.

    python -m irl_api.seed seed/phase0.sample.json            # hosts and venues
    python -m irl_api.seed seed/phase0.sample.json --demo     # plus a few live demo events (dev only)

Running it twice changes nothing: sources match on (platform, handle) and venues on name within 150 m.
"""

import argparse
import json
import random
from datetime import timedelta
from pathlib import Path

from psycopg.types.json import Jsonb
from sqlalchemy import Connection, text

from . import clock, ids
from .db import get_engine
from .services.venues import find_or_create

DEMO = [
    ("Indie gig: three local bands", "Music", "Buzzing", 0),
    ("Sunday morning run club", "Outdoors", "Chill", 1),
    ("Street food walk", "Food", "Cozy", 2),
    ("Open mic poetry night", "Art", "Cozy", 3),
    ("Founders and coffee meetup", "Meetups", "Chill", 4),
]


def load(conn: Connection, data: dict, demo: bool = False) -> dict[str, int]:
    n_sources = 0
    for s in data.get("sources", []):
        n_sources += conn.execute(
            text(
                "INSERT INTO sources (id, platform, handle, reputation, is_partner) "
                "VALUES (:id, CAST(:p AS platform), :h, :r, :partner) ON CONFLICT (platform, handle) DO NOTHING"
            ),
            {
                "id": ids.new_uuid(),
                "p": s["platform"],
                "h": s["handle"],
                "r": s.get("reputation", 0.5),
                "partner": s.get("is_partner", False),
            },
        ).rowcount
    venue_ids = []
    for v in data.get("venues", []):
        venue_ids.append(find_or_create(conn, v["name"], v["lng"], v["lat"], v["locality"], v.get("address")))
    n_events = 0
    if demo:
        now = clock.now()
        for (title, cat, vibe, i), vid in zip(DEMO, venue_ids, strict=False):
            eid = ids.new_uuid()
            conn.execute(
                text("""INSERT INTO events (id, title, category, vibe, starts_at, venue_id, price_inr,
                                            trust_score, going_count, status)
                        VALUES (:id, :t, CAST(:c AS event_category), :vibe, :s, :v, :p, :trust, 0, 'live')"""),
                {
                    "id": eid,
                    "t": title,
                    "c": cat,
                    "vibe": vibe,
                    "s": now + timedelta(hours=1 + i),
                    "v": vid,
                    "p": random.choice([0, 300, None]),
                    "trust": 0.8,
                },
            )
            conn.execute(
                text(
                    "INSERT INTO source_mentions (id, event_id, platform, extracted_json) "
                    "VALUES (:id, :e, 'instagram', :j)"
                ),
                {"id": ids.new_uuid(), "e": eid, "j": Jsonb({"demo": True})},
            )
            n_events += 1
    return {"sources": n_sources, "venues": len(venue_ids), "demo_events": n_events}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--demo", action="store_true", help="also add live demo events starting in the next hours")
    args = ap.parse_args()
    data = json.loads(args.file.read_text())
    with get_engine().begin() as conn:
        print(load(conn, data, demo=args.demo))


if __name__ == "__main__":
    main()
