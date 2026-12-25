"""Screen 2, event detail: GET /v1/events/{id} (spec B5, T3, T7)."""

import pytest

from .conftest import CITY_BBOX


def detail(api, event_id, headers=None, **params):
    return api.get(f"/v1/events/{event_id}", params=params, headers=headers or {})


class TestWhatItShows:
    """Screen 2 AC1: title, time, locality, venue, address and price come from the API."""

    def test_title_time_place_and_price(self, api, world):
        r = detail(api, world.events["indie_gig"])
        assert r.status_code == 200
        e = r.json()
        assert e["title"] == "Indie gig: three local bands"
        assert e["starts_at"].endswith("+05:30")
        assert e["locality"] == "Indiranagar"
        assert e["venue"]["name"] == "Toit-ish Taproom"
        assert e["venue"]["address"] == "298 100 Feet Road"
        assert e["price_inr"] == 300
        assert e["status"] == "live"

    def test_free_is_zero_and_unknown_is_null(self, api, world):
        # The app shows "Free" for 0 and hides the price for null.
        assert detail(api, world.events["night_run"]).json()["price_inr"] == 0
        assert detail(api, world.events["food_walk"]).json()["price_inr"] is None

    def test_matches_the_map_pin(self, api, world):
        pin = next(
            e
            for e in api.get("/v1/events", params={"bbox": CITY_BBOX}).json()["events"]
            if e["id"] == world.events["indie_gig"]
        )
        d = detail(api, world.events["indie_gig"]).json()
        for field in ("id", "title", "category", "starts_at", "ends_at", "location", "locality", "going_count"):
            assert d[field] == pin[field], field
        assert d["rank"] == pytest.approx(pin["rank"], abs=1e-3)

    @pytest.mark.parametrize(("going", "crowd"), [(0, "Quiet"), (10, "Lively"), (50, "Busy")])
    def test_crowd_comes_from_going_bands(self, api, seed, going, crowd):
        # Open question Q17 default: Crowd is derived from going count bands.
        assert detail(api, seed.event(going=going)).json()["crowd"] == crowd


class TestDistance:
    """Screen 2 AC2: distance shows only when the user shared location."""

    def test_no_distance_without_near(self, api, world):
        assert "distance_km" not in detail(api, world.events["indie_gig"]).json()

    def test_distance_with_near(self, api, world):
        # From MG Road metro to the Indiranagar venue is about 5 km.
        d = detail(api, world.events["indie_gig"], near="77.6066,12.9755").json()["distance_km"]
        assert 3.0 < d < 5.0

    def test_zero_distance_at_the_venue(self, api, world):
        d = detail(api, world.events["indie_gig"], near="77.6408,12.9784").json()["distance_km"]
        assert d == pytest.approx(0, abs=0.01)


class TestSourceTrail:
    """Screen 2 AC3: every source mention, grouped by platform, each with its link."""

    def test_grouped_by_platform(self, api, world):
        groups = {g["platform"]: g for g in detail(api, world.events["indie_gig"]).json()["sources"]}
        assert set(groups) == {"instagram", "x"}
        assert groups["instagram"]["count"] == 2
        assert groups["x"]["count"] == 1
        assert sum(g["count"] for g in groups.values()) == 3

    def test_each_group_carries_its_links(self, api, world):
        groups = {g["platform"]: g for g in detail(api, world.events["indie_gig"]).json()["sources"]}
        assert groups["instagram"]["urls"] == ["https://instagram.com/p/fixture-indie-gig"]

    def test_each_group_has_a_plain_line(self, api, world):
        for g in detail(api, world.events["indie_gig"]).json()["sources"]:
            assert g["summary"].strip()

    def test_verification_row_when_the_venue_confirmed(self, api, seed):
        verified = seed.event(verified_by="venue")
        unverified = seed.event()
        assert detail(api, verified).json()["verification"]["by"] == "venue"
        assert detail(api, unverified).json()["verification"] is None


class TestWhoCanSeeIt:
    """B5: 404 for unknown ids, and for pending or flagged events unless the caller dropped them."""

    def test_unknown_ids(self, api):
        for bad in ["evt_01ARZ3NDEKTSV4RRFFQ69G5FAV", "not-an-id", "ven_01ARZ3NDEKTSV4RRFFQ69G5FAV"]:
            r = detail(api, bad)
            assert r.status_code == 404, bad
            assert r.json()["error"] == "not_found"

    @pytest.mark.parametrize("key", ["pending_drop", "flagged_party"])
    def test_hidden_from_others(self, api, seed, world, key):
        assert detail(api, world.events[key]).status_code == 404
        assert detail(api, world.events[key], headers=seed.user().headers).status_code == 404

    def test_the_dropper_can_see_their_pending_drop(self, api, world):
        r = detail(api, world.events["pending_drop"], headers=world.dropper.headers)
        assert r.status_code == 200
        assert r.json()["status"] == "pending"

    def test_ended_events_still_open(self, api, world):
        # A saved link to last week's event should still open, marked ended.
        r = detail(api, world.events["ended_brunch"])
        assert r.status_code == 200
        assert r.json()["status"] == "ended"


class TestMe:
    def test_me_only_when_signed_in(self, api, seed, world):
        assert "me" not in detail(api, world.events["indie_gig"]).json()
        me = detail(api, world.events["indie_gig"], headers=seed.user().headers).json()["me"]
        assert me == {"going": False, "saved": False, "confirmed": False, "flagged": False}
