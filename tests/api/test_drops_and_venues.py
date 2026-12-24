"""Screen 3, drop an event: POST /v1/drops/preview, POST /v1/drops and GET /v1/venues/search
(spec B7, B8, T3; Screen 3 AC1 to AC8).

The link reader (Pipeline task P3) and Google Places are outside services, so these tests plug
in stand-ins through the backend's own interfaces. The Google Places stand-in answers at the
HTTP level, so the backend's real Places client and its Bengaluru filter are what get tested.
"""

import time
from datetime import timedelta

import httpx
import pytest

from irl_api.config import get_settings
from irl_api.services import extractor, geocoder
from irl_api.services.extractor import ExtractedDraft

from .conftest import CITY_BBOX, NOW, at, events_in

ISO = "%Y-%m-%dT%H:%M:%S%z"


def iso(dt):
    return dt.isoformat()


def a_drop(**over):
    body = {
        "title": "Rooftop poetry night",
        "category": "Art",
        "starts_at": iso(NOW + timedelta(hours=3)),
        "venue": {
            "name": "Rooftop at 12th Main",
            "location": {"lng": 77.6410, "lat": 12.9719},
            "locality": "Indiranagar",
        },
    }
    body.update(over)
    return body


def drop(api, user, **over):
    return api.post("/v1/drops", json=a_drop(**over), headers=user.headers)


class FakeReader:
    """Stands in for the Pipeline agent's link reader."""

    def __init__(self, draft=None, delay=0.0, boom=False):
        self.draft, self.delay, self.boom = draft, delay, boom

    def extract_url(self, url):
        time.sleep(self.delay)
        if self.boom:
            raise RuntimeError("model unavailable")
        return self.draft


GIG = ExtractedDraft(
    is_event=True,
    title="Sufi night at the courtyard",
    category="Music",
    starts_at=NOW + timedelta(hours=2),
    ends_at=None,
    venue_name="Courtyard Cafe",
    locality="Koramangala",
    price_inr=0,
    confidence=0.82,
)


def places_api(places, seen=None):
    """A Google Places (New) Text Search stand-in."""

    def handler(request: httpx.Request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(200, json={"places": places})

    return geocoder.GooglePlacesGeocoder("test-places-key", 4.0, transport=httpx.MockTransport(handler))


def place(name, lng, lat, pid="p1", locality="Koramangala"):
    return {
        "id": pid,
        "displayName": {"text": name},
        "formattedAddress": f"{name}, Bengaluru",
        "location": {"longitude": lng, "latitude": lat},
        "addressComponents": [{"longText": locality, "types": ["sublocality_level_1"]}],
    }


class TestPreview:
    """Screen 3 AC1 and AC7."""

    def test_a_link_comes_back_as_a_draft(self, api, seed):
        extractor.set_extractor(FakeReader(GIG))
        geocoder.set_geocoder(places_api([place("Courtyard Cafe", 77.6271, 12.9343)]))
        r = api.post("/v1/drops/preview", json={"url": "https://instagram.com/p/sufi"}, headers=seed.user().headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["draft"]["title"] == "Sufi night at the courtyard"
        assert body["draft"]["category"] == "Music"
        assert body["draft"]["locality"] == "Koramangala"
        assert body["draft"]["location"] == {"lng": 77.6271, "lat": 12.9343}
        assert body["existing_event_id"] is None
        assert 0 <= body["confidence"] <= 1

    def test_a_link_already_on_the_map_points_to_it(self, api, seed, world):
        r = api.post(
            "/v1/drops/preview",
            json={"url": "https://www.instagram.com/p/fixture-indie-gig/?utm_source=ig_web"},
            headers=seed.user().headers,
        )
        assert r.status_code == 200
        assert r.json()["existing_event_id"] == world.events["indie_gig"]

    @pytest.mark.parametrize(
        "reader", [FakeReader(None), FakeReader(ExtractedDraft(is_event=False)), FakeReader(boom=True)]
    )
    def test_unreadable_links_ask_for_manual_entry(self, api, seed, reader):
        extractor.set_extractor(reader)
        r = api.post("/v1/drops/preview", json={"url": "https://example.com/e/1"}, headers=seed.user().headers)
        assert r.status_code == 422
        assert r.json()["error"] == "could_not_read"

    def test_a_slow_reader_gives_up_in_time(self, api, seed, monkeypatch):
        monkeypatch.setattr(get_settings(), "preview_timeout_seconds", 0.3)
        extractor.set_extractor(FakeReader(GIG, delay=1.0))
        started = time.monotonic()
        r = api.post("/v1/drops/preview", json={"url": "https://example.com/slow"}, headers=seed.user().headers)
        assert r.status_code == 422
        assert time.monotonic() - started < 0.9

    def test_the_time_limit_is_ten_seconds(self):
        assert get_settings().preview_timeout_seconds == 10.0

    def test_needs_a_web_link_and_sign_in(self, api, seed):
        assert api.post("/v1/drops/preview", json={"url": "https://x.com/a/1"}).status_code == 401
        r = api.post("/v1/drops/preview", json={"url": "ftp://example.com"}, headers=seed.user().headers)
        assert r.status_code == 400


class TestCreate:
    """Screen 3 AC3, AC5, AC6 and AC8."""

    def test_a_drop_starts_pending(self, api, seed):
        asha = seed.user()
        r = drop(api, asha)
        assert r.status_code == 201
        assert r.json()["status"] == "pending"
        event = r.json()["event_id"]
        assert seed.status_of(event) == "pending"
        assert event not in events_in(api.get("/v1/events", params={"bbox": CITY_BBOX}))
        mine = api.get(f"/v1/events/{event}", headers=asha.headers).json()
        assert mine["title"] == "Rooftop poetry night"
        assert mine["sources"][0]["platform"] == "user"

    def test_needs_sign_in(self, api):
        assert api.post("/v1/drops", json=a_drop()).status_code == 401

    @pytest.mark.parametrize("missing", ["title", "category", "starts_at"])
    def test_name_category_and_time_are_required(self, api, seed, missing):
        body = a_drop()
        del body[missing]
        assert api.post("/v1/drops", json=body, headers=seed.user().headers).status_code == 400

    def test_a_place_is_required(self, api, seed):
        body = a_drop()
        del body["venue"]
        r = api.post("/v1/drops", json=body, headers=seed.user().headers)
        assert r.status_code == 400
        assert r.json()["error"] == "missing_venue"

    def test_an_empty_name_is_refused(self, api, seed):
        assert drop(api, seed.user(), title="").status_code == 400

    def test_an_existing_venue_can_be_picked(self, api, seed, world):
        r = drop(api, seed.user(), venue=None, venue_id=world.venues["toit"])
        assert r.status_code == 201

    def test_an_unknown_venue_is_refused(self, api, seed):
        r = drop(api, seed.user(), venue=None, venue_id="ven_01ARZ3NDEKTSV4RRFFQ69G5FAV")
        assert r.status_code == 400

    def test_places_outside_bengaluru_are_refused(self, api, seed):
        mysuru = {"name": "Mysuru Palace", "location": {"lng": 76.6552, "lat": 12.3052}, "locality": "Mysuru"}
        r = drop(api, seed.user(), venue=mysuru)
        assert r.status_code == 400
        assert r.json()["error"] == "outside_city"

    def test_dates_in_the_past_are_refused(self, api, seed):
        r = drop(api, seed.user(), starts_at=iso(NOW - timedelta(days=1)))
        assert r.status_code == 400
        assert r.json()["error"] == "date_in_past"

    def test_more_than_sixty_days_ahead_is_refused(self, api, seed):
        r = drop(api, seed.user(), starts_at=iso(at("thu", 12) + timedelta(days=61)))
        assert r.status_code == 400
        assert r.json()["error"] == "date_too_far"

    def test_sixty_days_ahead_earlier_in_the_day_is_accepted(self, api, seed):
        assert drop(api, seed.user(), starts_at=iso(at("thu", 10) + timedelta(days=60))).status_code == 201

    @pytest.mark.bug
    @pytest.mark.xfail(
        strict=True,
        reason="Bug: the app's day picker offers the 60th day at any time, but the API counts 60 days "
        "from this minute, so an evening event on day 60 dropped in the afternoon is refused.",
    )
    def test_sixty_days_ahead_later_in_the_day_is_accepted(self, api, seed):
        # It is Thursday 8 PM. Day 60 at 9 PM is "60 days ahead" in the day picker.
        assert drop(api, seed.user(), starts_at=iso(at("thu", 21) + timedelta(days=60))).status_code == 201

    def test_a_time_zone_is_required(self, api, seed):
        assert drop(api, seed.user(), starts_at="2027-01-01T19:00:00").status_code == 400

    def test_end_must_be_after_start(self, api, seed):
        start = NOW + timedelta(hours=3)
        assert drop(api, seed.user(), starts_at=iso(start), ends_at=iso(start - timedelta(hours=1))).status_code == 400

    def test_ten_drops_a_day_then_rate_limited(self, api, seed):
        asha = seed.user()
        for i in range(10):
            assert drop(api, asha, title=f"Drop {i}").status_code == 201
        r = drop(api, asha, title="One too many")
        assert r.status_code == 429


class TestSameLinkTwice:
    """Screen 3 AC7: dropping the same link twice links to the first event."""

    def test_second_drop_links_to_the_first(self, api, seed):
        link = "https://instagram.com/p/rooftop-poetry"
        first = drop(api, seed.user("Asha"), source_url=link)
        assert first.status_code == 201
        second = drop(api, seed.user("Ben"), source_url=link)
        assert second.status_code in (200, 201)
        assert second.json()["event_id"] == first.json()["event_id"]
        assert seed.scalar("SELECT count(*) FROM events") == 1

    @pytest.mark.parametrize(
        "variant",
        [
            "https://www.instagram.com/p/rooftop-poetry/",
            "https://instagram.com/p/rooftop-poetry?utm_source=whatsapp",
            "http://INSTAGRAM.com/p/rooftop-poetry#comments",
            "https://instagram.com/p/rooftop-poetry?igsh=abc123",
        ],
    )
    def test_the_same_link_written_differently(self, api, seed, variant):
        first = drop(api, seed.user("Asha"), source_url="https://instagram.com/p/rooftop-poetry")
        second = drop(api, seed.user("Ben"), source_url=variant)
        assert second.json()["event_id"] == first.json()["event_id"]

    def test_a_link_found_by_the_pipeline_counts_too(self, api, seed, world):
        r = drop(api, seed.user(), source_url="https://instagram.com/p/fixture-indie-gig")
        assert r.json()["event_id"] == world.events["indie_gig"]
        assert r.json()["status"] == "live"


class TestVenueSearch:
    """Screen 3 AC4 and B8: known venues first, then Google Places, Bengaluru only."""

    def test_known_venues_come_first(self, api, world):
        geocoder.set_geocoder(places_api([place("Toit Brewpub", 77.6407, 12.9791, pid="g-toit")]))
        venues = api.get("/v1/venues/search", params={"q": "toit"}).json()["venues"]
        assert venues[0]["source"] == "irl"
        assert venues[0]["venue_id"] == world.venues["toit"]
        assert venues[-1]["source"] == "geocoder"
        assert "venue_id" not in venues[-1]

    def test_results_outside_bengaluru_are_dropped(self, api):
        geocoder.set_geocoder(
            places_api([place("Cafe in Mysuru", 76.6552, 12.3052, "m"), place("Cafe in HSR", 77.6387, 12.9116, "h")])
        )
        names = [v["name"] for v in api.get("/v1/venues/search", params={"q": "cafe"}).json()["venues"]]
        assert names == ["Cafe in HSR"]

    def test_the_places_request_is_limited_to_bengaluru(self, api):
        seen = []
        geocoder.set_geocoder(places_api([], seen))
        api.get("/v1/venues/search", params={"q": "brewery"})
        rect = __import__("json").loads(seen[0].content)["locationRestriction"]["rectangle"]
        assert 12.7 <= rect["low"]["latitude"] < rect["high"]["latitude"] <= 13.3
        assert 77.3 <= rect["low"]["longitude"] < rect["high"]["longitude"] <= 77.9

    def test_the_places_key_never_reaches_the_app(self, api):
        geocoder.set_geocoder(places_api([place("Cafe in HSR", 77.6387, 12.9116)]))
        r = api.get("/v1/venues/search", params={"q": "cafe"})
        assert "test-places-key" not in r.text
        assert "test-places-key" not in str(r.headers)

    def test_at_most_ten_results(self, api, seed):
        for i in range(12):
            seed.venue(f"Brew house {i}", 77.60 + i / 1000, 12.97, "Indiranagar")
        assert len(api.get("/v1/venues/search", params={"q": "brew"}).json()["venues"]) == 10

    def test_near_puts_closer_venues_first(self, api, world):
        venues = api.get("/v1/venues/search", params={"q": "a", "near": "77.5713,13.0035"})
        assert venues.status_code == 400  # one letter is too short
        venues = api.get("/v1/venues/search", params={"q": "ar", "near": "77.5713,13.0035"}).json()["venues"]
        assert venues[0]["name"] == "Malleshwaram 8th Cross Market"

    def test_google_being_down_still_returns_known_venues(self, api, world):
        def down(request):
            return httpx.Response(503)

        geocoder.set_geocoder(geocoder.GooglePlacesGeocoder("k", 4.0, transport=httpx.MockTransport(down)))
        venues = api.get("/v1/venues/search", params={"q": "toit"}).json()["venues"]
        assert [v["source"] for v in venues] == ["irl"]
