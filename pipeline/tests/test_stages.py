import pytest
from irl_api.services.geocoder import Place
from sqlalchemy import text

from irl_pipeline.extract.models import ExtractResult
from irl_pipeline.extract.ocr import NoOcr
from irl_pipeline.extract.prompt import Image
from irl_pipeline.extract.rules import RulesExtractor
from irl_pipeline.extract.schema import parse_draft
from irl_pipeline.extract.stage import ExtractCallFailed, extract_post
from irl_pipeline.stages import place_and_merge

from .conftest import INDIRANAGAR, draft_json


class Scripted:
    """An extractor that returns a fixed draft (or failure) and records what it was given."""

    name = "scripted"

    def __init__(self, draft=None, valid=True, transient=False, reads_images=False):
        self.result = ExtractResult(
            parse_draft(draft) if draft else None,
            valid,
            valid,
            transient=transient,
            error=None if valid else "bad reply",
        )
        self.reads_images = reads_images
        self.inputs = []

    def extract(self, post):
        self.inputs.append(post)
        return self.result


class FakeOcr:
    name = "fake"

    def read(self, image):
        return "SAT 26 DEC 8 PM"


def stage_of(db, rid):
    return db.execute(text("SELECT stage, confidence, draft FROM raw_posts WHERE id = :id"), {"id": rid}).one()


def test_extract_writes_a_draft(db, make):
    rid = make.raw_post(make.source(), "Live gig this Saturday at The Lumen Room, Indiranagar. 8 PM. ₹500")
    assert extract_post(db, rid, RulesExtractor(), NoOcr()) == "extracted"
    row = stage_of(db, rid)
    assert row.draft["venue_name"] == "The Lumen Room" and row.draft["extractor"] == "rules"
    assert row.confidence >= 0.6


def test_not_events_and_past_starts_and_failures(db, make):
    src = make.source()
    a = make.raw_post(src, "Anyone know good brunch spots?")
    assert extract_post(db, a, RulesExtractor(), NoOcr()) == "not_event"
    b = make.raw_post(src, "x")
    assert extract_post(db, b, Scripted(draft_json(starts_in_hours=-3)), NoOcr()) == "not_event"
    c = make.raw_post(src, "x")
    assert extract_post(db, c, Scripted(valid=False), NoOcr()) == "failed"
    assert stage_of(db, c).draft is None
    d = make.raw_post(src, "x")
    with pytest.raises(ExtractCallFailed):
        extract_post(db, d, Scripted(transient=True), NoOcr())


def test_poster_text_or_poster_images_reach_the_model(db, make):
    src = make.source()
    rid = make.raw_post(src, "Big night!", images=["https://cdn.example/p.png"])
    loader_calls = []

    def loader(urls):
        loader_calls.append(urls)
        return [Image(b"img", "image/png")]

    ex = Scripted(draft_json())
    extract_post(db, rid, ex, FakeOcr(), image_loader=loader)
    assert ex.inputs[0].poster_text == "SAT 26 DEC 8 PM" and ex.inputs[0].images == []
    assert stage_of(db, rid).draft["poster_text"] == "SAT 26 DEC 8 PM"

    rid2 = make.raw_post(src, "Big night!", images=["https://cdn.example/p.png"])
    ex2 = Scripted(draft_json(), reads_images=True)
    extract_post(db, rid2, ex2, None, image_loader=loader)  # ocr None: the model reads the poster itself
    assert ex2.inputs[0].images[0].data == b"img" and ex2.inputs[0].poster_text is None

    rid3 = make.raw_post(src, "Big night!", images=["https://cdn.example/p.png"])
    loader_calls.clear()
    extract_post(db, rid3, Scripted(draft_json(), reads_images=True), NoOcr(), image_loader=loader)
    assert loader_calls == []  # caption-only setting does not download posters


def extracted(make, src, **kw):
    url = kw.pop("url", None)
    return make.raw_post(src, "post text", url=url, stage="extracted", draft=draft_json(**kw))


def test_place_and_merge_makes_one_event_from_three_posts(db, make, fake_geocoder):
    ig = make.source("instagram", "lumenroom", reputation=0.5)
    rd = make.source("reddit", "r/bangalore", reputation=0.5, is_partner=False)
    ls = make.source("listing", "tickets", reputation=0.5)
    a = place_and_merge(db, extracted(make, ig, url="https://www.instagram.com/p/a/?igsh=xyz"))
    assert a["created"] and a["stage"] == "placed" and not a["published"]
    b = place_and_merge(db, extracted(make, rd, title="The Lumens: indie night", starts_in_hours=26.5))
    c = place_and_merge(db, extracted(make, ls, title="Indie Night with The Lumens!", venue="The Lumen Room"))
    assert b["event_id"] == a["event_id"] == c["event_id"] and not b["created"] and not c["created"]
    assert db.execute(text("SELECT count(*) FROM events")).scalar() == 1
    assert db.execute(text("SELECT count(*) FROM source_mentions")).scalar() == 3
    # Three distinct sources at 0.5 reach 0.7 and go live
    status = db.execute(
        text("SELECT status::text, trust_score FROM events WHERE id = :id"), {"id": a["event_id"]}
    ).one()
    assert fake_geocoder.calls == ["Lumen Room, Indiranagar, Bengaluru"]  # later posts reuse the known venue
    url = db.execute(text("SELECT url FROM source_mentions WHERE raw_post_id IS NOT NULL AND url IS NOT NULL")).scalar()
    assert url == "https://instagram.com/p/a"
    assert not b["published"] and c["published"]
    assert status.status == "live" and status.trust_score >= 0.69


def test_same_title_merges_but_other_events_do_not(db, make, fake_geocoder):
    src = make.source(reputation=0.4)
    first = place_and_merge(db, extracted(make, src))
    same = place_and_merge(db, extracted(make, make.source("reddit", "r/b"), starts_in_hours=26.25))
    later = place_and_merge(db, extracted(make, src, starts_in_hours=28.5))  # 2.5 h later
    other = place_and_merge(db, extracted(make, src, title="Pottery for beginners"))
    elsewhere = place_and_merge(db, extracted(make, src, venue="Kiln & Co", locality="Koramangala"))
    assert same["event_id"] == first["event_id"]
    assert len({first["event_id"], later["event_id"], other["event_id"], elsewhere["event_id"]}) == 4


def test_unplaceable_posts_wait_for_review(db, make, fake_geocoder):
    src = make.source()
    assert place_and_merge(db, extracted(make, src, venue="Nowhere Known"))["stage"] == "unplaced"
    assert place_and_merge(db, extracted(make, src, venue="Mysuru Palace"))["stage"] == "unplaced"
    assert place_and_merge(db, extracted(make, src, venue=None))["stage"] == "unplaced"
    assert db.execute(text("SELECT count(*) FROM venues")).scalar() == 0


def test_a_venue_within_150_m_with_a_similar_name_is_reused(db, make, fake_geocoder):
    from irl_api.services import geocoder

    src = make.source()
    place_and_merge(db, extracted(make, src))
    lng, lat = INDIRANAGAR
    geocoder.set_geocoder(
        type(fake_geocoder)({"Lumen": Place("gp2", "Lumen Room Bar", None, "Indiranagar", lng + 0.0005, lat)})
    )
    place_and_merge(db, extracted(make, src, title="Quiz night", venue="Lumen", locality=None))
    assert db.execute(text("SELECT count(*) FROM venues")).scalar() == 1


def test_low_confidence_stays_pending_even_with_high_trust(db, make, fake_geocoder):
    src = make.source(reputation=0.9)
    out = place_and_merge(db, extracted(make, src, confidence=0.4))
    assert out["trust"] >= 0.7 and not out["published"]
    out = place_and_merge(
        db, extracted(make, src, title="Indie night with The Lumens", confidence=0.8, starts_in_hours=26.1)
    )
    assert out["published"]


def test_stages_can_be_rerun(db, make, fake_geocoder):
    src = make.source()
    rid = make.raw_post(src, "Live gig this Saturday at The Lumen Room, Indiranagar. 8 PM")
    extract_post(db, rid, RulesExtractor(), NoOcr())
    extract_post(db, rid, RulesExtractor(), NoOcr())  # re-running extract is fine before placing
    first = place_and_merge(db, rid)
    assert place_and_merge(db, rid) == {"stage": "placed"}  # already placed: nothing doubles
    assert extract_post(db, rid, RulesExtractor(), NoOcr()) == "placed"
    assert db.execute(text("SELECT count(*) FROM source_mentions")).scalar() == 1
    assert first["event_id"]
