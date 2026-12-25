"""Screen 1, the map: GET /v1/events (spec B4, T3).

Covers which events show (live only, in the box, in the window), the category and text filters,
ranking, pin data (category and going count) and the bottom card's source line.
"""

import pytest

from .conftest import CITY_BBOX, events_in


def get_events(api, headers=None, **params):
    params.setdefault("bbox", CITY_BBOX)
    return api.get("/v1/events", params=params, headers=headers or {})


class TestOnlyLiveEvents:
    """Screen 1 AC4: only live events appear; pending, ended and flagged never show."""

    def test_pending_ended_and_flagged_never_show(self, api, world):
        shown = set(events_in(get_events(api, when="any")))
        e = world.events
        assert {e["indie_gig"], e["night_run"], e["food_walk"]} <= shown
        assert e["pending_drop"] not in shown
        assert e["ended_brunch"] not in shown
        assert e["flagged_party"] not in shown

    def test_not_even_to_the_person_who_dropped_it(self, api, world):
        shown = events_in(get_events(api, headers=world.dropper.headers, when="any"))
        assert world.events["pending_drop"] not in shown

    @pytest.mark.parametrize("status", ["pending", "ended", "flagged"])
    def test_each_hidden_status(self, api, seed, status):
        hidden = seed.event(status=status)
        visible = seed.event(status="live")
        shown = events_in(get_events(api))
        assert visible in shown
        assert hidden not in shown


class TestBoundingBox:
    """Screen 1 AC3 (pan and zoom fetch the new box only) and T3 (bbox edges)."""

    def test_only_events_inside_the_box(self, api, seed):
        indiranagar = seed.event(venue=seed.venue("A", 77.6408, 12.9784, "Indiranagar"))
        malleshwaram = seed.event(venue=seed.venue("B", 77.5713, 13.0035, "Malleshwaram"))
        around_indiranagar = "77.62,12.96,77.66,12.99"
        shown = events_in(get_events(api, bbox=around_indiranagar))
        assert shown == [indiranagar]
        assert malleshwaram not in shown

    def test_an_event_exactly_on_the_edge_is_inside(self, api, seed):
        on_edge = seed.event(venue=seed.venue("Edge", 77.60, 12.95, "Koramangala"))
        assert on_edge in events_in(get_events(api, bbox="77.60,12.95,77.62,12.97"))  # min corner
        assert on_edge in events_in(get_events(api, bbox="77.58,12.93,77.60,12.95"))  # max corner

    def test_just_outside_the_edge_is_outside(self, api, seed):
        seed.event(venue=seed.venue("Edge", 77.60, 12.95, "Koramangala"))
        assert events_in(get_events(api, bbox="77.6001,12.95,77.62,12.97")) == []

    def test_panning_returns_the_new_box(self, api, seed):
        west = seed.event(venue=seed.venue("W", 77.57, 12.97, "Church Street"))
        east = seed.event(venue=seed.venue("E", 77.64, 12.97, "Indiranagar"))
        assert events_in(get_events(api, bbox="77.55,12.95,77.60,13.00")) == [west]
        assert events_in(get_events(api, bbox="77.62,12.95,77.67,13.00")) == [east]

    @pytest.mark.parametrize(
        "bbox",
        ["", "77.5,12.8,77.7", "a,b,c,d", "77.7,12.8,77.5,13.1", "77.5,13.1,77.7,12.8", "200,0,201,1"],
    )
    def test_bad_boxes_are_rejected(self, api, bbox):
        r = get_events(api, bbox=bbox)
        assert r.status_code == 400
        assert r.json()["error"] == "bad_input"

    def test_bbox_is_required(self, api):
        r = api.get("/v1/events")
        assert r.status_code == 400
        assert set(r.json()) >= {"error", "message"}


class TestFilters:
    """Screen 1 AC1 (All by default) and the category and search filters."""

    def test_no_category_means_all(self, api, world):
        categories = {e["category"] for e in get_events(api, when="any").json()["events"]}
        assert categories == {"Music", "Food", "Outdoors", "Art", "Meetups"}

    def test_one_category(self, api, world):
        events = get_events(api, when="any", category="Food").json()["events"]
        assert [e["id"] for e in events] == [world.events["food_walk"]]

    def test_several_categories(self, api, world):
        events = get_events(api, when="any", category=["Food", "Outdoors"]).json()["events"]
        assert {e["category"] for e in events} == {"Food", "Outdoors"}

    def test_unknown_category_is_rejected(self, api):
        assert get_events(api, category="Sports").status_code == 400

    def test_search_matches_title_and_venue_ignoring_case(self, api, seed):
        by_title = seed.event(title="Jazz under the stars")
        by_venue = seed.event(venue=seed.venue("The Jazz Cellar"), title="Thursday sessions")
        other = seed.event(title="Pottery class")
        shown = set(events_in(get_events(api, q="JAZZ")))
        assert shown == {by_title, by_venue}
        assert other not in shown

    @pytest.mark.parametrize("q", ["%", "_", "\\"])
    def test_search_wildcards_are_taken_literally(self, api, seed, q):
        seed.event(title="Plain title")
        assert events_in(get_events(api, q=q)) == []

    def test_blank_search_is_ignored(self, api, world):
        assert len(events_in(get_events(api, q="   "))) == len(events_in(get_events(api)))

    def test_search_and_category_combine(self, api, seed):
        jazz_gig = seed.event(title="Jazz night", category="Music")
        seed.event(title="Jazz brunch", category="Food")
        assert events_in(get_events(api, q="jazz", category="Music")) == [jazz_gig]


class TestRanking:
    """Results are sorted by rank, highest first; free events rank as high as ticketed ones."""

    def test_sorted_by_rank_highest_first(self, api, world):
        ranks = [e["rank"] for e in get_events(api, when="any").json()["events"]]
        assert ranks == sorted(ranks, reverse=True)
        assert all(0 <= r <= 1 for r in ranks)

    def test_more_people_going_ranks_higher(self, api, seed):
        quiet = seed.event(title="Quiet", going=0)
        busy = seed.event(title="Busy", going=5)
        assert events_in(get_events(api)) == [busy, quiet]

    def test_higher_trust_ranks_higher(self, api, seed):
        unsure = seed.event(title="Unsure", trust=0.3)
        sure = seed.event(title="Sure", trust=0.95)
        assert events_in(get_events(api)) == [sure, unsure]

    def test_sooner_ranks_higher(self, api, seed):
        later = seed.event(title="Later", starts_in_hours=5)
        sooner = seed.event(title="Sooner", starts_in_hours=0.5)
        assert events_in(get_events(api)) == [sooner, later]

    def test_free_ranks_the_same_as_ticketed(self, api, seed):
        venue = seed.venue()
        free = seed.event(title="Free", price_inr=0, venue=venue)
        paid = seed.event(title="Paid", price_inr=1500, venue=venue)
        ranks = {e["id"]: e["rank"] for e in get_events(api).json()["events"]}
        assert ranks[free] == pytest.approx(ranks[paid])

    def test_near_ranks_closer_events_higher(self, api, seed):
        near_me = seed.event(venue=seed.venue("Near", 77.640, 12.978, "Indiranagar"), title="Near")
        far = seed.event(venue=seed.venue("Far", 77.571, 13.003, "Malleshwaram"), title="Far")
        assert events_in(get_events(api, near="77.6405,12.9780")) == [near_me, far]
        assert events_in(get_events(api, near="77.5710,13.0030")) == [far, near_me]

    def test_bad_near_is_rejected(self, api):
        assert get_events(api, near="here").status_code == 400

    def test_limit(self, api, seed):
        for i in range(5):
            seed.event(title=f"Event {i}")
        assert len(events_in(get_events(api, limit=3))) == 3
        assert get_events(api, limit=500).status_code == 200
        assert get_events(api, limit=501).status_code == 400
        assert get_events(api, limit=0).status_code == 400


class TestPinsAndCard:
    """Screen 1 AC5 (pin colour and label) and the bottom card's source line."""

    def test_pin_has_category_and_going_count(self, api, world):
        events = {e["id"]: e for e in get_events(api).json()["events"]}
        gig = events[world.events["indie_gig"]]
        assert gig["category"] == "Music"
        assert gig["going_count"] == 3

    def test_pin_has_location_and_locality(self, api, world):
        gig = next(e for e in get_events(api).json()["events"] if e["id"] == world.events["indie_gig"])
        assert gig["location"] == {"lng": pytest.approx(77.6408), "lat": pytest.approx(12.9784)}
        assert gig["locality"] == "Indiranagar"

    def test_source_line_names_platforms_and_count(self, api, world):
        gig = next(e for e in get_events(api).json()["events"] if e["id"] == world.events["indie_gig"])
        assert gig["source_summary"] == "Found on Instagram and X · matched 3 posts"

    def test_me_only_on_signed_in_calls(self, api, seed, world):
        anon = get_events(api).json()["events"]
        assert all("me" not in e for e in anon)
        signed_in = get_events(api, headers=seed.user().headers).json()["events"]
        assert all(e["me"] == {"going": False, "saved": False} for e in signed_in)

    def test_empty_box_returns_an_empty_list(self, api, world):
        # Screen 1 AC8: the app shows its empty message when the list is empty.
        r = get_events(api, bbox="77.80,13.20,77.81,13.21")
        assert r.status_code == 200
        assert r.json()["events"] == []

    def test_a_bad_token_is_refused_not_ignored(self, api, world):
        r = get_events(api, headers={"Authorization": "Bearer not-a-real-token"})
        assert r.status_code == 401
