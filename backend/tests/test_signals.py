from sqlalchemy import text

from irl_api import ids

from .conftest import CITY_BBOX


def going_count(db, eid):
    return db.execute(text("SELECT going_count FROM events WHERE id = :id"), {"id": ids.decode("event", eid)}).scalar()


def test_signals_need_sign_in(client, make):
    eid = make.event()
    r = client.put(f"/v1/events/{eid}/signals/going")
    assert r.status_code == 401 and r.json()["error"] == "not_signed_in"
    assert client.post(f"/v1/events/{eid}/flags", json={"reason": "unsafe"}).status_code == 401
    assert client.get("/v1/me/saved").status_code == 401


def test_going_is_idempotent_and_counted(client, make, db):
    eid = make.event()
    _, a = make.user("A")
    _, b = make.user("B")
    r = client.put(f"/v1/events/{eid}/signals/going", headers=a)
    assert r.status_code == 200
    assert r.json() == {"going_count": 1, "me": {"going": True, "saved": False, "confirmed": False, "flagged": False}}
    assert client.put(f"/v1/events/{eid}/signals/going", headers=a).json()["going_count"] == 1
    assert client.put(f"/v1/events/{eid}/signals/going", headers=b).json()["going_count"] == 2
    assert going_count(db, eid) == 2
    r = client.delete(f"/v1/events/{eid}/signals/going", headers=a)
    assert r.status_code == 200 and r.json()["going_count"] == 1 and r.json()["me"]["going"] is False
    assert client.delete(f"/v1/events/{eid}/signals/going", headers=a).json()["going_count"] == 1
    assert going_count(db, eid) == 1
    (e,) = client.get("/v1/events", params={"bbox": CITY_BBOX}, headers=b).json()["events"]
    assert e["going_count"] == 1 and e["me"]["going"] is True


def test_saved_does_not_touch_going(client, make):
    eid = make.event(going=0)
    _, a = make.user()
    r = client.put(f"/v1/events/{eid}/signals/saved", headers=a).json()
    assert r["going_count"] == 0 and r["me"]["saved"] is True


def test_unknown_signal_type_and_event(client, make):
    eid = make.event()
    _, a = make.user()
    assert client.put(f"/v1/events/{eid}/signals/love", headers=a).status_code == 400
    assert client.put("/v1/events/evt_01JFZ6Q3J5Y2W9C1N7XKQ4T8RB/signals/going", headers=a).status_code == 404


def test_signals_hidden_on_pending_for_others(client, make):
    dropper, d = make.user("Dropper")
    _, other = make.user("Other")
    eid = make.event(status="pending", dropped_by=dropper)
    assert client.put(f"/v1/events/{eid}/signals/going", headers=other).status_code == 404
    assert client.put(f"/v1/events/{eid}/signals/saved", headers=d).status_code == 200


def test_confirm_rules_and_go_live(client, make, db):
    dropper, d = make.user("Dropper")
    _, a = make.user("A")
    _, b = make.user("B")
    eid = make.event(status="pending", dropped_by=dropper, mentions=[("user", None)])
    r = client.put(f"/v1/events/{eid}/signals/confirm", headers=d)
    assert r.status_code == 409 and r.json()["error"] == "own_event"
    r = client.put(f"/v1/events/{eid}/signals/confirm", headers=a)
    assert r.status_code == 200 and r.json()["me"]["confirmed"] is True
    # a second confirm by the same user changes nothing
    client.put(f"/v1/events/{eid}/signals/confirm", headers=a)
    status = db.execute(text("SELECT status FROM events WHERE id = :id"), {"id": ids.decode("event", eid)}).scalar()
    assert status == "pending"
    assert client.delete(f"/v1/events/{eid}/signals/confirm", headers=a).json()["error"] == "confirm_permanent"
    client.put(f"/v1/events/{eid}/signals/confirm", headers=b)
    status = db.execute(text("SELECT status FROM events WHERE id = :id"), {"id": ids.decode("event", eid)}).scalar()
    assert status == "live"
    assert client.get("/v1/me", headers=d).json()["scout_points"] == 1
    # on the map now, and confirms only work on pending events
    assert client.get(f"/v1/events/{eid}").json()["source_summary"] == "Dropped by a local · confirmed by 2"
    _, c = make.user("C")
    assert client.put(f"/v1/events/{eid}/signals/confirm", headers=c).json()["error"] == "not_pending"


def test_flags(client, make, db):
    eid = make.event()
    users = [make.user(f"U{i}")[1] for i in range(3)]
    r = client.post(
        f"/v1/events/{eid}/flags", json={"reason": "not_happening", "note": "venue is shut"}, headers=users[0]
    )
    assert r.status_code == 201 and r.json() == {"event_id": eid, "reason": "not_happening"}
    r = client.post(f"/v1/events/{eid}/flags", json={"reason": "unsafe"}, headers=users[0])
    assert r.status_code == 409 and r.json()["error"] == "already_flagged"
    assert client.post(f"/v1/events/{eid}/flags", json={"reason": "bad"}, headers=users[1]).status_code == 400
    assert (
        client.post(
            f"/v1/events/{eid}/flags", json={"reason": "unsafe", "note": "x" * 281}, headers=users[1]
        ).status_code
        == 400
    )
    me = client.get(f"/v1/events/{eid}", headers=users[0]).json()["me"]
    assert me["flagged"] is True
    client.post(f"/v1/events/{eid}/flags", json={"reason": "wrong_details"}, headers=users[1])
    assert client.get(f"/v1/events/{eid}").status_code == 200
    client.post(f"/v1/events/{eid}/flags", json={"reason": "not_an_event"}, headers=users[2])
    # three flags take it down for review
    assert client.get(f"/v1/events/{eid}").status_code == 404
    assert client.get("/v1/events", params={"bbox": CITY_BBOX}).json()["events"] == []


def test_flag_daily_limit(client, make, monkeypatch):
    from irl_api.config import get_settings

    monkeypatch.setattr(get_settings(), "max_flags_per_day", 2)
    _, a = make.user()
    events = [make.event(title=str(i)) for i in range(3)]
    assert client.post(f"/v1/events/{events[0]}/flags", json={"reason": "unsafe"}, headers=a).status_code == 201
    assert client.post(f"/v1/events/{events[1]}/flags", json={"reason": "unsafe"}, headers=a).status_code == 201
    r = client.post(f"/v1/events/{events[2]}/flags", json={"reason": "unsafe"}, headers=a)
    assert r.status_code == 429 and r.json()["error"] == "rate_limited"


def test_saved_list(client, make):
    _, a = make.user()
    later = make.event(title="later", starts_in_hours=30)
    soon = make.event(title="soon", starts_in_hours=1)
    over = make.event(title="over", starts_in_hours=-6)
    not_saved = make.event(title="not saved")
    for eid in (later, soon):
        client.put(f"/v1/events/{eid}/signals/saved", headers=a)
    # save "over" while it was still visible (ended events stay viewable), then it drops off the list
    client.put(f"/v1/events/{over}/signals/saved", headers=a)
    r = client.get("/v1/me/saved", headers=a)
    assert r.status_code == 200
    assert [e["title"] for e in r.json()["events"]] == ["soon", "later"]
    assert all(e["me"]["saved"] for e in r.json()["events"])
    assert not_saved not in [e["id"] for e in r.json()["events"]]
