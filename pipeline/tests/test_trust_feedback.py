from irl_api.services import lifecycle
from sqlalchemy import text

from irl_pipeline import feedback, trust
from irl_pipeline.stages import place_and_merge

from .conftest import draft_json


def placed_event(db, make, reputation=0.5, **kw):
    src = make.source("instagram", kw.pop("handle", "lumenroom"), reputation=reputation)
    rid = make.raw_post(src, "post", stage="extracted", draft=draft_json(**kw))
    return place_and_merge(db, rid)["event_id"], src


def signal(db, user, event_id, type_="confirm"):
    db.execute(
        text("INSERT INTO signals (user_id, event_id, type) VALUES (:u, :e, CAST(:t AS signal_type))"),
        {"u": user, "e": event_id, "t": type_},
    )


def status(db, eid):
    return db.execute(text("SELECT status::text AS s, trust_score AS t FROM events WHERE id = :id"), {"id": eid}).one()


def rep(db, sid):
    return db.execute(text("SELECT reputation FROM sources WHERE id = :id"), {"id": sid}).scalar()


def test_a_partner_with_good_reputation_publishes_alone(db, make, fake_geocoder):
    eid, _ = placed_event(db, make, reputation=0.8)
    assert status(db, eid).s == "live"


def test_score_parts(db, make, fake_geocoder):
    eid, _ = placed_event(db, make, reputation=0.4)
    assert abs(trust.compute(db, eid) - 0.4) < 1e-6
    for name in ("a", "b"):
        signal(db, make.user(name), eid)
    assert abs(trust.compute(db, eid) - 0.6) < 1e-6
    db.execute(
        text("INSERT INTO flags (user_id, event_id, reason) VALUES (:u, :e, 'wrong_time')"),
        {"u": make.user("c"), "e": eid},
    )
    assert abs(trust.compute(db, eid) - 0.45) < 1e-6
    db.execute(text("UPDATE events SET verified_by = 'host' WHERE id = :id"), {"id": eid})
    assert abs(trust.compute(db, eid) - 0.85) < 1e-6


def test_confirms_through_the_api_hook_publish_at_once(db, make, fake_geocoder):
    lifecycle.add_hook(trust.on_signal)
    eid, _ = placed_event(db, make, reputation=0.5)
    assert status(db, eid).s == "pending"
    signal(db, make.user("a"), eid)
    lifecycle.after_signal(db, eid, "confirm")
    assert status(db, eid).s == "pending"
    signal(db, make.user("b"), eid)
    lifecycle.after_signal(db, eid, "confirm")
    assert status(db, eid).s == "live"


def test_user_drops_are_scored_but_not_published_by_trust(db, make):
    from irl_api import ids

    uid = make.user()
    vid = ids.new_uuid()
    eid = ids.new_uuid()
    db.execute(
        text("""INSERT INTO venues (id, name, locality, location) VALUES
                       (:v, 'Spot', 'Jayanagar', CAST(ST_SetSRID(ST_MakePoint(77.58, 12.93), 4326) AS geography))"""),
        {"v": vid},
    )
    db.execute(
        text("""INSERT INTO events (id, title, category, starts_at, venue_id, status, dropped_by)
                       VALUES (:e, 'Drop', 'Food', now() + interval '1 day', :v, 'pending', :u)"""),
        {"e": eid, "v": vid, "u": uid},
    )
    db.execute(text("UPDATE events SET verified_by = 'host' WHERE id = :e"), {"e": eid})
    score, published = trust.recompute(db, eid)
    assert score >= 0.7 and not published and status(db, eid).s == "pending"


def test_feedback_raises_on_confirm_and_lowers_on_upheld_flag_in_one_run(db, make, fake_geocoder):
    good, good_src = placed_event(db, make, handle="good")
    bad, bad_src = placed_event(
        db, make, handle="bad", title="Pottery night", venue="Kiln & Co", locality="Koramangala"
    )
    signal(db, make.user("a"), good, "confirm")
    signal(db, make.user("b"), good, "going")
    db.execute(
        text("UPDATE events SET status = 'flagged', updated_at = :t WHERE id = :id"),
        {"id": bad, "t": "2026-12-24T18:00:00+05:30"},
    )
    out = feedback.run(db)
    assert out["confirm"] == 1 and out["going"] == 1 and out["flag_upheld"] == 1
    assert abs(rep(db, good_src) - 0.53) < 1e-6 and abs(rep(db, bad_src) - 0.40) < 1e-6
    # Running again changes nothing
    again = feedback.run(db)
    assert again["confirm"] == again["going"] == again["flag_upheld"] == 0
    assert abs(rep(db, good_src) - 0.53) < 1e-6
    # An admin puts the flagged event back: the penalty is given back once
    db.execute(text("UPDATE events SET status = 'live' WHERE id = :id"), {"id": bad})
    assert feedback.run(db)["flag_overturned"] == 1
    assert abs(rep(db, bad_src) - 0.50) < 1e-6
    assert feedback.run(db)["flag_overturned"] == 0


def test_ended_events_without_flags_count_as_accurate(db, make, fake_geocoder):
    eid, src = placed_event(db, make)
    db.execute(
        text("UPDATE events SET status = 'ended', updated_at = :t WHERE id = :id"),
        {"id": eid, "t": "2026-12-24T18:00:00+05:30"},
    )
    assert feedback.run(db)["accurate"] == 1
    assert abs(rep(db, src) - 0.53) < 1e-6


def test_reputation_stays_in_bounds(db, make, fake_geocoder):
    eid, src = placed_event(db, make, reputation=0.94)
    for i in range(3):
        signal(db, make.user(str(i)), eid)
    feedback.run(db)
    assert rep(db, src) <= 0.95 + 1e-6
