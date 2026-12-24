"""Test data for irl. (spec task T5).

``Seeder`` writes users, venues, events, source mentions, signals and flags straight into
Postgres, so a test can set up exactly the world it needs. ``load_bengaluru`` loads the
repeatable fixture set in ``bengaluru.json``: venues in the 5 seed neighbourhoods and events in
every status (live, pending, ended, flagged), with times relative to ``now``.

It uses the backend's own id and token helpers (``irl_api.ids``, ``irl_api.auth.tokens``) so the
ids and tokens look exactly like the real ones. It never changes backend code.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from psycopg.types.json import Jsonb
from sqlalchemy import Engine, text

from irl_api import ids
from irl_api.auth import tokens

FIXTURES = Path(__file__).parent / "bengaluru.json"

ALL_TABLES = "otp_codes, flags, signals, source_mentions, raw_posts, sources, events, venues, users"


def wipe(engine: Engine) -> None:
    """Empty every table (keeps the schema)."""
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {ALL_TABLES} CASCADE"))


@dataclass
class User:
    uuid: uuid.UUID
    id: str
    token: str = field(repr=False)
    phone: str | None = None

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@dataclass
class Seeded:
    """What ``load_bengaluru`` created, by fixture key."""

    venues: dict[str, str] = field(default_factory=dict)  # key -> public venue id
    events: dict[str, str] = field(default_factory=dict)  # key -> public event id
    dropper: User | None = None


class Seeder:
    def __init__(self, engine: Engine, now: datetime):
        self.engine = engine
        self.now = now
        self._n = 0

    # people ---------------------------------------------------------------
    def user(self, name: str = "Asha", phone: str | None = None, scout_points: int = 0) -> User:
        uid = ids.new_uuid()
        with self.engine.begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, display_name, phone, scout_points) VALUES (:id, :n, :ph, :p)"),
                {"id": uid, "n": name, "ph": phone, "p": scout_points},
            )
        return User(uid, ids.encode("user", uid), tokens.issue(uid), phone)

    # places ---------------------------------------------------------------
    def venue(
        self,
        name: str = "Toit-ish Taproom",
        lng: float = 77.6408,
        lat: float = 12.9784,
        locality: str = "Indiranagar",
        address: str | None = "100 Feet Road",
    ) -> str:
        vid = ids.new_uuid()
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO venues (id, name, address, locality, location) VALUES (:id, :n, :a, :l, "
                    "CAST(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326) AS geography))"
                ),
                {"id": vid, "n": name, "a": address, "l": locality, "lng": lng, "lat": lat},
            )
        return ids.encode("venue", vid)

    # events ---------------------------------------------------------------
    def event(
        self,
        venue: str | None = None,
        title: str | None = None,
        category: str = "Music",
        starts_at: datetime | None = None,
        starts_in_hours: float = 2.0,
        duration_hours: float | None = 3.0,
        status: str = "live",
        trust: float = 0.8,
        going: int = 0,
        price_inr: int | None = None,
        dropped_by: User | None = None,
        vibe: str | None = "Buzzing",
        mentions: list | tuple = (("instagram", None),),
        verified_by: str | None = None,
    ) -> str:
        """Insert one event. ``going`` adds that many real going signals from new users,
        so going_count always equals the number of going signals."""
        self._n += 1
        venue = venue or self.venue()
        eid = ids.new_uuid()
        starts = starts_at or (self.now + timedelta(hours=starts_in_hours))
        ends = starts + timedelta(hours=duration_hours) if duration_hours is not None else None
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO events (id, title, category, vibe, starts_at, ends_at, venue_id, price_inr, "
                    "trust_score, going_count, status, dropped_by, verified_by, verified_at) VALUES "
                    "(:id, :t, CAST(:c AS event_category), :vibe, :s, :e, :v, :p, :trust, 0, "
                    "CAST(:st AS event_status), :d, :vb, :va)"
                ),
                {
                    "id": eid,
                    "t": title or f"Test event {self._n}",
                    "c": category,
                    "vibe": vibe,
                    "s": starts,
                    "e": ends,
                    "v": ids.decode("venue", venue),
                    "p": price_inr,
                    "trust": trust,
                    "st": status,
                    "d": dropped_by.uuid if dropped_by else None,
                    "vb": verified_by,
                    "va": self.now if verified_by else None,
                },
            )
            for platform, url in mentions:
                conn.execute(
                    text(
                        "INSERT INTO source_mentions (id, event_id, platform, url, extracted_json, seen_at) "
                        "VALUES (:id, :e, CAST(:p AS platform), :u, :j, :seen)"
                    ),
                    {"id": ids.new_uuid(), "e": eid, "p": platform, "u": url, "j": Jsonb({}), "seen": self.now},
                )
        public = ids.encode("event", eid)
        for i in range(going):
            self.signal(self.user(f"Goer {i}"), public, "going")
        return public

    def signal(self, user: User, event_id: str, type_: str) -> None:
        eid = ids.decode("event", event_id)
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO signals (user_id, event_id, type, created_at) VALUES (:u, :e, "
                    "CAST(:t AS signal_type), :now) ON CONFLICT DO NOTHING"
                ),
                {"u": user.uuid, "e": eid, "t": type_, "now": self.now},
            )
            conn.execute(
                text(
                    "UPDATE events SET going_count = (SELECT count(*) FROM signals WHERE event_id = :e "
                    "AND type = 'going') WHERE id = :e"
                ),
                {"e": eid},
            )

    # reading back -----------------------------------------------------------
    def status_of(self, event_id: str) -> str:
        with self.engine.begin() as conn:
            return conn.execute(
                text("SELECT status::text FROM events WHERE id = :id"), {"id": ids.decode("event", event_id)}
            ).scalar_one()

    def scalar(self, sql: str, **params):
        with self.engine.begin() as conn:
            return conn.execute(text(sql), params).scalar()


def load_bengaluru(seeder: Seeder, going: dict[str, int] | None = None, start_hours=None) -> Seeded:
    """Load ``bengaluru.json``. ``going`` optionally gives going counts by event key.

    ``start_hours`` optionally maps each fixture's ``starts_in_hours`` to the value to use, so a
    seed made late at night can keep the "tonight" events inside the Tonight window.
    """
    data = json.loads(FIXTURES.read_text())
    out = Seeded()
    out.dropper = seeder.user("Fixture dropper")
    for v in data["venues"]:
        out.venues[v["key"]] = seeder.venue(v["name"], v["lng"], v["lat"], v["locality"], v["address"])
    going = going or {}
    for e in data["events"]:
        out.events[e["key"]] = seeder.event(
            venue=out.venues[e["venue"]],
            title=e["title"],
            category=e["category"],
            vibe=e["vibe"],
            starts_in_hours=start_hours(e["starts_in_hours"]) if start_hours else e["starts_in_hours"],
            duration_hours=e["duration_hours"],
            status=e["status"],
            trust=e["trust"],
            going=going.get(e["key"], e["going"]),
            price_inr=e["price_inr"],
            dropped_by=out.dropper if e.get("dropped") else None,
            mentions=[tuple(m) for m in e["mentions"]],
        )
    return out
