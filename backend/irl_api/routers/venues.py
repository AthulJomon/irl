"""B8: venue search. Known irl. venues first, then Google Places results, Bengaluru only."""

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Connection, text

from .. import ids
from ..db import get_db
from ..schemas import ErrorOut, Location, VenueSearch, VenueSearchItem
from ..services import geocoder
from ..services.venues import similar_names
from .params import parse_point

router = APIRouter(prefix="/v1/venues", tags=["venues"])
MAX_RESULTS = 10


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lng1, lat1, lng2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


@router.get(
    "/search", response_model=VenueSearch, response_model_exclude_unset=True, responses={400: {"model": ErrorOut}}
)
def search_venues(
    q: str = Query(..., min_length=2, max_length=100),
    near: str | None = Query(None, description="lng,lat to sort nearer venues first. Never stored."),
    conn: Connection = Depends(get_db),
):
    near_pt = parse_point(near)
    q = q.strip()
    pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    order = "v.name"
    params: dict = {"q": pattern, "lim": MAX_RESULTS}
    if near_pt:
        order = "ST_Distance(v.location, CAST(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326) AS geography))"
        params.update(lng=near_pt[0], lat=near_pt[1])
    rows = conn.execute(
        text(f"""
            SELECT v.id, v.name, v.address, v.locality, v.geocoder_ref,
                   ST_X(CAST(v.location AS geometry)) AS lng, ST_Y(CAST(v.location AS geometry)) AS lat
            FROM venues v
            WHERE v.name ILIKE :q OR v.locality ILIKE :q
            ORDER BY {order}
            LIMIT :lim
        """),
        params,
    ).all()
    out = [
        VenueSearchItem(
            venue_id=ids.encode("venue", r.id),
            name=r.name,
            address=r.address,
            locality=r.locality,
            location=Location(lng=r.lng, lat=r.lat),
            source="irl",
        )
        for r in rows
    ]
    if len(out) < MAX_RESULTS:
        known_refs = {r.geocoder_ref for r in rows if r.geocoder_ref}
        places = geocoder.get_geocoder().search(q, near_pt, MAX_RESULTS)
        if near_pt:
            places.sort(key=lambda p: _km(near_pt, (p.lng, p.lat)))
        for p in places:
            if len(out) >= MAX_RESULTS:
                break
            if p.ref and p.ref in known_refs:
                continue
            if any(similar_names(p.name, r.name) and _km((p.lng, p.lat), (r.lng, r.lat)) < 0.15 for r in rows):
                continue
            out.append(
                VenueSearchItem(
                    name=p.name,
                    address=p.address,
                    locality=p.locality,
                    location=Location(lng=p.lng, lat=p.lat),
                    source="geocoder",
                )
            )
    # venue_id is left out for geocoder results ("venue_id"? in the contract)
    return {"venues": [v.model_dump(mode="json", exclude_unset=True) for v in out]}
