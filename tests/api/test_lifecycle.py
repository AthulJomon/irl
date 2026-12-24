"""The status lifecycle and the drop's road to the map (spec B9, B11, T3; shared rules).

- A dropped event goes live after 2 confirms from different users, or when its host verifies it.
- Live events end at ends_at, or 4 hours after starts_at when there is no end time.
- Live events are hidden once 3 flags come in (open question Q9 default).
- The dropper earns 1 scout point when their drop goes live (Q18 default).
"""

from datetime import timedelta

import pytest

from irl_api.services import lifecycle

from .conftest import ADMIN_HEADERS, CITY_BBOX, NOW, events_in


def run_job(engine):
    """The periodic job Celery runs every 5 minutes."""
    with engine.begin() as conn:
        return lifecycle.run_all(conn)


def confirm(api, event_id, user):
    return api.put(f"/v1/events/{event_id}/signals/confirm", headers=user.headers)


def flag(api, event_id, user, reason="not_happening"):
    return api.post(f"/v1/events/{event_id}/flags", json={"reason": reason}, headers=user.headers)


def on_map(api, event_id):
    return event_id in events_in(api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "any"}))


def scout_points(api, user):
    return api.get("/v1/me", headers=user.headers).json()["scout_points"]


class TestTwoConfirmsGoLive:
    def test_one_confirm_is_not_enough(self, api, seed, world):
        confirm(api, world.events["pending_drop"], seed.user("Asha"))
        assert seed.status_of(world.events["pending_drop"]) == "pending"
        assert not on_map(api, world.events["pending_drop"])

    def test_two_people_put_it_on_the_map(self, api, seed, world):
        drop = world.events["pending_drop"]
        confirm(api, drop, seed.user("Asha"))
        confirm(api, drop, seed.user("Ben"))
        assert seed.status_of(drop) == "live"
        assert on_map(api, drop)

    def test_the_same_person_twice_does_not_count_as_two(self, api, seed, world):
        asha = seed.user("Asha")
        confirm(api, world.events["pending_drop"], asha)
        confirm(api, world.events["pending_drop"], asha)
        assert seed.status_of(world.events["pending_drop"]) == "pending"

    def test_the_dropper_earns_a_scout_point(self, api, seed, world):
        assert scout_points(api, world.dropper) == 0
        confirm(api, world.events["pending_drop"], seed.user("Asha"))
        confirm(api, world.events["pending_drop"], seed.user("Ben"))
        assert scout_points(api, world.dropper) == 1

    def test_a_third_confirm_does_not_pay_twice(self, api, seed, world):
        drop = world.events["pending_drop"]
        for name in ["Asha", "Ben"]:
            confirm(api, drop, seed.user(name))
        confirm(api, drop, seed.user("Chitra"))  # now live, so this is refused
        run_job(seed.engine)
        assert scout_points(api, world.dropper) == 1


class TestHostVerification:
    def test_host_verification_puts_a_drop_live(self, api, world, seed):
        r = api.post(
            f"/v1/admin/events/{world.events['pending_drop']}/verify", json={"by": "host"}, headers=ADMIN_HEADERS
        )
        assert r.status_code == 200
        assert r.json()["status"] == "live"
        assert on_map(api, world.events["pending_drop"])
        assert scout_points(api, world.dropper) == 1

    def test_verification_shows_on_the_detail_screen(self, api, world):
        api.post(f"/v1/admin/events/{world.events['pending_drop']}/verify", json={"by": "venue"}, headers=ADMIN_HEADERS)
        verification = api.get(f"/v1/events/{world.events['pending_drop']}").json()["verification"]
        assert verification["by"] == "venue"

    def test_admin_endpoints_need_the_admin_key(self, api, world):
        assert api.get("/v1/admin/events").status_code == 401
        assert api.get("/v1/admin/events", headers={"X-Admin-Key": "wrong"}).status_code == 401
        listed = api.get("/v1/admin/events", headers=ADMIN_HEADERS).json()["events"]
        assert [e["id"] for e in listed] == [world.events["pending_drop"]]


class TestAutoExpire:
    def test_ends_at_its_end_time(self, api, seed, world, freeze):
        run = world.events["night_run"]  # 9:00 to 10:30 PM
        freeze(NOW + timedelta(hours=2, minutes=29))
        run_job(seed.engine)
        assert seed.status_of(run) == "live"
        freeze(NOW + timedelta(hours=2, minutes=30))
        run_job(seed.engine)
        assert seed.status_of(run) == "ended"
        assert not on_map(api, run)

    def test_no_end_time_ends_four_hours_after_start(self, api, seed, world, freeze):
        walk = world.events["food_walk"]  # starts 11 PM, no end time
        freeze(NOW + timedelta(hours=6, minutes=59))
        run_job(seed.engine)
        assert seed.status_of(walk) == "live"
        freeze(NOW + timedelta(hours=7))
        run_job(seed.engine)
        assert seed.status_of(walk) == "ended"

    def test_a_pending_drop_that_never_went_live_also_ends(self, seed, world, freeze):
        freeze(NOW + timedelta(hours=7))
        run_job(seed.engine)
        assert seed.status_of(world.events["pending_drop"]) == "ended"


class TestFlagTakedown:
    def test_three_flags_take_an_event_down(self, api, seed, world):
        gig = world.events["indie_gig"]
        flag(api, gig, seed.user("A"))
        flag(api, gig, seed.user("B"))
        assert on_map(api, gig)
        flag(api, gig, seed.user("C"))
        assert seed.status_of(gig) == "flagged"
        assert not on_map(api, gig)
        assert api.get(f"/v1/events/{gig}").status_code == 404

    def test_flagged_events_wait_for_review(self, api, seed, world):
        gig = world.events["indie_gig"]
        for name in "ABC":
            flag(api, gig, seed.user(name))
        listed = api.get("/v1/admin/events", params={"status": "flagged"}, headers=ADMIN_HEADERS).json()["events"]
        assert gig in [e["id"] for e in listed]

    @pytest.mark.bug
    @pytest.mark.xfail(
        strict=True,
        reason="Bug: the 5-minute lifecycle job flags an event again after an admin approves it, "
        "because it only counts flags and ignores the review.",
    )
    def test_an_approved_event_stays_on_the_map(self, api, seed, world):
        gig = world.events["indie_gig"]
        for name in "ABC":
            flag(api, gig, seed.user(name))
        r = api.post(f"/v1/admin/events/{gig}/approve", headers=ADMIN_HEADERS)
        assert r.json()["status"] == "live"
        run_job(seed.engine)
        assert seed.status_of(gig) == "live"
