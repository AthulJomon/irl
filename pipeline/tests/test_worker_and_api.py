import json

import httpx
import pytest
from fastapi.testclient import TestClient
from irl_api import clock
from irl_api.auth import tokens
from irl_api.main import create_app
from irl_api.services import extractor as api_extractor
from irl_api.worker import celery_app
from sqlalchemy import text

from irl_pipeline import worker
from irl_pipeline.api_hook import LinkExtractor
from irl_pipeline.extract.rules import RulesExtractor

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:gig-1
SUMMARY:Indie night with The Lumens
DTSTART:20261226T200000
LOCATION:Lumen Room\\, Indiranagar
DESCRIPTION:Tickets Rs 500
URL:https://partner.example/gig-1
END:VEVENT
END:VCALENDAR
"""


@pytest.fixture
def eager(monkeypatch):
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    yield
    celery_app.conf.task_always_eager = False
    celery_app.conf.task_eager_propagates = False


def test_jobs_are_registered_with_retries_and_a_schedule():
    for name in (
        "irl.pipeline.collect",
        "irl.pipeline.extract",
        "irl.pipeline.place",
        "irl.pipeline.feedback",
        "irl.pipeline.schedule",
        "irl.lifecycle.run",
    ):
        assert name in celery_app.tasks
    assert worker.collect.max_retries == 3 and worker.collect.retry_backoff
    tasks = {v["task"] for v in celery_app.conf.beat_schedule.values()}
    assert {"irl.pipeline.schedule", "irl.pipeline.feedback", "irl.lifecycle.run"} <= tasks


def test_a_job_that_fails_for_good_lands_in_dead_letters(db):
    worker.extract.on_failure(RuntimeError("model down"), "tid", ("rp-1",), {}, None)
    row = db.execute(text("SELECT task, args, error FROM dead_letters")).one()
    assert row.task == "irl.pipeline.extract" and row.args == ["rp-1"] and "model down" in row.error


def test_one_feed_runs_through_every_stage(db, make, fake_geocoder, eager, monkeypatch):
    sid = make.source("listing", "partner", reputation=0.8, config={"feed_url": "https://partner.example/cal.ics"})
    import irl_pipeline.collectors.base as base

    real_client = httpx.Client
    monkeypatch.setattr(
        base.httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=ICS)), timeout=5),
    )
    out = worker.collect.delay(str(sid)).get()
    assert out == {"status": "ok", "new": 1}
    with __import__("irl_api.db", fromlist=["get_engine"]).get_engine().connect() as conn:
        ev = conn.execute(text("SELECT title, status::text AS status, price_inr FROM events")).one()
        rp = conn.execute(text("SELECT stage FROM raw_posts")).scalar()
    assert ev.title == "Indie night with The Lumens" and ev.status == "live" and ev.price_inr == 500
    assert rp == "placed"


def page(html: str):
    return httpx.MockTransport(lambda r: httpx.Response(200, text=html, headers={"content-type": "text/html"}))


def test_link_reader_uses_schema_org_event_data():
    html = """<script type="application/ld+json">{"@type": "Event", "name": "Jazz at Kiln",
      "startDate": "2026-12-27T20:00:00+05:30", "location": {"name": "Kiln & Co",
      "address": {"addressLocality": "Koramangala"}}, "offers": {"price": "450"}}</script>"""
    d = LinkExtractor(RulesExtractor(), transport=page(html)).extract_url("https://tickets.example/jazz")
    assert d.title == "Jazz at Kiln" and d.price_inr == 450 and d.confidence >= 0.9


def test_link_reader_falls_back_to_page_text():
    html = """<html><head><meta property="og:title" content="Open mic this Saturday at The Lumen Room">
      <meta property="og:description" content="Indiranagar, 8 PM, free entry"></head><body></body></html>"""
    d = LinkExtractor(RulesExtractor(), transport=page(html)).extract_url("https://example.com/p")
    assert d.is_event and d.venue_name == "The Lumen Room" and d.price_inr == 0


def test_link_reader_refuses_internal_addresses():
    assert LinkExtractor(RulesExtractor()).extract_url("http://127.0.0.1:8000/admin") is None
    assert LinkExtractor(RulesExtractor()).extract_url("file:///etc/passwd") is None


def test_drop_preview_in_the_api_uses_the_pipeline(make, fake_geocoder, monkeypatch):
    html = """<meta property="og:title" content="Indie night this Saturday at Lumen Room, Indiranagar, 8 PM">"""
    client = TestClient(create_app())  # the app installs the pipeline's link reader at start-up
    assert isinstance(api_extractor.get_extractor(), LinkExtractor)
    api_extractor.set_extractor(LinkExtractor(RulesExtractor(), transport=page(html)))
    uid = make.user()
    r = client.post(
        "/v1/drops/preview",
        json={"url": "https://example.com/gig"},
        headers={"Authorization": f"Bearer {tokens.issue(uid)}"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["draft"]["venue_name"] == "The Lumen Room" and body["draft"]["locality"] == "Indiranagar"
    assert body["draft"]["starts_at"].startswith("2026-12-26T20:00")
    assert json.dumps(body)  # serialisable
    assert clock.now().year == 2026
