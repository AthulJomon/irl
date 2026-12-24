import json

import httpx
import pytest
from sqlalchemy import text

from irl_pipeline.collectors import collect_source, due_sources
from irl_pipeline.collectors.listings import jsonld_events, jsonld_to_fields, parse_ics
from irl_pipeline.config import get_pipeline_settings

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:evt-1@partner
SUMMARY:Sunday sunrise run\\, Cubbon Park
DTSTART:20261227T060000
DTEND:20261227T073000
LOCATION:Cubbon Park
DESCRIPTION:Easy 5K. Free.
 All paces welcome.
URL:https://partner.example/events/1
END:VEVENT
END:VCALENDAR
"""

PAGE = """<html><head><script type="application/ld+json">
{"@context": "https://schema.org", "@graph": [{"@type": "MusicEvent", "name": "Jazz at Kiln",
 "startDate": "2026-12-27T20:00:00+05:30", "location": {"@type": "Place", "name": "Kiln & Co",
 "address": {"addressLocality": "Koramangala"}}, "offers": [{"price": "600"}, {"price": "450"}],
 "url": "https://partner.example/jazz", "image": ["https://cdn.example/jazz.png"]}]}
</script></head></html>"""


@pytest.fixture
def settings(monkeypatch):
    s = get_pipeline_settings()
    monkeypatch.setattr(s, "reddit_client_id", "id")
    monkeypatch.setattr(s, "reddit_client_secret", "secret")
    return s


def test_ics_and_jsonld_parsing():
    ev = parse_ics(ICS)[0]
    assert ev["SUMMARY"] == "Sunday sunrise run, Cubbon Park"
    assert "All paces welcome" in ev["DESCRIPTION"]
    f = jsonld_to_fields(jsonld_events(PAGE)[0])
    assert f["title"] == "Jazz at Kiln" and f["price"] == 450 and f["locality"] == "Koramangala"
    assert f["image"] == "https://cdn.example/jazz.png"


def test_listing_feed_collects_once_and_skips_duplicates(db, make):
    sid = make.source("listing", "partner-cal", config={"feed_url": "https://partner.example/cal.ics"})
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=ICS))
    out = collect_source(db, sid, transport=transport)
    assert out["status"] == "ok" and len(out["new"]) == 1
    raw = db.execute(text("SELECT raw_text, url, stage FROM raw_posts")).one()
    assert "When: Sunday 27 Dec 2026, 6:00 AM" in raw.raw_text and raw.stage == "collected"
    again = collect_source(db, sid, transport=transport)
    assert again["new"] == [] and again["seen"] == 1


def test_jsonld_and_json_feeds(db, make):
    sid = make.source("listing", "partner-page", config={"feed_url": "https://p.example/e", "format": "jsonld"})
    out = collect_source(db, sid, transport=httpx.MockTransport(lambda r: httpx.Response(200, text=PAGE)))
    assert len(out["new"]) == 1
    feed = [
        {
            "id": "a1",
            "title": "Pottery basics",
            "starts_at": "2026-12-28T11:00:00+05:30",
            "venue": "Kiln & Co",
            "locality": "Koramangala",
            "price_inr": 1200,
        }
    ]
    sid2 = make.source("listing", "partner-json", config={"feed_url": "https://p.example/j", "format": "json"})
    out = collect_source(db, sid2, transport=httpx.MockTransport(lambda r: httpx.Response(200, json=feed)))
    text_ = db.execute(text("SELECT raw_text FROM raw_posts WHERE id = :id"), {"id": out["new"][0]}).scalar()
    assert "Tickets from Rs 1200" in text_


def test_reddit_uses_oauth_and_the_official_api(db, make, settings):
    seen = []

    def handler(req: httpx.Request):
        seen.append(str(req.url))
        if req.url.host == "www.reddit.com":
            assert req.headers["authorization"].startswith("Basic ")
            return httpx.Response(200, json={"access_token": "tok"})
        assert req.url.host == "oauth.reddit.com" and req.headers["authorization"] == "bearer tok"
        assert "User-Agent" in req.headers or "user-agent" in req.headers
        return httpx.Response(
            200,
            json={
                "data": {
                    "children": [
                        {
                            "data": {
                                "name": "t3_abc",
                                "id": "abc",
                                "title": "Open mic tonight at Lumen Room",
                                "selftext": "8 PM, free",
                                "permalink": "/r/bangalore/comments/abc/x/",
                                "created_utc": 1798106400,
                                "post_hint": "image",
                                "url": "https://i.redd.it/poster.png",
                            }
                        }
                    ]
                }
            },
        )

    sid = make.source("reddit", "r/bangalore", is_partner=False)
    out = collect_source(db, sid, transport=httpx.MockTransport(handler))
    assert out["status"] == "ok" and len(out["new"]) == 1
    row = db.execute(text("SELECT external_id, url, image_urls FROM raw_posts")).one()
    assert row.external_id == "t3_abc" and row.image_urls == ["https://i.redd.it/poster.png"]
    assert row.url == "https://www.reddit.com/r/bangalore/comments/abc/x/"
    assert seen[1].startswith("https://oauth.reddit.com/r/bangalore/new")


def test_instagram_reads_only_partner_accounts_with_a_token_from_env(db, make, monkeypatch):
    sid = make.source("instagram", "lumenroom", config={"ig_user_id": "1784", "token_env": "IG_TOKEN_LUMEN"})
    assert collect_source(db, sid)["status"] == "not_configured"
    monkeypatch.setenv("IG_TOKEN_LUMEN", "secret-token")

    def handler(req: httpx.Request):
        assert req.url.path.endswith("/1784/media") and req.url.params["access_token"] == "secret-token"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "m1",
                        "caption": "Gig Saturday 8 PM",
                        "media_type": "CAROUSEL_ALBUM",
                        "permalink": "https://www.instagram.com/p/m1/",
                        "timestamp": "2026-12-24T10:00:00+0000",
                        "children": {"data": [{"media_type": "IMAGE", "media_url": "https://cdn.example/1.jpg"}]},
                    }
                ]
            },
        )

    out = collect_source(db, sid, transport=httpx.MockTransport(handler))
    assert len(out["new"]) == 1
    assert db.execute(text("SELECT image_urls FROM raw_posts")).scalar() == ["https://cdn.example/1.jpg"]


def test_x_is_off_without_a_token(db, make):
    sid = make.source("x", "@somevenue", config={"user_id": "1"})
    assert collect_source(db, sid)["status"] == "not_configured"


def test_three_failures_pause_the_source_for_a_day(db, make):
    sid = make.source("listing", "flaky", config={"feed_url": "https://p.example/cal.ics"})
    calls, sleeps = [], []

    def handler(req):
        calls.append(1)
        return httpx.Response(503)

    out = collect_source(db, sid, transport=httpx.MockTransport(handler), sleep=sleeps.append)
    assert out["status"] == "unhealthy" and len(calls) == 3 and sleeps == [1, 2]
    src = db.execute(text("SELECT failures, unhealthy_until, last_error FROM sources")).one()
    assert src.failures == 1 and src.unhealthy_until is not None and "503" in src.last_error
    assert collect_source(db, sid)["status"] == "paused"
    assert sid not in due_sources(db)


def test_due_sources_follow_the_schedule(db, make):
    partner = make.source("listing", "p", is_partner=True, config={"feed_url": "https://p.example/a"})
    other = make.source("reddit", "r/bangalore", is_partner=False)
    make.source("reddit", "r/off", is_partner=False, active=False)
    assert set(due_sources(db)) == {partner, other}
    db.execute(text("UPDATE sources SET last_collected_at = :t"), {"t": "2026-12-24T17:20:00+05:30"})
    assert due_sources(db) == [partner]  # 45 min since: partner (30) is due, the rest (120) is not


def test_collector_never_stores_tokens(db, make):
    from irl_pipeline.sources import upsert_source

    with pytest.raises(ValueError):
        upsert_source(db, {"platform": "instagram", "handle": "x", "config": {"access_token": "abc"}})
    sid = upsert_source(db, {"platform": "instagram", "handle": "x", "config": {"token_env": "IG_X"}})
    cfg = db.execute(text("SELECT config FROM sources WHERE id = :id"), {"id": sid}).scalar()
    assert json.dumps(cfg) == '{"token_env": "IG_X"}'
