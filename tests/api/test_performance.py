"""Performance (spec B4 and T7): the map query's p95 stays under 300 ms with 5,000 events.

The 5,000 events are spread across the city, over the next 30 days, in every status. Requests
mix zoom levels, windows and filters like real map use. Timing is measured around the HTTP
call into the real app and Postgres, without the Redis cache.
"""

import random
import statistics
import time

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.perf

N_EVENTS = 5000
N_REQUESTS = 120
P95_LIMIT_MS = 300


@pytest.fixture
def busy_city(engine):
    """5,000 events at 800 venues, inserted in one go with SQL."""
    with engine.begin() as conn:
        conn.execute(
            text("""
            INSERT INTO venues (id, name, locality, location)
            SELECT gen_random_uuid(), 'Venue ' || i,
                   (ARRAY['Indiranagar','Koramangala','HSR Layout','Church Street','Malleshwaram'])[1 + i % 5],
                   CAST(ST_SetSRID(ST_MakePoint(77.50 + random() * 0.25, 12.85 + random() * 0.25), 4326) AS geography)
            FROM generate_series(1, 800) i
            """)
        )
        conn.execute(
            text("""
            WITH v AS (SELECT id, row_number() OVER () AS n FROM venues)
            INSERT INTO events (id, title, category, starts_at, ends_at, venue_id, trust_score, going_count, status)
            SELECT gen_random_uuid(), 'Event ' || i,
                   CAST((ARRAY['Music','Food','Outdoors','Art','Meetups'])[1 + i % 5] AS event_category),
                   now() + (random() * interval '30 days'), NULL,
                   (SELECT id FROM v WHERE n = 1 + i % 800),
                   random(), (random() * 300)::int,
                   CAST(CASE WHEN i % 10 < 7 THEN 'live' WHEN i % 10 < 8 THEN 'pending'
                             WHEN i % 10 < 9 THEN 'ended' ELSE 'flagged' END AS event_status)
            FROM generate_series(1, :n) i
            """),
            {"n": N_EVENTS},
        )
        conn.execute(text("ANALYZE events; ANALYZE venues;"))
    assert engine.connect().execute(text("SELECT count(*) FROM events")).scalar() == N_EVENTS


def random_request(rng: random.Random) -> dict:
    span = rng.choice([0.02, 0.05, 0.1, 0.25])  # street level to whole city
    lng = rng.uniform(77.50, 77.75 - span)
    lat = rng.uniform(12.85, 13.10 - span)
    params = {
        "bbox": f"{lng:.4f},{lat:.4f},{lng + span:.4f},{lat + span:.4f}",
        "when": rng.choice(["tonight", "weekend", "any"]),
    }
    if rng.random() < 0.3:
        params["category"] = rng.choice(["Music", "Food", "Outdoors", "Art", "Meetups"])
    if rng.random() < 0.5:
        params["near"] = f"{lng + span / 2:.4f},{lat + span / 2:.4f}"
    if rng.random() < 0.1:
        params["q"] = "Event 1"
    return params


def test_map_query_p95_under_300ms(api, busy_city, freeze):
    from irl_api import clock

    clock.freeze(None)  # the generated events are relative to the real clock
    rng = random.Random(42)
    for _ in range(5):  # warm up connections and plans
        api.get("/v1/events", params=random_request(rng))
    timings = []
    for _ in range(N_REQUESTS):
        params = random_request(rng)
        started = time.perf_counter()
        r = api.get("/v1/events", params=params)
        timings.append((time.perf_counter() - started) * 1000)
        assert r.status_code == 200
    p95 = statistics.quantiles(timings, n=20)[18]
    print(f"map query over {N_EVENTS} events: median {statistics.median(timings):.0f} ms, p95 {p95:.0f} ms")
    assert p95 < P95_LIMIT_MS


def test_whole_city_at_anytime_still_returns_at_most_the_limit(api, busy_city):
    from irl_api import clock

    clock.freeze(None)
    r = api.get("/v1/events", params={"bbox": "77.50,12.85,77.75,13.10", "when": "any", "limit": 500})
    assert r.status_code == 200
    assert len(r.json()["events"]) == 500
