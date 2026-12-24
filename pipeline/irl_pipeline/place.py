"""P4: venue geocoding and matching. Bengaluru only, Google Places only (Q3, Athul's pick).

Order, to keep geocoder calls (which cost money) down:
1. A known venue with a similar name in the same locality is reused without a geocoder call.
2. Otherwise "venue, locality, Bengaluru" goes to Google Places, restricted to the city box.
3. The result goes through the API's own find_or_create, which reuses any venue within 150 m with a
   similar name, so the API and the pipeline match venues the same way.
No result means the post is kept as ``unplaced`` for hand review rather than pinned in a guessed spot.
"""

from __future__ import annotations

from irl_api.config import get_settings
from irl_api.services import geocoder as geo
from irl_api.services import venues
from irl_api.services.extractor import ExtractedDraft
from sqlalchemy import Connection, text


def known_venue(conn: Connection, name: str, locality: str | None):
    rows = conn.execute(
        text("""SELECT id, name FROM venues
                WHERE (CAST(:loc AS text) IS NULL OR lower(locality) = lower(CAST(:loc AS text)))
                  AND lower(name) LIKE '%' || lower(:first) || '%'
                LIMIT 50"""),
        {"loc": locality, "first": name.split()[0] if name.split() else name},
    ).all()
    for r in rows:
        if venues.similar_names(r.name, name):
            return r.id
    return None


def place_draft(conn: Connection, draft: ExtractedDraft, geocoder: geo.Geocoder | None = None):
    """Return a venue uuid for the draft, or None when it cannot be placed in Bengaluru."""
    if not draft.venue_name:
        return None
    found = known_venue(conn, draft.venue_name, draft.locality)
    if found:
        return found
    g = geocoder or geo.get_geocoder()
    query = ", ".join(p for p in (draft.venue_name, draft.locality, "Bengaluru") if p)
    places = g.search(query, None, 1)
    s = get_settings()
    place = next((p for p in places if s.in_city(p.lng, p.lat)), None)
    if place is None:
        return None
    return venues.find_or_create(
        conn,
        place.name or draft.venue_name,
        place.lng,
        place.lat,
        place.locality or draft.locality or "Bengaluru",
        place.address,
        place.ref or None,
    )
