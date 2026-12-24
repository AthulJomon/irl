"""Going, save, confirm and flag (spec B6, T3; Screen 1 AC7 and AC10, Screen 2 AC4 and AC6)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from .conftest import NOW


def put(api, event_id, kind, user):
    return api.put(f"/v1/events/{event_id}/signals/{kind}", headers=user.headers)


def delete(api, event_id, kind, user):
    return api.delete(f"/v1/events/{event_id}/signals/{kind}", headers=user.headers)


def going_signals(seed, event_id):
    from irl_api import ids

    return seed.scalar(
        "SELECT count(*) FROM signals WHERE event_id = :e AND type = 'going'", e=ids.decode("event", event_id)
    )


class TestGoing:
    def test_going_adds_one_and_marks_me(self, api, seed, world):
        r = put(api, world.events["indie_gig"], "going", seed.user())
        assert r.status_code == 200
        assert r.json()["going_count"] == 4
        assert r.json()["me"]["going"] is True

    def test_going_twice_changes_nothing(self, api, seed, world):
        asha = seed.user()
        put(api, world.events["indie_gig"], "going", asha)
        r = put(api, world.events["indie_gig"], "going", asha)
        assert r.status_code == 200
        assert r.json()["going_count"] == 4

    def test_tapping_again_undoes_it(self, api, seed, world):
        asha = seed.user()
        put(api, world.events["indie_gig"], "going", asha)
        r = delete(api, world.events["indie_gig"], "going", asha)
        assert r.status_code == 200
        assert r.json()["going_count"] == 3
        assert r.json()["me"]["going"] is False
        # and undoing twice is harmless too
        assert delete(api, world.events["indie_gig"], "going", asha).json()["going_count"] == 3

    def test_the_map_and_detail_show_the_new_count(self, api, seed, world):
        asha = seed.user()
        put(api, world.events["indie_gig"], "going", asha)
        d = api.get(f"/v1/events/{world.events['indie_gig']}", headers=asha.headers).json()
        assert d["going_count"] == 4
        assert d["me"]["going"] is True

    def test_going_count_always_equals_going_signals(self, api, seed, world):
        event = world.events["food_walk"]
        people = [seed.user(f"P{i}") for i in range(4)]
        for p in people:
            put(api, event, "going", p)
        delete(api, event, "going", people[0])
        put(api, event, "going", people[1])
        count = api.get(f"/v1/events/{event}").json()["going_count"]
        assert count == going_signals(seed, event) == 5

    def test_many_people_at_once_keep_the_count_right(self, app, seed, world):
        event = world.events["night_run"]
        people = [seed.user(f"Runner {i}") for i in range(12)]

        def go(person):
            with TestClient(app) as c:
                return put(c, event, "going", person).status_code

        with ThreadPoolExecutor(max_workers=6) as pool:
            assert set(pool.map(go, people)) == {200}
        assert going_signals(seed, event) == 13
        with TestClient(app) as c:
            assert c.get(f"/v1/events/{event}").json()["going_count"] == 13


class TestSignedOut:
    """Screen 1 AC10 and Q12: browsing is open, actions need sign-in."""

    @pytest.mark.parametrize("kind", ["going", "saved", "confirm"])
    def test_signals_need_sign_in(self, api, world, kind):
        r = api.put(f"/v1/events/{world.events['indie_gig']}/signals/{kind}")
        assert r.status_code == 401
        assert r.json()["error"] == "not_signed_in"

    def test_flag_and_saved_list_need_sign_in(self, api, world):
        assert api.post(f"/v1/events/{world.events['indie_gig']}/flags", json={"reason": "unsafe"}).status_code == 401
        assert api.get("/v1/me/saved").status_code == 401


class TestSaved:
    def test_save_and_unsave(self, api, seed, world):
        asha = seed.user()
        r = put(api, world.events["board_games"], "saved", asha)
        assert r.status_code == 200
        assert r.json()["me"]["saved"] is True
        assert delete(api, world.events["board_games"], "saved", asha).json()["me"]["saved"] is False

    def test_saved_list_is_soonest_first(self, api, seed, world):
        asha = seed.user()
        for key in ["sketch_walk", "indie_gig", "board_games", "night_run"]:
            put(api, world.events[key], "saved", asha)
        saved = [e["id"] for e in api.get("/v1/me/saved", headers=asha.headers).json()["events"]]
        e = world.events
        assert saved == [e["night_run"], e["indie_gig"], e["board_games"], e["sketch_walk"]]

    def test_ended_events_drop_off_the_saved_list(self, api, seed, freeze, world):
        asha = seed.user()
        put(api, world.events["night_run"], "saved", asha)  # runs 9:00 to 10:30 PM
        put(api, world.events["board_games"], "saved", asha)
        freeze(NOW + timedelta(hours=3))
        saved = [e["id"] for e in api.get("/v1/me/saved", headers=asha.headers).json()["events"]]
        assert saved == [world.events["board_games"]]

    def test_saved_is_private_to_each_person(self, api, seed, world):
        asha, ben = seed.user("Asha"), seed.user("Ben")
        put(api, world.events["board_games"], "saved", asha)
        assert api.get("/v1/me/saved", headers=ben.headers).json()["events"] == []


class TestConfirm:
    def test_confirm_works_on_pending_only(self, api, seed, world):
        r = put(api, world.events["indie_gig"], "confirm", seed.user())
        assert r.status_code == 409

    def test_confirm_counts_once_per_person(self, api, seed, world):
        asha = seed.user()
        assert put(api, world.events["pending_drop"], "confirm", asha).status_code == 200
        assert put(api, world.events["pending_drop"], "confirm", asha).status_code == 200
        assert seed.status_of(world.events["pending_drop"]) == "pending"

    def test_the_dropper_cannot_confirm_their_own(self, api, world):
        r = put(api, world.events["pending_drop"], "confirm", world.dropper)
        assert r.status_code == 409
        assert r.json()["error"] == "own_event"

    def test_confirm_cannot_be_removed(self, api, seed, world):
        asha = seed.user()
        put(api, world.events["pending_drop"], "confirm", asha)
        r = delete(api, world.events["pending_drop"], "confirm", asha)
        assert r.status_code in (400, 409)
        assert seed.scalar("SELECT count(*) FROM signals WHERE type = 'confirm'") == 1

    def test_going_on_someone_elses_pending_event_is_not_found(self, api, seed, world):
        assert put(api, world.events["pending_drop"], "going", seed.user()).status_code == 404

    def test_unknown_signal_type(self, api, seed, world):
        assert put(api, world.events["indie_gig"], "liked", seed.user()).status_code == 400


class TestFlags:
    """Screen 2 AC6: a reason is required and a user can flag an event once."""

    def flag(self, api, event_id, user, **body):
        body.setdefault("reason", "not_happening")
        return api.post(f"/v1/events/{event_id}/flags", json=body, headers=user.headers)

    @pytest.mark.parametrize("reason", ["not_happening", "wrong_details", "not_an_event", "unsafe"])
    def test_each_reason_is_accepted(self, api, seed, world, reason):
        r = self.flag(api, world.events["indie_gig"], seed.user(), reason=reason)
        assert r.status_code == 201
        assert r.json()["reason"] == reason

    def test_a_reason_is_required(self, api, seed, world):
        r = api.post(f"/v1/events/{world.events['indie_gig']}/flags", json={}, headers=seed.user().headers)
        assert r.status_code == 400

    def test_unknown_reason_is_rejected(self, api, seed, world):
        assert self.flag(api, world.events["indie_gig"], seed.user(), reason="boring").status_code == 400

    def test_second_flag_by_the_same_person_is_a_conflict(self, api, seed, world):
        asha = seed.user()
        assert self.flag(api, world.events["indie_gig"], asha).status_code == 201
        r = self.flag(api, world.events["indie_gig"], asha, reason="unsafe")
        assert r.status_code == 409
        assert r.json()["error"] == "already_flagged"

    def test_note_up_to_280_characters(self, api, seed, world):
        assert self.flag(api, world.events["indie_gig"], seed.user(), note="x" * 280).status_code == 201
        assert self.flag(api, world.events["food_walk"], seed.user(), note="x" * 281).status_code == 400

    def test_detail_shows_that_i_flagged_it(self, api, seed, world):
        asha = seed.user()
        self.flag(api, world.events["indie_gig"], asha)
        me = api.get(f"/v1/events/{world.events['indie_gig']}", headers=asha.headers).json()["me"]
        assert me["flagged"] is True

    def test_twenty_flags_a_day_then_rate_limited(self, api, seed):
        # Spec "Not covered by the plan": 20 flags per user per day.
        asha = seed.user()
        venue = seed.venue()
        events = [seed.event(venue=venue, title=f"E{i}") for i in range(21)]
        for e in events[:20]:
            assert self.flag(api, e, asha).status_code == 201
        r = self.flag(api, events[20], asha)
        assert r.status_code == 429
        assert r.json()["error"] == "rate_limited"
