import json

import httpx

from irl_api.services import geocoder
from irl_api.services.geocoder import GooglePlacesGeocoder, Place

from .conftest import INDIRANAGAR, KORAMANGALA


class FakeGeocoder:
    def __init__(self, places):
        self.places = places
        self.calls = []

    def search(self, query, near=None, limit=10):
        self.calls.append(query)
        return list(self.places)[:limit]


def test_known_venues_first_then_geocoder(client, make):
    make.venue(name="Toit Brewpub", at=INDIRANAGAR)
    fake = FakeGeocoder(
        [
            Place("g1", "Toit Brewpub", "298 100 Feet Rd", "Indiranagar", INDIRANAGAR[0] + 0.0003, INDIRANAGAR[1]),
            Place("g2", "Toit Taproom Koramangala", "5th Block", "Koramangala", *KORAMANGALA),
        ]
    )
    geocoder.set_geocoder(fake)
    r = client.get("/v1/venues/search", params={"q": "toit"})
    assert r.status_code == 200
    venues = r.json()["venues"]
    assert [v["source"] for v in venues] == ["irl", "geocoder"]
    assert venues[0]["venue_id"].startswith("ven_")
    assert "venue_id" not in venues[1]  # geocoder results have no irl id yet
    assert venues[1]["name"] == "Toit Taproom Koramangala"
    assert venues[1]["location"] == {"lng": KORAMANGALA[0], "lat": KORAMANGALA[1]}


def test_venue_search_validation(client):
    assert client.get("/v1/venues/search", params={"q": "a"}).status_code == 400
    assert client.get("/v1/venues/search").status_code == 400


def test_at_most_ten(client, make):
    for i in range(12):
        make.venue(name=f"Cafe {i}", at=(77.60 + i * 0.002, 12.97))
    geocoder.set_geocoder(FakeGeocoder([Place("g", "Cafe X", None, None, 77.6, 12.97)]))
    assert len(client.get("/v1/venues/search", params={"q": "cafe"}).json()["venues"]) == 10


def test_google_places_client_keeps_key_server_side_and_city_only():
    seen = {}

    def handler(request: httpx.Request):
        seen["key"] = request.headers.get("X-Goog-Api-Key")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "places": [
                    {
                        "id": "p1",
                        "displayName": {"text": "Toit"},
                        "formattedAddress": "100 Feet Rd",
                        "location": {"latitude": 12.9790, "longitude": 77.6408},
                        "addressComponents": [
                            {"longText": "Indiranagar", "types": ["sublocality_level_1", "sublocality"]}
                        ],
                    },
                    {
                        "id": "p2",
                        "displayName": {"text": "Toit Mumbai"},
                        "formattedAddress": "Mumbai",
                        "location": {"latitude": 19.0, "longitude": 72.8},
                    },
                ]
            },
        )

    g = GooglePlacesGeocoder("server-key", 2.0, transport=httpx.MockTransport(handler))
    (p,) = g.search("toit")
    assert p == Place("p1", "Toit", "100 Feet Rd", "Indiranagar", 77.6408, 12.9790)
    assert seen["key"] == "server-key"
    assert "rectangle" in seen["body"]["locationRestriction"]


def test_google_places_failure_returns_nothing():
    g = GooglePlacesGeocoder("k", 1.0, transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    assert g.search("toit") == []


def test_no_key_means_no_geocoder(client, make):
    make.venue(name="Toit")
    assert isinstance(geocoder.get_geocoder(), geocoder.NoGeocoder)
    assert [v["source"] for v in client.get("/v1/venues/search", params={"q": "toit"}).json()["venues"]] == ["irl"]
