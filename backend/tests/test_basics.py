from datetime import datetime

import pytest

from irl_api import clock, ids
from irl_api.config import get_settings
from irl_api.services import ranking, windows
from irl_api.services.presenters import crowd, source_summary


def test_health(client):
    r = client.get("/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok", "redis": "off"}


def test_ids_round_trip():
    u = ids.new_uuid()
    pub = ids.encode("event", u)
    assert pub.startswith("evt_") and len(pub) == 30
    assert ids.decode("event", pub) == u
    assert ids.decode("event", pub.lower()) == u
    assert ids.decode("venue", pub) is None
    assert ids.decode("event", "evt_nope") is None
    assert ids.decode("event", "evt_" + "Z" * 26) is None  # overflows 128 bits


def ist(*a):
    return datetime(*a, tzinfo=clock.IST)


@pytest.mark.parametrize(
    "now, start, end",
    [
        (ist(2026, 12, 24, 18, 5), ist(2026, 12, 24, 18, 5), ist(2026, 12, 25, 4, 0)),
        (ist(2026, 12, 24, 10, 0), ist(2026, 12, 24, 10, 0), ist(2026, 12, 25, 4, 0)),
        (ist(2026, 12, 25, 1, 30), ist(2026, 12, 25, 1, 30), ist(2026, 12, 25, 4, 0)),
        (ist(2026, 12, 25, 4, 0), ist(2026, 12, 25, 4, 0), ist(2026, 12, 26, 4, 0)),
    ],
)
def test_tonight_window(now, start, end):
    assert windows.window("tonight", now) == (start, end)


@pytest.mark.parametrize(
    "now, start, end",
    [
        # Thursday: the coming weekend
        (ist(2026, 12, 24, 18, 5), ist(2026, 12, 25, 18, 0), ist(2026, 12, 28, 0, 0)),
        # Friday before 6 PM: starts at 6 PM
        (ist(2026, 12, 25, 17, 59), ist(2026, 12, 25, 18, 0), ist(2026, 12, 28, 0, 0)),
        # Friday after 6 PM: starts now
        (ist(2026, 12, 25, 19, 0), ist(2026, 12, 25, 19, 0), ist(2026, 12, 28, 0, 0)),
        # Sunday late: still this weekend
        (ist(2026, 12, 27, 23, 30), ist(2026, 12, 27, 23, 30), ist(2026, 12, 28, 0, 0)),
        # Monday: next weekend
        (ist(2026, 12, 28, 0, 0), ist(2027, 1, 1, 18, 0), ist(2027, 1, 4, 0, 0)),
    ],
)
def test_weekend_window(now, start, end):
    assert windows.window("weekend", now) == (start, end)


def test_any_window():
    now = ist(2026, 12, 24, 18, 5)
    assert windows.window("any", now) == (now, ist(2027, 1, 23, 18, 5))


def test_ranking_prefers_sooner_busier_trusted_nearer():
    s = get_settings()
    base = ranking.rank_python(s, 2, 50, 0.8, 1.0)
    assert ranking.rank_python(s, 0.5, 50, 0.8, 1.0) > base
    assert ranking.rank_python(s, 2, 150, 0.8, 1.0) > base
    assert ranking.rank_python(s, 2, 50, 0.95, 1.0) > base
    assert ranking.rank_python(s, 2, 50, 0.8, 0.2) > base
    # a new free event with nobody going still gets a real rank
    assert ranking.rank_python(s, 1, 0, 0.7, None) > 0.1
    assert 0 < base <= 1


def test_crowd_bands():
    assert [crowd(n) for n in (0, 10, 50, 150)] == ["Quiet", "Lively", "Busy", "Packed"]


def test_source_summary():
    assert source_summary({"instagram": 3}) == "Found on Instagram · matched 3 posts"
    assert source_summary({"instagram": 1}) == "Found on Instagram · matched 1 post"
    assert source_summary({"instagram": 2, "reddit": 1}) == "Found on Instagram and Reddit · matched 3 posts"
    assert source_summary({"user": 1}, confirms=2) == "Dropped by a local · confirmed by 2"
    assert source_summary({}) == "Added by irl."


def test_refuses_placeholder_secrets_in_production(monkeypatch):
    from irl_api.main import create_app

    s = get_settings()
    monkeypatch.setattr(s, "env", "production")
    monkeypatch.setattr(s, "jwt_secret", "change-me")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        create_app()
    monkeypatch.setattr(s, "jwt_secret", "x" * 40)
    create_app()
