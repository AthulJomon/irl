import os
from datetime import datetime, timedelta

# Settings are read once, so set the test environment before anything is imported.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://irl:irl@localhost:5432/irl_test")
os.environ["ENV"] = "test"
os.environ["REDIS_URL"] = ""
os.environ["JWT_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["OTP_PEPPER"] = "test-pepper"
os.environ["ADMIN_API_KEY"] = "test-admin"
os.environ["GOOGLE_PLACES_API_KEY"] = ""
for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "REDDIT_CLIENT_ID", "X_BEARER_TOKEN"):
    os.environ.pop(k, None)
os.environ["EXTRACTOR"] = "rules"
os.environ["OCR"] = "none"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from irl_api import clock, ids  # noqa: E402
from irl_api.db import get_engine  # noqa: E402
from irl_api.services import extractor, geocoder, lifecycle  # noqa: E402
from irl_api.services.geocoder import Place  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402
from sqlalchemy import text  # noqa: E402

BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "backend")
# Thursday 24 Dec 2026, 6:05 PM in Bengaluru, the same frozen time as the API's tests
NOW = datetime(2026, 12, 24, 18, 5, tzinfo=clock.IST)
TABLES = (
    "reputation_ledger, dead_letters, otp_codes, flags, signals, source_mentions, raw_posts, sources, events, "
    "venues, users"
)
INDIRANAGAR = (77.6408, 12.9784)
KORAMANGALA = (77.6245, 12.9352)


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "migrations"))
    cfg.attributes["database_url"] = os.environ["DATABASE_URL"]
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean(migrated_db):
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} CASCADE"))
    clock.freeze(NOW)
    geocoder.set_geocoder(None)
    extractor.set_extractor(None)
    lifecycle._hooks.clear()
    yield
    clock.freeze(None)


@pytest.fixture
def db():
    with get_engine().begin() as conn:
        yield conn


class FakeGeocoder:
    def __init__(self, places: dict[str, Place] | None = None):
        self.places = places or {}
        self.calls: list[str] = []

    def search(self, query, near=None, limit=10):
        self.calls.append(query)
        for key, place in self.places.items():
            if key.lower() in query.lower():
                return [place]
        return []


@pytest.fixture
def fake_geocoder():
    g = FakeGeocoder(
        {
            "Lumen Room": Place("gp_lumen", "The Lumen Room", "12 CMH Rd", "Indiranagar", *INDIRANAGAR),
            "Kiln & Co": Place("gp_kiln", "Kiln & Co Studio", "5th Block", "Koramangala", *KORAMANGALA),
            "Mysuru Palace": Place("gp_far", "Far Away Hall", "Mysuru", "Mysuru", 76.65, 12.30),
        }
    )
    geocoder.set_geocoder(g)
    return g


class Factory:
    def source(
        self, platform="instagram", handle="lumenroom", reputation=0.5, is_partner=True, config=None, active=True
    ):
        sid = ids.new_uuid()
        with get_engine().begin() as conn:
            conn.execute(
                text("""INSERT INTO sources (id, platform, handle, reputation, is_partner, active, config)
                        VALUES (:id, CAST(:p AS platform), :h, :r, :partner, :a, :c)"""),
                {
                    "id": sid,
                    "p": platform,
                    "h": handle,
                    "r": reputation,
                    "partner": is_partner,
                    "a": active,
                    "c": Jsonb(config or {}),
                },
            )
        return sid

    def raw_post(
        self,
        source_id,
        text_="",
        url=None,
        posted_hours_ago=2.0,
        images=(),
        stage="collected",
        draft=None,
        external_id=None,
    ):
        rid = ids.new_uuid()
        with get_engine().begin() as conn:
            conn.execute(
                text("""INSERT INTO raw_posts (id, source_id, external_id, url, raw_text, image_urls, posted_at,
                                               stage, draft)
                        VALUES (:id, :s, :x, :u, :t, :imgs, :at, :st, :d)"""),
                {
                    "id": rid,
                    "s": source_id,
                    "x": external_id or str(rid),
                    "u": url,
                    "t": text_,
                    "imgs": list(images),
                    "at": NOW - timedelta(hours=posted_hours_ago),
                    "st": stage,
                    "d": Jsonb(draft) if draft else None,
                },
            )
        return rid

    def user(self, name="Asha"):
        uid = ids.new_uuid()
        with get_engine().begin() as conn:
            conn.execute(text("INSERT INTO users (id, display_name) VALUES (:id, :n)"), {"id": uid, "n": name})
        return uid


@pytest.fixture
def make():
    return Factory()


def draft_json(
    title="Indie night with The Lumens",
    starts_in_hours=26.0,
    venue="Lumen Room",
    locality="Indiranagar",
    confidence=0.9,
    category="Music",
    price=500,
):
    return {
        "is_event": True,
        "title": title,
        "category": category,
        "starts_at": (NOW + timedelta(hours=starts_in_hours)).isoformat(),
        "ends_at": None,
        "venue_name": venue,
        "locality": locality,
        "price_inr": price,
        "vibe": None,
        "confidence": confidence,
    }
