"""Geocoding (open question Q3, Athul's pick: Google Places only).

Uses the Places API (New) Text Search, restricted to the Bengaluru box. The API key stays on the
server and is never sent to the app. Shared with the Pipeline agent's venue matching (P4).
"""

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)

PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = "places.id,places.displayName,places.formattedAddress,places.location,places.addressComponents"
LOCALITY_TYPES = ("sublocality_level_1", "sublocality", "neighborhood", "sublocality_level_2")


@dataclass
class Place:
    ref: str
    name: str
    address: str | None
    locality: str | None
    lng: float
    lat: float


class Geocoder(Protocol):
    def search(self, query: str, near: tuple[float, float] | None = None, limit: int = 10) -> list[Place]: ...


class NoGeocoder:
    """Used when no Google Places key is set: returns nothing."""

    def search(self, query, near=None, limit=10):
        return []


class GooglePlacesGeocoder:
    def __init__(self, api_key: str, timeout: float, transport: httpx.BaseTransport | None = None):
        self.api_key = api_key
        self.timeout = timeout
        self.transport = transport

    def search(self, query: str, near: tuple[float, float] | None = None, limit: int = 10) -> list[Place]:
        # The Places API takes a location restriction or a bias, not both; the city box wins, and
        # results are re-sorted by distance from `near` by the caller.
        s = get_settings()
        body: dict = {
            "textQuery": query,
            "pageSize": min(max(limit, 1), 20),
            "languageCode": "en",
            "regionCode": "IN",
            "locationRestriction": {
                "rectangle": {
                    "low": {"latitude": s.city_min_lat, "longitude": s.city_min_lng},
                    "high": {"latitude": s.city_max_lat, "longitude": s.city_max_lng},
                }
            },
        }
        headers = {"X-Goog-Api-Key": self.api_key, "X-Goog-FieldMask": FIELD_MASK}
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                resp = client.post(PLACES_URL, json=body, headers=headers)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            log.warning("Google Places search failed: %s", e)
            return []
        out = []
        for p in resp.json().get("places", []):
            loc = p.get("location") or {}
            if "longitude" not in loc or "latitude" not in loc:
                continue
            if not s.in_city(loc["longitude"], loc["latitude"]):
                continue
            out.append(
                Place(
                    ref=p.get("id", ""),
                    name=(p.get("displayName") or {}).get("text", ""),
                    address=p.get("formattedAddress"),
                    locality=_locality(p.get("addressComponents") or []),
                    lng=loc["longitude"],
                    lat=loc["latitude"],
                )
            )
        return out[:limit]


def _locality(components: list[dict]) -> str | None:
    for wanted in LOCALITY_TYPES:
        for c in components:
            if wanted in c.get("types", []):
                return c.get("longText") or c.get("shortText")
    return None


_override: Geocoder | None = None


def set_geocoder(g: Geocoder | None) -> None:
    global _override
    _override = g


def get_geocoder() -> Geocoder:
    if _override is not None:
        return _override
    s = get_settings()
    if not s.google_places_api_key:
        return NoGeocoder()
    return GooglePlacesGeocoder(s.google_places_api_key, s.geocoder_timeout_seconds)
