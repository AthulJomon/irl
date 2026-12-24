"""Venue helpers shared by venue search and drops."""

import difflib
import re

from sqlalchemy import Connection, text

from .. import ids
from ..config import get_settings


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", name.lower()).strip()


def similar_names(a: str, b: str) -> bool:
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return False
    return na == nb or na in nb or nb in na or difflib.SequenceMatcher(None, na, nb).ratio() >= 0.8


def find_or_create(
    conn: Connection,
    name: str,
    lng: float,
    lat: float,
    locality: str,
    address: str | None = None,
    geocoder_ref: str | None = None,
):
    """Reuse a venue within 150 m with a similar name, otherwise create one. Returns its uuid."""
    s = get_settings()
    nearby = conn.execute(
        text("""
            SELECT id, name FROM venues
            WHERE ST_DWithin(location, CAST(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326) AS geography), :m)
            ORDER BY ST_Distance(location, CAST(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326) AS geography))
        """),
        {"lng": lng, "lat": lat, "m": s.venue_match_metres},
    ).all()
    for v in nearby:
        if similar_names(v.name, name):
            return v.id
    vid = ids.new_uuid()
    conn.execute(
        text(
            "INSERT INTO venues (id, name, address, locality, location, geocoder_ref) VALUES "
            "(:id, :n, :a, :l, CAST(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326) AS geography), :g)"
        ),
        {"id": vid, "n": name, "a": address, "l": locality, "lng": lng, "lat": lat, "g": geocoder_ref},
    )
    return vid
