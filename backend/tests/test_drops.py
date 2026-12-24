import time
from datetime import timedelta

from sqlalchemy import text

from irl_api import ids
from irl_api.config import get_settings
from irl_api.services import extractor, geocoder
from irl_api.services.extractor import ExtractedDraft
from irl_api.services.geocoder import Place

from .conftest import INDIRANAGAR, NOW


def drop_body(**over):
    body = {
        "title": "Rooftop jazz",
        "category": "Music",
        "starts_at": (NOW + timedelta(hours=3)).isoformat(),
        "venue": {
            "name": "Sky Deck",
            "location": {"lng": INDIRANAGAR[0], "lat": INDIRANAGAR[1]},
            "locality": "Indiranagar",
        },
    }
    body.update(over)
    return body


def test_drop_needs_sign_in(client):
    assert client.post("/v1/drops", json=drop_body()).status_code == 401
    assert client.post("/v1/drops/preview", json={"url": "https://instagram.com/p/x"}).status_code == 401


def test_drop_creates_pending_event(client, make, db):
    uid, auth = make.user()
    r = client.post("/v1/drops", json=drop_body(price_inr=0), headers=auth)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "pending" and body["event_id"].startswith("evt_")
    row = db.execute(
        text("SELECT status, dropped_by, price_inr FROM events WHERE id = :id"),
        {"id": ids.decode("event", body["event_id"])},
    ).one()
    assert (row.status, row.dropped_by, row.price_inr) == ("pending", uid, 0)
    m = db.execute(
        text("SELECT platform FROM source_mentions WHERE event_id = :id"), {"id": ids.decode("event", body["event_id"])}
    ).scalar()
    assert m == "user"
    # hidden from others, visible to the dropper
    assert client.get(f"/v1/events/{body['event_id']}").status_code == 404
    assert client.get(f"/v1/events/{body['event_id']}", headers=auth).json()["status"] == "pending"


def test_drop_reuses_known_venue(client, make, db):
    vid = make.venue(name="Sky Deck", at=INDIRANAGAR)
    _, auth = make.user()
    near = {
        "name": "Sky Deck ",
        "location": {"lng": INDIRANAGAR[0] + 0.0005, "lat": INDIRANAGAR[1]},
        "locality": "Indiranagar",
    }
    client.post("/v1/drops", json=drop_body(venue=near), headers=auth)
    client.post(
        "/v1/drops", json=drop_body(venue=None, venue_id=ids.encode("venue", vid), title="Another"), headers=auth
    )
    assert db.execute(text("SELECT count(*) FROM venues")).scalar() == 1


def test_drop_validation(client, make):
    _, auth = make.user()
    cases = [
        drop_body(starts_at=(NOW - timedelta(hours=1)).isoformat()),
        drop_body(starts_at=(NOW + timedelta(days=61)).isoformat()),
        drop_body(ends_at=(NOW + timedelta(hours=1)).isoformat()),
        drop_body(starts_at="2026-12-24T22:00:00"),
        drop_body(category="Sports"),
        drop_body(title=""),
        drop_body(venue=None),
        drop_body(venue=None, venue_id="ven_01JFZ6Q3J5Y2W9C1N7XKQ4T8RB"),
        drop_body(venue={"name": "Far", "location": {"lng": 72.8, "lat": 19.0}, "locality": "Bandra"}),
        drop_body(price_inr=-1),
        drop_body(source_url="ftp://example.com/x"),
    ]
    for body in cases:
        r = client.post("/v1/drops", json=body, headers=auth)
        assert r.status_code == 400, (body, r.json())
        assert set(r.json()) == {"error", "message"}
    ok = drop_body(starts_at=(NOW + timedelta(days=59)).isoformat())
    assert client.post("/v1/drops", json=ok, headers=auth).status_code == 201


def test_same_link_twice_links_to_first_event(client, make, db):
    _, a = make.user("A")
    _, b = make.user("B")
    first = client.post(
        "/v1/drops", json=drop_body(source_url="https://www.instagram.com/p/abc/?igsh=xyz"), headers=a
    ).json()
    second = client.post("/v1/drops", json=drop_body(source_url="https://instagram.com/p/abc"), headers=b)
    assert second.status_code == 200
    assert second.json() == {"event_id": first["event_id"], "status": "pending"}
    assert db.execute(text("SELECT count(*) FROM events")).scalar() == 1
    p = client.post("/v1/drops/preview", json={"url": "https://instagram.com/p/abc/"}, headers=b).json()
    assert p["existing_event_id"] == first["event_id"]
    assert p["draft"]["title"] == "Rooftop jazz" and p["confidence"] == 1.0


def test_preview_without_extractor_is_could_not_read(client, make):
    _, auth = make.user()
    r = client.post("/v1/drops/preview", json={"url": "https://instagram.com/p/new"}, headers=auth)
    assert r.status_code == 422 and r.json()["error"] == "could_not_read"
    assert client.post("/v1/drops/preview", json={"url": "not a link"}, headers=auth).status_code == 400


class FakeExtractor:
    def __init__(self, draft=None, delay=0.0):
        self.draft = draft
        self.delay = delay

    def extract_url(self, url):
        time.sleep(self.delay)
        return self.draft


def test_preview_with_extractor_and_geocoder(client, make):
    _, auth = make.user()
    extractor.set_extractor(
        FakeExtractor(
            ExtractedDraft(
                is_event=True,
                title="Open mic",
                category="Art",
                starts_at=NOW + timedelta(hours=2),
                venue_name="The Humming Tree",
                locality="Indiranagar",
                price_inr=200,
                confidence=0.82,
            )
        )
    )
    geocoder.set_geocoder(
        type(
            "G",
            (),
            {
                "search": lambda self, q, near=None, limit=10: [
                    Place("g1", "The Humming Tree", "12th Main", "Indiranagar", 77.64, 12.97)
                ]
            },
        )()
    )
    r = client.post("/v1/drops/preview", json={"url": "https://instagram.com/p/new"}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["existing_event_id"] is None and body["confidence"] == 0.82
    assert body["draft"] == {
        "title": "Open mic",
        "category": "Art",
        "starts_at": "2026-12-24T20:05:00+05:30",
        "ends_at": None,
        "venue_name": "The Humming Tree",
        "locality": "Indiranagar",
        "location": {"lng": 77.64, "lat": 12.97},
        "price_inr": 200,
    }


def test_preview_not_an_event_and_timeout(client, make, monkeypatch):
    _, auth = make.user()
    extractor.set_extractor(FakeExtractor(ExtractedDraft(is_event=False)))
    assert client.post("/v1/drops/preview", json={"url": "https://x.com/a/1"}, headers=auth).status_code == 422
    monkeypatch.setattr(get_settings(), "preview_timeout_seconds", 0.2)
    extractor.set_extractor(FakeExtractor(ExtractedDraft(is_event=True, title="slow"), delay=1.0))
    started = time.monotonic()
    r = client.post("/v1/drops/preview", json={"url": "https://x.com/a/2"}, headers=auth)
    assert r.status_code == 422 and r.json()["error"] == "could_not_read"
    assert time.monotonic() - started < 0.9


def test_drop_daily_limit(client, make, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_drops_per_day", 1)
    _, auth = make.user()
    assert client.post("/v1/drops", json=drop_body(), headers=auth).status_code == 201
    assert client.post("/v1/drops", json=drop_body(title="again"), headers=auth).status_code == 429
