from datetime import timedelta

import fakeredis
from sqlalchemy import text

from irl_api import cache, ids
from irl_api.config import get_settings
from irl_api.services import ranking

from .conftest import CITY_BBOX, INDIRANAGAR, KORAMANGALA, NOW


def titles(resp):
    return [e["title"] for e in resp.json()["events"]]


def test_list_shape_matches_contract(client, make):
    make.event(going=212, trust=0.86, mentions=[("instagram", None)] * 3)
    r = client.get("/v1/events", params={"bbox": CITY_BBOX})
    assert r.status_code == 200
    body = r.json()
    assert body["window"] == {"from": "2026-12-24T18:05:00+05:30", "to": "2026-12-25T04:00:00+05:30"}
    (e,) = body["events"]
    assert set(e) == {
        "id",
        "title",
        "category",
        "vibe",
        "starts_at",
        "ends_at",
        "location",
        "locality",
        "going_count",
        "trust_score",
        "rank",
        "source_summary",
    }  # no "me" when not signed in
    assert e["id"].startswith("evt_")
    assert e["starts_at"] == "2026-12-24T20:05:00+05:30"
    assert e["ends_at"] is None
    assert e["location"] == {"lng": INDIRANAGAR[0], "lat": INDIRANAGAR[1]}
    assert e["source_summary"] == "Found on Instagram · matched 3 posts"
    assert e["going_count"] == 212


def test_me_only_when_signed_in(client, make):
    eid = make.event()
    uid, auth = make.user()
    client.put(f"/v1/events/{eid}/signals/saved", headers=auth)
    (e,) = client.get("/v1/events", params={"bbox": CITY_BBOX}, headers=auth).json()["events"]
    assert e["me"] == {"going": False, "saved": True}


def test_only_live_events(client, make):
    for status in ("live", "pending", "ended", "flagged"):
        make.event(title=status, status=status)
    assert titles(client.get("/v1/events", params={"bbox": CITY_BBOX})) == ["live"]


def test_bbox_filters_and_edges(client, make):
    make.event(title="indiranagar", venue=make.venue(at=INDIRANAGAR))
    make.event(title="koramangala", venue=make.venue(name="Other", at=KORAMANGALA, locality="Koramangala"))
    box = f"{INDIRANAGAR[0] - 0.01},{INDIRANAGAR[1] - 0.01},{INDIRANAGAR[0] + 0.01},{INDIRANAGAR[1] + 0.01}"
    assert titles(client.get("/v1/events", params={"bbox": box})) == ["indiranagar"]
    edge = f"{INDIRANAGAR[0]},{INDIRANAGAR[1]},{INDIRANAGAR[0] + 0.01},{INDIRANAGAR[1] + 0.01}"
    assert titles(client.get("/v1/events", params={"bbox": edge})) == ["indiranagar"]


def test_bad_bbox_is_400(client):
    for bad in ("1,2,3", "a,b,c,d", "77.7,12.9,77.6,13.0"):
        r = client.get("/v1/events", params={"bbox": bad})
        assert r.status_code == 400
        assert r.json()["error"] == "bad_input"
    r = client.get("/v1/events")
    assert r.status_code == 400 and set(r.json()) == {"error", "message"}


def test_when_windows(client, make):
    make.event(title="tonight", starts_in_hours=3)
    make.event(title="after 4am", starts_in_hours=10)  # 4:05 AM Friday
    make.event(title="saturday", starts_in_hours=24 * 2)  # Saturday 6:05 PM
    make.event(title="in 3 weeks", starts_in_hours=24 * 21)
    make.event(title="in 6 weeks", starts_in_hours=24 * 42)
    make.event(title="started an hour ago", starts_in_hours=-1)
    make.event(title="over", starts_in_hours=-5)  # no end time: over 4 h after start
    make.event(title="long and on", starts_in_hours=-5, duration_hours=8)
    q = {"bbox": CITY_BBOX}
    assert set(titles(client.get("/v1/events", params=q))) == {"tonight", "started an hour ago", "long and on"}
    assert set(titles(client.get("/v1/events", params={**q, "when": "weekend"}))) == {"saturday"}
    assert set(titles(client.get("/v1/events", params={**q, "when": "any"}))) == {
        "tonight",
        "after 4am",
        "saturday",
        "in 3 weeks",
        "started an hour ago",
        "long and on",
    }
    assert client.get("/v1/events", params={**q, "when": "someday"}).status_code == 400


def test_category_and_text_filters(client, make):
    make.event(title="Gig", category="Music")
    make.event(title="Food walk", category="Food", venue=make.venue(name="Rameshwaram style"))
    make.event(title="Run", category="Outdoors")
    q = {"bbox": CITY_BBOX}
    assert set(titles(client.get("/v1/events", params={**q, "category": ["Music", "Food"]}))) == {"Gig", "Food walk"}
    assert titles(client.get("/v1/events", params={**q, "q": "walk"})) == ["Food walk"]
    assert titles(client.get("/v1/events", params={**q, "q": "rameshwaram"})) == ["Food walk"]
    assert titles(client.get("/v1/events", params={**q, "q": "100%"})) == []
    assert client.get("/v1/events", params={**q, "category": "Sports"}).status_code == 400


def test_sorted_by_rank_and_limit(client, make):
    make.event(title="low", trust=0.3, going=1, starts_in_hours=6)
    make.event(title="high", trust=0.95, going=200, starts_in_hours=0.5)
    make.event(title="mid", trust=0.7, going=30, starts_in_hours=2)
    r = client.get("/v1/events", params={"bbox": CITY_BBOX})
    assert titles(r) == ["high", "mid", "low"]
    ranks = [e["rank"] for e in r.json()["events"]]
    assert ranks == sorted(ranks, reverse=True)
    assert titles(client.get("/v1/events", params={"bbox": CITY_BBOX, "limit": 1})) == ["high"]
    assert client.get("/v1/events", params={"bbox": CITY_BBOX, "limit": 501}).status_code == 400


def test_sql_rank_matches_python(client, make):
    s = get_settings()
    make.event(trust=0.6, going=40, starts_in_hours=3)
    near = KORAMANGALA
    (e,) = client.get("/v1/events", params={"bbox": CITY_BBOX, "near": f"{near[0]},{near[1]}"}).json()["events"]
    d = client.get(f"/v1/events/{e['id']}", params={"near": f"{near[0]},{near[1]}"}).json()["distance_km"]
    expected = ranking.rank_python(s, 3, 40, 0.6, d)
    assert abs(e["rank"] - expected) < 0.002


def test_near_ranks_closer_first(client, make):
    make.event(title="indiranagar", venue=make.venue(at=INDIRANAGAR))
    make.event(title="koramangala", venue=make.venue(name="K", at=KORAMANGALA, locality="Koramangala"))
    r = client.get("/v1/events", params={"bbox": CITY_BBOX, "near": f"{KORAMANGALA[0]},{KORAMANGALA[1]}"})
    assert titles(r)[0] == "koramangala"


def test_tonight_cache(client, make, db):
    cache.set_client(fakeredis.FakeRedis())
    make.event(title="first")
    assert titles(client.get("/v1/events", params={"bbox": CITY_BBOX})) == ["first"]
    make.event(title="second")
    # served from cache for 60 seconds
    assert titles(client.get("/v1/events", params={"bbox": CITY_BBOX})) == ["first"]
    # other windows are never cached
    assert set(titles(client.get("/v1/events", params={"bbox": CITY_BBOX, "when": "any"}))) == {"first", "second"}
    # signed-in callers still get their own `me` on cached pins
    _, auth = make.user()
    (e,) = client.get("/v1/events", params={"bbox": CITY_BBOX}, headers=auth).json()["events"]
    assert e["me"] == {"going": False, "saved": False}
    # a smaller box inside the same tile is trimmed to the exact box
    far = "77.70,13.05,77.71,13.06"
    assert titles(client.get("/v1/events", params={"bbox": far})) == []


def test_detail(client, make):
    vid = make.venue()
    eid = make.event(
        venue=vid,
        price=300,
        going=212,
        mentions=[
            ("instagram", "https://instagram.com/p/a"),
            ("instagram", "https://instagram.com/p/b"),
            ("reddit", "https://reddit.com/r/bangalore/x"),
        ],
    )
    r = client.get(f"/v1/events/{eid}")
    assert r.status_code == 200
    d = r.json()
    assert d["price_inr"] == 300 and d["crowd"] == "Packed" and d["status"] == "live"
    assert "distance_km" not in d and "me" not in d
    assert d["venue"] == {
        "id": ids.encode("venue", vid),
        "name": "Toit-ish Taproom",
        "address": "100 Ft Rd",
        "locality": "Indiranagar",
        "verified_host": False,
    }
    assert d["sources"][0]["platform"] == "instagram" and d["sources"][0]["count"] == 2
    assert d["sources"][0]["summary"] == "2 Instagram posts"
    assert sorted(d["sources"][0]["urls"]) == ["https://instagram.com/p/a", "https://instagram.com/p/b"]
    assert d["sources"][1]["platform"] == "reddit"
    assert d["verification"] is None
    near = client.get(f"/v1/events/{eid}", params={"near": f"{KORAMANGALA[0]},{KORAMANGALA[1]}"}).json()
    assert 4.5 < near["distance_km"] < 5.5


def test_detail_price_free_and_unknown(client, make):
    assert client.get(f"/v1/events/{make.event(price=0)}").json()["price_inr"] == 0
    assert client.get(f"/v1/events/{make.event(price=None)}").json()["price_inr"] is None


def test_detail_hidden_unless_dropper(client, make):
    uid, auth = make.user()
    _, other = make.user("Other")
    pending = make.event(status="pending", dropped_by=uid)
    flagged = make.event(status="flagged", dropped_by=uid)
    for eid in (pending, flagged):
        assert client.get(f"/v1/events/{eid}").status_code == 404
        assert client.get(f"/v1/events/{eid}", headers=other).status_code == 404
        assert client.get(f"/v1/events/{eid}", headers=auth).status_code == 200
    assert client.get("/v1/events/evt_01JFZ6Q3J5Y2W9C1N7XKQ4T8RB").status_code == 404
    assert client.get("/v1/events/garbage").json() == {"error": "not_found", "message": "Event not found."}


def test_bad_token_is_401(client, make):
    eid = make.event()
    r = client.get(f"/v1/events/{eid}", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401 and r.json()["error"] == "invalid_token"


def test_no_location_stored(client, make, db):
    """The `near` point is only used inside the request."""
    make.event()
    client.get("/v1/events", params={"bbox": CITY_BBOX, "near": "77.61,12.95"})
    cols = db.execute(
        text(
            "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'public' "
            "AND table_name IN ('users','signals','flags') AND (column_name ILIKE '%lat%' OR column_name ILIKE "
            "'%lng%' OR column_name ILIKE '%location%')"
        )
    ).all()
    assert cols == []


def test_ended_by_time_drops_off(client, make):
    make.event(title="ends soon", starts_in_hours=-3.5)
    assert titles(client.get("/v1/events", params={"bbox": CITY_BBOX})) == ["ends soon"]
    from irl_api import clock

    clock.freeze(NOW + timedelta(minutes=31))
    assert titles(client.get("/v1/events", params={"bbox": CITY_BBOX})) == []
