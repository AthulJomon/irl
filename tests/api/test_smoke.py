"""The service is up and the fixture set loads."""

from .conftest import CITY_BBOX, events_in


def test_health_is_ok(api):
    r = api.get("/v1/health")
    assert r.status_code == 200


def test_fixture_set_has_every_status(world, seed):
    statuses = {seed.status_of(e) for e in world.events.values()}
    assert statuses == {"live", "pending", "ended", "flagged"}


def test_fixture_set_covers_the_five_neighbourhoods(seed, world):
    localities = seed.scalar("SELECT array_agg(DISTINCT locality ORDER BY locality) FROM venues")
    assert localities == ["Church Street", "HSR Layout", "Indiranagar", "Koramangala", "Malleshwaram"]


def test_map_lists_fixture_events(api, world):
    assert events_in(api.get("/v1/events", params={"bbox": CITY_BBOX}))
