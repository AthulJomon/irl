"""Privacy (spec T7, Screen 2 AC2 and AC8, schema "Privacy") and the Tonight cache (schema "Redis").

- No response shows another user's phone number or location.
- The `near` point used for ranking and distance is never stored, in Postgres or in Redis.
- Redis holds Tonight results by map tile for 60 seconds and nothing that is not in Postgres.
"""

import json

import fakeredis
import pytest
from sqlalchemy import text

from irl_api import cache
from irl_api.auth import sms

from .conftest import CITY_BBOX

SECRET_SPOT = (77.612345, 12.987654)  # where "Asha" is standing; must never be stored or shown
NEAR = f"{SECRET_SPOT[0]},{SECRET_SPOT[1]}"


def everything_in_postgres(engine) -> str:
    """Every row of every table as text, to search for things that must not be stored."""
    out = []
    with engine.begin() as conn:
        tables = conn.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'")
        ).scalars()
        for t in list(tables):
            for (row,) in conn.execute(text(f'SELECT row_to_json(x)::text FROM "{t}" x')):
                out.append(row)
            # geography columns as plain coordinates too
            geo_cols = conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = :t AND udt_name = 'geography'"
                ),
                {"t": t},
            ).scalars()
            for c in list(geo_cols):
                for (wkt,) in conn.execute(text(f'SELECT ST_AsText("{c}") FROM "{t}"')):
                    out.append(wkt or "")
    return "\n".join(out)


def walk_the_app(api, user, world):
    """Do what a user does on all three screens, sending their location each time."""
    api.get("/v1/events", params={"bbox": CITY_BBOX, "near": NEAR}, headers=user.headers)
    api.get("/v1/events", params={"bbox": CITY_BBOX, "near": NEAR, "when": "any"})
    api.get(f"/v1/events/{world.events['indie_gig']}", params={"near": NEAR}, headers=user.headers)
    api.put(f"/v1/events/{world.events['indie_gig']}/signals/going", headers=user.headers)
    api.get("/v1/venues/search", params={"q": "toit", "near": NEAR})


class TestNearIsNeverStored:
    def test_not_in_postgres(self, api, seed, engine, world):
        walk_the_app(api, seed.user(), world)
        dump = everything_in_postgres(engine)
        for value in ("77.612345", "12.987654", "77.61234", "12.98765"):
            assert value not in dump

    def test_not_in_redis(self, api, seed, world):
        redis = fakeredis.FakeRedis()
        cache.set_client(redis)
        walk_the_app(api, seed.user(), world)
        api.get("/v1/events", params={"bbox": CITY_BBOX})  # fills the cache
        stored = b"".join(redis.get(k) or b"" for k in redis.keys("*")) + b"".join(redis.keys("*"))
        assert stored, "the cache should have something in it for this check to mean anything"
        assert b"77.6123" not in stored
        assert b"12.9876" not in stored

    def test_no_table_has_a_place_for_a_users_location(self, engine):
        with engine.begin() as conn:
            cols = conn.execute(
                text(
                    "SELECT table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND udt_name IN ('geography', 'geometry')"
                )
            ).all()
        assert {(t, c) for t, c in cols} == {("venues", "location")}


class TestOtherPeoplesDetails:
    def test_no_response_shows_a_phone_number(self, api, seed, world):
        texts = []

        class Inbox:
            def send(self, phone, message):
                texts.append(message)

        sms.set_sender(Inbox())
        phone = "+919876501234"
        api.post("/v1/auth/otp/request", json={"phone": phone})
        token = api.post("/v1/auth/otp/verify", json={"phone": phone, "code": texts[-1].split()[0]}).json()["token"]
        asha = {"Authorization": f"Bearer {token}"}
        r = api.post(
            "/v1/drops",
            json={
                "title": "Asha's book swap",
                "category": "Meetups",
                "starts_at": "2099-01-01T10:00:00+05:30",
                "venue_id": world.venues["toit"],
            },
            headers=asha,
        )
        api.put(f"/v1/events/{world.events['indie_gig']}/signals/going", headers=asha)
        ben = seed.user("Ben")
        responses = [
            api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "any"}, headers=ben.headers),
            api.get(f"/v1/events/{world.events['indie_gig']}", headers=ben.headers),
            api.get("/v1/me", headers=asha),
            api.get("/v1/me/saved", headers=ben.headers),
            api.get("/v1/venues/search", params={"q": "toit"}),
            r,
        ]
        for resp in responses:
            assert "98765" not in resp.text
            assert "phone" not in resp.text.lower()

    def test_going_lists_show_counts_not_people(self, api, seed, world):
        body = api.get(f"/v1/events/{world.events['indie_gig']}").json()
        assert body["going_count"] == 3
        assert "Goer" not in json.dumps(body)  # the seeded goers' names


class TestTonightCache:
    @pytest.fixture
    def redis(self):
        r = fakeredis.FakeRedis()
        cache.set_client(r)
        return r

    def test_tonight_results_are_cached_for_60_seconds(self, api, world, redis):
        api.get("/v1/events", params={"bbox": CITY_BBOX})
        keys = redis.keys("irl:events:tonight:*")
        assert len(keys) == 1
        assert 0 < redis.ttl(keys[0]) <= 60

    def test_other_windows_and_near_are_not_cached(self, api, world, redis):
        api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "weekend"})
        api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "any"})
        api.get("/v1/events", params={"bbox": CITY_BBOX, "near": NEAR})
        assert redis.keys("*") == []

    def test_a_nearby_pan_shares_a_tile(self, api, world, redis):
        api.get("/v1/events", params={"bbox": "77.6012,12.9512,77.6588,12.9988"})
        api.get("/v1/events", params={"bbox": "77.6013,12.9513,77.6587,12.9987"})
        assert len(redis.keys("*")) == 1

    def test_cached_answers_match_the_database(self, api, world, redis):
        first = api.get("/v1/events", params={"bbox": CITY_BBOX}).json()
        cache.set_client(None)
        fresh = api.get("/v1/events", params={"bbox": CITY_BBOX}).json()
        cache.set_client(redis)
        cached = api.get("/v1/events", params={"bbox": CITY_BBOX}).json()
        assert (
            [e["id"] for e in first["events"]]
            == [e["id"] for e in fresh["events"]]
            == [e["id"] for e in cached["events"]]
        )

    def test_one_persons_going_is_not_cached_for_another(self, api, seed, world, redis):
        asha, ben = seed.user("Asha"), seed.user("Ben")
        api.put(f"/v1/events/{world.events['indie_gig']}/signals/going", headers=asha.headers)
        api.get("/v1/events", params={"bbox": CITY_BBOX}, headers=asha.headers)
        for e in api.get("/v1/events", params={"bbox": CITY_BBOX}, headers=ben.headers).json()["events"]:
            assert e["me"] == {"going": False, "saved": False}

    def test_redis_being_down_does_not_break_the_map(self, api, world):
        import redis as redis_lib

        cache.set_client(redis_lib.Redis(host="127.0.0.1", port=1, socket_timeout=0.1, socket_connect_timeout=0.1))
        r = api.get("/v1/events", params={"bbox": CITY_BBOX})
        assert r.status_code == 200
        assert r.json()["events"]

    @pytest.mark.bug
    @pytest.mark.xfail(
        strict=True,
        reason="Bug: an event taken down by flags keeps showing on the Tonight map for up to 60 seconds, "
        "because the cache is not cleared when an event's status changes (Screen 1 AC4).",
    )
    def test_a_flagged_event_leaves_the_map_at_once(self, api, seed, world, redis):
        gig = world.events["indie_gig"]
        assert gig in [e["id"] for e in api.get("/v1/events", params={"bbox": CITY_BBOX}).json()["events"]]
        for name in "ABC":
            api.post(f"/v1/events/{gig}/flags", json={"reason": "unsafe"}, headers=seed.user(name).headers)
        assert seed.status_of(gig) == "flagged"
        shown = [e["id"] for e in api.get("/v1/events", params={"bbox": CITY_BBOX}).json()["events"]]
        assert gig not in shown
