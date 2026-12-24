import os
from datetime import datetime, timedelta

# Settings are read once, so set the test environment before the app is imported.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://irl:irl@localhost:5432/irl_test")
os.environ["ENV"] = "test"
os.environ["REDIS_URL"] = ""
os.environ["JWT_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["OTP_PEPPER"] = "test-pepper"
os.environ["ADMIN_API_KEY"] = "test-admin"
os.environ["GOOGLE_PLACES_API_KEY"] = ""

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402
from sqlalchemy import text  # noqa: E402

from irl_api import cache, clock, ids  # noqa: E402
from irl_api.auth import google, sms, tokens  # noqa: E402
from irl_api.db import get_engine  # noqa: E402
from irl_api.main import create_app  # noqa: E402
from irl_api.services import extractor, geocoder  # noqa: E402

BACKEND = os.path.dirname(os.path.dirname(__file__))
# Thursday 24 Dec 2026, 6:05 PM in Bengaluru (the spec's example window starts here)
NOW = datetime(2026, 12, 24, 18, 5, tzinfo=clock.IST)
TABLES = "otp_codes, flags, signals, source_mentions, raw_posts, sources, events, venues, users"

# A box around central Bengaluru that covers the seed neighbourhoods
CITY_BBOX = "77.50,12.85,77.75,13.10"
INDIRANAGAR = (77.6408, 12.9784)
KORAMANGALA = (77.6245, 12.9352)


def alembic_config() -> Config:
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "migrations"))
    cfg.attributes["database_url"] = os.environ["DATABASE_URL"]
    return cfg


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean(migrated_db):
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} CASCADE"))
    clock.freeze(NOW)
    cache.set_client(None)
    sms.set_sender(None)
    google.set_verifier(None)
    geocoder.set_geocoder(None)
    extractor.set_extractor(None)
    yield
    clock.freeze(None)


@pytest.fixture
def client():
    return TestClient(create_app())


@pytest.fixture
def db():
    with get_engine().begin() as conn:
        yield conn


class Factory:
    def user(self, name: str = "Asha", scout_points: int = 0):
        uid = ids.new_uuid()
        with get_engine().begin() as conn:
            conn.execute(
                text("INSERT INTO users (id, display_name, scout_points) VALUES (:id, :n, :p)"),
                {"id": uid, "n": name, "p": scout_points},
            )
        return uid, {"Authorization": f"Bearer {tokens.issue(uid)}"}

    def venue(self, name="Toit-ish Taproom", at=INDIRANAGAR, locality="Indiranagar", address="100 Ft Rd"):
        vid = ids.new_uuid()
        with get_engine().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO venues (id, name, address, locality, location) VALUES "
                    "(:id, :n, :a, :l, CAST(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326) AS geography))"
                ),
                {"id": vid, "n": name, "a": address, "l": locality, "lng": at[0], "lat": at[1]},
            )
        return vid

    def event(
        self,
        venue=None,
        title="Indie gig: three local bands",
        category="Music",
        starts_in_hours: float = 2.0,
        duration_hours: float | None = None,
        status="live",
        trust=0.8,
        going=0,
        price=None,
        dropped_by=None,
        vibe="Buzzing",
        mentions=(("instagram", None),),
    ):
        venue = venue or self.venue()
        eid = ids.new_uuid()
        starts = NOW + timedelta(hours=starts_in_hours)
        ends = starts + timedelta(hours=duration_hours) if duration_hours is not None else None
        with get_engine().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO events (id, title, category, vibe, starts_at, ends_at, venue_id, price_inr, "
                    "trust_score, going_count, status, dropped_by) VALUES (:id, :t, CAST(:c AS event_category), "
                    ":vibe, :s, :e, :v, :p, :trust, :g, CAST(:st AS event_status), :d)"
                ),
                {
                    "id": eid,
                    "t": title,
                    "c": category,
                    "vibe": vibe,
                    "s": starts,
                    "e": ends,
                    "v": venue,
                    "p": price,
                    "trust": trust,
                    "g": going,
                    "st": status,
                    "d": dropped_by,
                },
            )
            for platform, url in mentions:
                conn.execute(
                    text(
                        "INSERT INTO source_mentions (id, event_id, platform, url, extracted_json, seen_at) "
                        "VALUES (:id, :e, CAST(:p AS platform), :u, :j, :seen)"
                    ),
                    {"id": ids.new_uuid(), "e": eid, "p": platform, "u": url, "j": Jsonb({}), "seen": NOW},
                )
        return ids.encode("event", eid)


@pytest.fixture
def make():
    return Factory()
