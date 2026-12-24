"""B4 acceptance: map query p95 under 300 ms with 5,000 events (cache off, the slow path)."""

import statistics
import time

import pytest
from sqlalchemy import text

from irl_api.db import get_engine

from .conftest import CITY_BBOX, NOW


@pytest.mark.perf
def test_map_query_p95_with_5000_events(client):
    with get_engine().begin() as conn:
        conn.execute(
            text("""
            INSERT INTO venues (id, name, locality, location)
            SELECT gen_random_uuid(), 'Venue ' || i, 'Locality ' || (i % 20),
                   CAST(ST_SetSRID(ST_MakePoint(77.50 + random() * 0.25, 12.85 + random() * 0.25), 4326)
                        AS geography)
            FROM generate_series(1, 1500) AS i
        """)
        )
        conn.execute(
            text("""
            INSERT INTO events (id, title, category, starts_at, venue_id, trust_score, going_count, status)
            SELECT gen_random_uuid(), 'Event ' || i,
                   (ARRAY['Music','Food','Outdoors','Art','Meetups'])[1 + i % 5]::event_category,
                   :now + (random() * interval '20 days') - interval '2 hours',
                   (SELECT id FROM venues OFFSET (i % 1500) LIMIT 1),
                   random(), (random() * 300)::int,
                   (ARRAY['live','live','live','pending','ended'])[1 + i % 5]::event_status
            FROM generate_series(1, 5000) AS i
        """),
            {"now": NOW},
        )
        conn.execute(
            text("""
            INSERT INTO source_mentions (id, event_id, platform, extracted_json)
            SELECT gen_random_uuid(), id, 'instagram', '{}'::jsonb FROM events
        """)
        )
        conn.execute(text("ANALYZE"))
    timings = []
    cases = [
        {"bbox": CITY_BBOX, "when": "any"},
        {"bbox": CITY_BBOX, "when": "any", "near": "77.62,12.95"},
        {"bbox": "77.60,12.95,77.66,13.00", "when": "weekend", "category": ["Music", "Food"]},
        {"bbox": CITY_BBOX, "when": "tonight", "q": "event 1"},
    ]
    for i in range(60):
        params = cases[i % len(cases)]
        started = time.perf_counter()
        r = client.get("/v1/events", params=params)
        timings.append((time.perf_counter() - started) * 1000)
        assert r.status_code == 200
    p95 = statistics.quantiles(timings, n=20)[18]
    print(f"p95 {p95:.1f} ms over {len(timings)} requests")
    assert p95 < 300
