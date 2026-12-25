"""The When toggle: Tonight, This weekend and Anytime (spec Q2, Athul's decision).

Each window is checked at its exact edges, with the clock frozen in Asia/Kolkata.
Covers spec T3 ("each window boundary") and Screen 1 AC1 (Tonight is the default).
"""

from datetime import UTC, datetime, timedelta

import pytest

from .conftest import CITY_BBOX, at, events_in
from .reference import expected_window


def window_of(api, when=None):
    params = {"bbox": CITY_BBOX}
    if when:
        params["when"] = when
    r = api.get("/v1/events", params=params)
    assert r.status_code == 200, r.text
    w = r.json()["window"]
    return datetime.fromisoformat(w["from"]), datetime.fromisoformat(w["to"])


NOWS = {
    "Monday 9:00 AM": at("mon", 9),
    "Thursday 8:00 PM": at("thu", 20),
    "Friday 5:59 PM": at("fri", 17, 59),
    "Friday 6:00 PM": at("fri", 18),
    "Friday 11:30 PM": at("fri", 23, 30),
    "Saturday 1:00 AM": at("sat", 1),
    "Saturday 3:59 AM": at("sat", 3, 59),
    "Saturday 4:00 AM": at("sat", 4),
    "Sunday 11:59 PM": at("sun", 23, 59),
    "Monday 12:00 AM (weekend over)": at("mon", 0, week=1),
    "midnight on a Wednesday": at("wed", 0),
}


@pytest.mark.parametrize("when", ["tonight", "weekend", "any"])
@pytest.mark.parametrize("label", NOWS)
def test_window_matches_the_decision(api, freeze, when, label):
    now = freeze(NOWS[label])
    assert window_of(api, when) == expected_window(when, now)


def test_tonight_is_the_default(api, freeze):
    now = freeze(at("thu", 20))
    assert window_of(api) == expected_window("tonight", now)


def test_windows_use_bengaluru_time_not_utc(api, freeze):
    # 10:45 PM UTC on Thursday is 4:15 AM Friday in Bengaluru, so Tonight runs to Saturday 4 AM.
    freeze(at("fri", 4, 15).astimezone(UTC))
    start, end = window_of(api, "tonight")
    assert end == at("sat", 4)
    assert start.utcoffset() == timedelta(hours=5, minutes=30)


class TestTonightEdges:
    """Thursday 8 PM: Tonight runs until Friday 4:00 AM."""

    def test_starting_just_before_4am_is_in_and_at_4am_is_out(self, api, seed):
        before = seed.event(title="Late DJ set", starts_at=at("fri", 3, 59), duration_hours=1)
        on_edge = seed.event(title="Sunrise yoga", starts_at=at("fri", 4, 0), duration_hours=1)
        shown = events_in(api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "tonight"}))
        assert before in shown
        assert on_edge not in shown

    def test_an_event_already_on_still_shows(self, api, seed):
        ongoing = seed.event(title="Jam that started at 7", starts_at=at("thu", 19), duration_hours=3)
        shown = events_in(api.get("/v1/events", params={"bbox": CITY_BBOX}))
        assert ongoing in shown

    def test_an_event_that_has_finished_does_not_show(self, api, seed):
        over = seed.event(title="Afternoon workshop", starts_at=at("thu", 16), duration_hours=3.99)
        assert over not in events_in(api.get("/v1/events", params={"bbox": CITY_BBOX}))

    def test_no_end_time_means_four_hours_after_start(self, api, seed, freeze):
        open_ended = seed.event(title="Open mic", starts_at=at("thu", 17), duration_hours=None)
        freeze(at("thu", 20, 59))
        assert open_ended in events_in(api.get("/v1/events", params={"bbox": CITY_BBOX}))
        freeze(at("thu", 21, 0))
        assert open_ended not in events_in(api.get("/v1/events", params={"bbox": CITY_BBOX}))


class TestWeekendEdges:
    """Thursday 8 PM: This weekend is Friday 6:00 PM to Sunday midnight."""

    def get(self, api):
        return events_in(api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "weekend"}))

    def test_friday_evening_edge(self, api, seed):
        too_early = seed.event(title="Friday lunch", starts_at=at("fri", 12), duration_hours=2)
        at_six = seed.event(title="Friday 6 PM", starts_at=at("fri", 18), duration_hours=2)
        spans_six = seed.event(title="Friday 5 to 7 PM", starts_at=at("fri", 17), duration_hours=2)
        shown = self.get(api)
        assert too_early not in shown
        assert at_six in shown
        assert spans_six in shown

    def test_sunday_midnight_edge(self, api, seed):
        late_sunday = seed.event(title="Sunday 11:59 PM", starts_at=at("sun", 23, 59), duration_hours=1)
        monday = seed.event(title="Monday 12 AM", starts_at=at("mon", 0, week=1), duration_hours=1)
        shown = self.get(api)
        assert late_sunday in shown
        assert monday not in shown

    def test_tonight_events_are_not_weekend_events(self, api, seed):
        thursday = seed.event(title="Thursday gig", starts_at=at("thu", 21), duration_hours=2)
        assert thursday not in self.get(api)

    def test_during_the_weekend_it_starts_now(self, api, seed, freeze):
        earlier_today = seed.event(title="Saturday brunch", starts_at=at("sat", 10), duration_hours=2)
        later_today = seed.event(title="Saturday gig", starts_at=at("sat", 20), duration_hours=2)
        freeze(at("sat", 15))
        shown = self.get(api)
        assert earlier_today not in shown
        assert later_today in shown


class TestAnytimeEdges:
    def test_thirty_days_ahead(self, api, seed):
        inside = seed.event(title="Day 29", starts_at=at("thu", 20) + timedelta(days=30, minutes=-1))
        outside = seed.event(title="Day 31", starts_at=at("thu", 20) + timedelta(days=30, minutes=1))
        shown = events_in(api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "any"}))
        assert inside in shown
        assert outside not in shown

    def test_anytime_includes_tonight_and_the_weekend(self, api, seed):
        tonight = seed.event(title="Tonight", starts_at=at("thu", 22))
        weekend = seed.event(title="Weekend", starts_at=at("sat", 19))
        shown = events_in(api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "any"}))
        assert {tonight, weekend} <= set(shown)


def test_unknown_when_is_rejected(api):
    r = api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "tomorrow"})
    assert r.status_code == 400
    assert r.json()["error"] == "bad_input"


def test_times_are_sent_in_bengaluru_time(api, world):
    for e in api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "any"}).json()["events"]:
        assert e["starts_at"].endswith("+05:30"), e["starts_at"]
