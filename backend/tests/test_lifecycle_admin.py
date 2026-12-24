import json
from datetime import timedelta
from pathlib import Path

from sqlalchemy import text

from irl_api import clock, ids, seed
from irl_api.services import lifecycle

from .conftest import NOW

ADMIN = {"X-Admin-Key": "test-admin"}


def status(db, eid):
    return db.execute(text("SELECT status FROM events WHERE id = :id"), {"id": ids.decode("event", eid)}).scalar()


def test_lifecycle_job(db, make):
    dropper, _ = make.user("Dropper")
    no_end = make.event(title="no end", starts_in_hours=-4.5)
    with_end = make.event(title="with end", starts_in_hours=-1, duration_hours=0.5)
    still_on = make.event(title="still on", starts_in_hours=-1, duration_hours=3)
    flagged = make.event(title="flagged")
    drop = make.event(title="drop", status="pending", dropped_by=dropper, mentions=[("user", None)])
    pipeline_pending = make.event(title="pipeline pending", status="pending")
    users = [make.user(f"U{i}")[0] for i in range(3)]
    for u in users:
        db.execute(
            text("INSERT INTO flags (user_id, event_id, reason) VALUES (:u, :e, 'unsafe')"),
            {"u": u, "e": ids.decode("event", flagged)},
        )
    for u in users[:2]:
        db.execute(
            text("INSERT INTO signals (user_id, event_id, type) VALUES (:u, :e, 'confirm')"),
            {"u": u, "e": ids.decode("event", drop)},
        )
    result = lifecycle.run_all(db)
    assert result == {"published": 1, "ended": 2, "flagged": 1}
    assert [status(db, e) for e in (no_end, with_end, still_on, flagged, drop, pipeline_pending)] == [
        "ended",
        "ended",
        "live",
        "flagged",
        "live",
        "pending",
    ]
    assert db.execute(text("SELECT scout_points FROM users WHERE id = :u"), {"u": dropper}).scalar() == 1
    # running again changes nothing
    assert lifecycle.run_all(db) == {"published": 0, "ended": 0, "flagged": 0}


def test_admin_needs_key(client):
    assert client.get("/v1/admin/events").status_code == 401
    assert client.get("/v1/admin/events", headers={"X-Admin-Key": "wrong"}).json()["error"] == "not_admin"


def test_admin_review_flow(client, make, db):
    dropper, auth = make.user("Dropper")
    drop = make.event(
        title="drop", status="pending", dropped_by=dropper, mentions=[("user", "https://instagram.com/p/z")]
    )
    other = make.event(title="other", status="pending", dropped_by=dropper)
    r = client.get("/v1/admin/events", headers=ADMIN)
    assert r.status_code == 200
    items = {e["title"]: e for e in r.json()["events"]}
    assert items["drop"]["source_urls"] == ["https://instagram.com/p/z"] and items["drop"]["dropped_by_user"]
    assert client.post(f"/v1/admin/events/{drop}/approve", headers=ADMIN).json() == {"event_id": drop, "status": "live"}
    assert client.post(f"/v1/admin/events/{drop}/approve", headers=ADMIN).status_code == 409
    assert client.get("/v1/me", headers=auth).json()["scout_points"] == 1
    assert client.post(f"/v1/admin/events/{other}/reject", headers=ADMIN).json()["status"] == "flagged"
    assert client.get(f"/v1/events/{other}").status_code == 404


def test_host_verify_publishes_drop(client, make):
    dropper, auth = make.user("Dropper")
    drop = make.event(status="pending", dropped_by=dropper)
    r = client.post(f"/v1/admin/events/{drop}/verify", json={"by": "venue"}, headers=ADMIN)
    assert r.json() == {"event_id": drop, "status": "live"}
    detail = client.get(f"/v1/events/{drop}").json()
    assert detail["verification"] == {"by": "venue", "at": "2026-12-24T18:05:00+05:30"}
    assert client.post(f"/v1/admin/events/{drop}/verify", json={"by": "mayor"}, headers=ADMIN).status_code == 400


def test_admin_page_served(client):
    r = client.get("/v1/admin")
    assert r.status_code == 200 and "irl" in r.text and "X-Admin-Key" in r.text


def test_seed_is_repeatable(db):
    data = json.loads((Path(__file__).parent.parent / "seed" / "phase0.sample.json").read_text())
    first = seed.load(db, data, demo=True)
    assert first == {"sources": 4, "venues": 5, "demo_events": 5}
    again = seed.load(db, data)
    assert again["sources"] == 0
    assert db.execute(text("SELECT count(*) FROM venues")).scalar() == 5
    localities = {r[0] for r in db.execute(text("SELECT locality FROM venues"))}
    assert localities == {"Indiranagar", "Koramangala", "HSR Layout", "Church Street", "Malleshwaram"}


def test_clock_frozen():
    assert clock.now() == NOW
    assert clock.now() + timedelta(0) == NOW
