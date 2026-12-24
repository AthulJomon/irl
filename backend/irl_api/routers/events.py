"""B4 and B5: GET /v1/events (pins for a map view) and GET /v1/events/{id}."""

import math
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import Connection, text

from .. import cache, clock, ids
from ..auth.tokens import CurrentUser, optional_user
from ..config import get_settings
from ..db import get_db
from ..errors import not_found
from ..schemas import Category, ErrorOut, EventDetail, EventList, ist
from ..services import presenters, ranking, windows
from .params import parse_bbox, parse_point

router = APIRouter(prefix="/v1/events", tags=["events"])

# The cache stores the ranked pins for a bbox snapped outward to this grid (about 1.1 km),
# then each request trims to its exact bbox. This is the "by map tile" cache from the spec.
TILE_DEG = 0.01
TILE_KEEP = 1000


def _snap(b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (
        round(math.floor(b[0] / TILE_DEG) * TILE_DEG, 6),
        round(math.floor(b[1] / TILE_DEG) * TILE_DEG, 6),
        round(math.ceil(b[2] / TILE_DEG) * TILE_DEG, 6),
        round(math.ceil(b[3] / TILE_DEG) * TILE_DEG, 6),
    )


def _query(conn, bbox, start, end, categories, q, near, limit) -> list[dict]:
    s = get_settings()
    where = [
        "e.status = 'live'",
        "v.location && CAST(ST_MakeEnvelope(:min_lng, :min_lat, :max_lng, :max_lat, 4326) AS geography)",
        "ST_X(CAST(v.location AS geometry)) BETWEEN :min_lng AND :max_lng",
        "ST_Y(CAST(v.location AS geometry)) BETWEEN :min_lat AND :max_lat",
        "e.starts_at < :w_to",
        f"{presenters.effective_end_sql(s.default_duration_hours)} > :w_from",
    ]
    params = {
        "min_lng": bbox[0],
        "min_lat": bbox[1],
        "max_lng": bbox[2],
        "max_lat": bbox[3],
        "w_from": start,
        "w_to": end,
        "now": clock.now(),
        "limit": limit,
    }
    if categories:
        where.append("e.category::text = ANY(:cats)")
        params["cats"] = categories
    if q:
        where.append("(e.title ILIKE :q OR v.name ILIKE :q)")
        params["q"] = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    if near:
        params["near_lng"], params["near_lat"] = near
    rank = ranking.rank_sql(s, with_distance=near is not None)
    sql = f"""
        SELECT e.id, e.title, e.category::text AS category, e.vibe, e.starts_at, e.ends_at,
               ST_X(CAST(v.location AS geometry)) AS lng, ST_Y(CAST(v.location AS geometry)) AS lat,
               v.locality, e.going_count, e.trust_score, {rank} AS rank
        FROM events e JOIN venues v ON v.id = e.venue_id
        WHERE {" AND ".join(where)}
        ORDER BY rank DESC, e.starts_at ASC, e.id
        LIMIT :limit
    """
    rows = conn.execute(text(sql), params).all()
    summaries = presenters.summaries(conn, [r.id for r in rows])
    return [presenters.list_item_dict(r, summaries[r.id]) for r in rows]


def _in_bbox(item: dict, b) -> bool:
    loc = item["location"]
    return b[0] <= loc["lng"] <= b[2] and b[1] <= loc["lat"] <= b[3]


@router.get("", response_model=EventList, response_model_exclude_unset=True, responses={400: {"model": ErrorOut}})
def list_events(
    bbox: str = Query(..., description="minLng,minLat,maxLng,maxLat", examples=["77.58,12.93,77.68,13.01"]),
    when: str = Query("tonight", pattern="^(tonight|weekend|any)$"),
    category: list[Category] | None = Query(None, description="Repeat for more than one."),
    q: str | None = Query(None, max_length=100, description="Text search on title and venue."),
    near: str | None = Query(None, description="lng,lat for ranking by distance. Never stored."),
    limit: int = Query(200, ge=1, le=500),
    user: CurrentUser | None = Depends(optional_user),
    conn: Connection = Depends(get_db),
):
    s = get_settings()
    box = parse_bbox(bbox)
    near_pt = parse_point(near)
    start, end = windows.window(when, clock.now())
    cats = sorted({c.value for c in category}) if category else []
    q = (q or "").strip() or None

    items: list[dict] | None = None
    if when == "tonight" and near_pt is None:
        tile = _snap(box)
        k = cache.key({"tile": tile, "cats": cats, "q": q})
        cached = cache.get(k)
        if cached is None:
            cached = _query(conn, tile, start, end, cats, q, None, TILE_KEEP)
            cache.put(k, cached, s.events_cache_seconds)
        # cached pins may have started ending since; keep the window honest
        items = [i for i in cached if _in_bbox(i, box) and _still_on(i, start)][:limit]
    if items is None:
        items = _query(conn, box, start, end, cats, q, near_pt, limit)

    if user is not None:
        uuids = [ids.decode("event", i["id"]) for i in items]
        mine = presenters.my_signals(conn, user.id, uuids)
        for i, u in zip(items, uuids, strict=True):
            i["me"] = presenters.me_list(mine[u])
    else:
        for i in items:
            i.pop("me", None)

    return {"events": items, "window": {"from": ist(start), "to": ist(end)}}


def _still_on(item: dict, start) -> bool:
    s = get_settings()
    starts = datetime.fromisoformat(item["starts_at"])
    ends = (
        datetime.fromisoformat(item["ends_at"])
        if item["ends_at"]
        else starts + timedelta(hours=s.default_duration_hours)
    )
    return ends > start


EVENT_ROW_SQL = """
    SELECT e.id, e.title, e.category::text AS category, e.vibe, e.starts_at, e.ends_at, e.price_inr,
           e.trust_score, e.going_count, e.status::text AS status, e.dropped_by, e.verified_by,
           e.verified_at, e.venue_id, v.name AS venue_name, v.address, v.locality, v.verified_host_id,
           ST_X(CAST(v.location AS geometry)) AS lng, ST_Y(CAST(v.location AS geometry)) AS lat
    FROM events e JOIN venues v ON v.id = e.venue_id
    WHERE e.id = :id
"""


def load_event(conn: Connection, event_id: str, *, lock: bool = False):
    uid = ids.decode("event", event_id)
    if uid is None:
        return None
    sql = EVENT_ROW_SQL + (" FOR UPDATE OF e" if lock else "")
    return conn.execute(text(sql), {"id": uid}).first()


def visible_to(row, user: CurrentUser | None) -> bool:
    """Pending and flagged events are hidden, except from the user who dropped them."""
    if row.status in ("live", "ended"):
        return True
    return user is not None and row.dropped_by == user.id


@router.get(
    "/{id}", response_model=EventDetail, response_model_exclude_unset=True, responses={404: {"model": ErrorOut}}
)
def get_event(
    event_id: str = Path(..., alias="id"),
    near: str | None = Query(None, description="lng,lat; adds distance_km. Never stored."),
    user: CurrentUser | None = Depends(optional_user),
    conn: Connection = Depends(get_db),
):
    s = get_settings()
    row = load_event(conn, event_id)
    if row is None or not visible_to(row, user):
        raise not_found()
    near_pt = parse_point(near)
    distance_km = None
    if near_pt is not None:
        distance_km = conn.execute(
            text(
                "SELECT ST_Distance(CAST(ST_SetSRID(ST_MakePoint(:a, :b), 4326) AS geography), "
                "CAST(ST_SetSRID(ST_MakePoint(:c, :d), 4326) AS geography)) / 1000.0"
            ),
            {"a": near_pt[0], "b": near_pt[1], "c": row.lng, "d": row.lat},
        ).scalar_one()
    hours = (row.starts_at - clock.now()).total_seconds() / 3600
    rank = ranking.rank_python(s, hours, row.going_count, float(row.trust_score), distance_km)
    me = presenters.my_signals(conn, user.id, [row.id])[row.id] if user else None
    out = presenters.detail(conn, row, rank, distance_km, me).model_dump(mode="json")
    if near_pt is None:
        out.pop("distance_km")
    if user is None:
        out.pop("me")
    return out
