"""Shared setup for the API integration tests.

The tests run the real FastAPI app (from ../backend) against a real Postgres with PostGIS and
pgvector. Locally that is your own database; in CI it is a Docker container. The clock is frozen
so time windows can be tested at exact boundaries (for example Friday 5:59 PM and 6:00 PM).

Database: set IRL_TEST_DATABASE_URL, for example
    postgresql+psycopg://irl:irl@localhost:5432/irl_it
Every table is emptied before each test, so use a database you don't mind wiping.
"""

import os
from datetime import datetime, time, timedelta

# The backend reads its settings once, so the test environment is set before it is imported.
os.environ["DATABASE_URL"] = os.environ.get(
    "IRL_TEST_DATABASE_URL", "postgresql+psycopg://irl:irl@localhost:5432/irl_it"
)
os.environ["ENV"] = "test"
os.environ["REDIS_URL"] = ""  # the cache has its own tests with fakeredis
os.environ["JWT_SECRET"] = "integration-test-secret-at-least-32-bytes"
os.environ["OTP_PEPPER"] = "integration-test-pepper"
os.environ["ADMIN_API_KEY"] = "integration-test-admin"
os.environ["GOOGLE_PLACES_API_KEY"] = ""

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fixtures.seed import Seeder, load_bengaluru, wipe  # noqa: E402
from irl_api import cache, clock  # noqa: E402
from irl_api.auth import google, sms  # noqa: E402
from irl_api.db import get_engine  # noqa: E402
from irl_api.main import create_app  # noqa: E402
from irl_api.services import extractor, geocoder  # noqa: E402

IST = clock.IST
BACKEND = os.path.join(os.path.dirname(__file__), "..", "..", "backend")
ADMIN_HEADERS = {"X-Admin-Key": os.environ["ADMIN_API_KEY"]}

# A box around central Bengaluru that covers all 5 seed neighbourhoods.
CITY_BBOX = "77.50,12.85,77.75,13.10"


def _base_monday() -> datetime:
    """Monday 00:00 IST of the week two weeks before this one.

    Frozen times sit in that week, so they are always in the past (sign-in tokens are valid)
    and the weekday is known, whatever day the tests run.
    """
    today = datetime.now(IST).date()
    monday = today - timedelta(days=today.weekday()) - timedelta(weeks=2)
    return datetime.combine(monday, time(0, 0), IST)


BASE_MONDAY = _base_monday()
DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def at(day: str, hour: int, minute: int = 0, week: int = 0) -> datetime:
    """A wall-clock time in Bengaluru in the test week, e.g. at("fri", 18) is Friday 6:00 PM."""
    return BASE_MONDAY + timedelta(weeks=week, days=DAYS[day], hours=hour, minutes=minute)


# The default "now" for tests: Thursday 8:00 PM.
NOW = at("thu", 20)


@pytest.fixture(scope="session")
def engine():
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "migrations"))
    cfg.attributes["database_url"] = os.environ["DATABASE_URL"]
    command.upgrade(cfg, "head")
    return get_engine()


@pytest.fixture(autouse=True)
def clean_world(engine):
    """Empty database, frozen clock at NOW, no cache, and no outside services."""
    wipe(engine)
    clock.freeze(NOW)
    cache.set_client(None)
    sms.set_sender(None)
    google.set_verifier(None)
    geocoder.set_geocoder(None)
    extractor.set_extractor(None)
    yield
    clock.freeze(None)


@pytest.fixture(scope="session")
def app():
    return create_app()


@pytest.fixture
def api(app):
    """An HTTP client for the real app. Responses are real responses from Postgres."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def freeze():
    """freeze(datetime) moves the frozen clock, e.g. freeze(at("fri", 17, 59))."""

    def _freeze(when: datetime) -> datetime:
        clock.freeze(when)
        return when

    return _freeze


@pytest.fixture
def seed(engine):
    return Seeder(engine, NOW)


@pytest.fixture
def world(seed):
    """The repeatable Bengaluru fixture set (tests/fixtures/bengaluru.json)."""
    return load_bengaluru(seed, going={"indie_gig": 3, "food_walk": 2, "night_run": 1})


def events_in(response) -> list[str]:
    """Event ids from a GET /v1/events response, in order."""
    assert response.status_code == 200, response.text
    return [e["id"] for e in response.json()["events"]]
