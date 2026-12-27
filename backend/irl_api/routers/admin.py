"""B11: Phase 0 hand review. Endpoints plus a basic internal page (Q11 default).

Every call needs the X-Admin-Key header set to ADMIN_API_KEY. With no key configured, admin is off.
"""

import hmac
from importlib import resources

from fastapi import APIRouter, Depends, Header, Path, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import Connection, text

from .. import cache, clock, ids
from ..config import get_settings
from ..db import get_db
from ..errors import ApiError, conflict, not_found
from ..schemas import ErrorOut, ist
from ..services import lifecycle

router = APIRouter(prefix="/v1/admin", tags=["admin"])
ERRORS = {401: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}}


def require_admin(x_admin_key: str | None = Header(default=None)) -> None:
    key = get_settings().admin_api_key
    if not key or not x_admin_key or not hmac.compare_digest(key, x_admin_key):
        raise ApiError(401, "not_admin", "Admin key missing or wrong.")


class ReviewItem(BaseModel):
    id: str
    title: str
    category: str
    status: str
    starts_at: str
    ends_at: str | None
    venue_name: str
    locality: str
    trust_score: float
    dropped_by_user: bool
    confirms: int
    flags: int
    flag_reasons: list[str]
    source_urls: list[str]


class ReviewList(BaseModel):
    events: list[ReviewItem]


class VerifyIn(BaseModel):
    by: str = Field("host", pattern="^(host|venue)$")


class AdminActionOut(BaseModel):
    event_id: str
    status: str


@router.get("/events", response_model=ReviewList, dependencies=[Depends(require_admin)], responses=ERRORS)
def review_list(
    status: str = Query("pending", pattern="^(pending|flagged|live|ended)$"),
    limit: int = Query(100, ge=1, le=500),
    conn: Connection = Depends(get_db),
):
    rows = conn.execute(
        text("""
            SELECT e.id, e.title, e.category::text AS category, e.status::text AS status, e.starts_at,
                   e.ends_at, v.name AS venue_name, v.locality, e.trust_score, e.dropped_by,
                   (SELECT count(*) FROM signals s WHERE s.event_id = e.id AND s.type = 'confirm') AS confirms,
                   (SELECT count(*) FROM flags f WHERE f.event_id = e.id) AS flags,
                   COALESCE((SELECT array_agg(DISTINCT f.reason) FROM flags f WHERE f.event_id = e.id), '{}')
                     AS reasons,
                   COALESCE((SELECT array_agg(m.url) FROM source_mentions m
                             WHERE m.event_id = e.id AND m.url IS NOT NULL), '{}') AS urls
            FROM events e JOIN venues v ON v.id = e.venue_id
            WHERE e.status = CAST(:st AS event_status)
            ORDER BY e.starts_at
            LIMIT :lim
        """),
        {"st": status, "lim": limit},
    ).all()
    return {
        "events": [
            ReviewItem(
                id=ids.encode("event", r.id),
                title=r.title,
                category=r.category,
                status=r.status,
                starts_at=ist(r.starts_at).isoformat(),
                ends_at=ist(r.ends_at).isoformat() if r.ends_at else None,
                venue_name=r.venue_name,
                locality=r.locality,
                trust_score=float(r.trust_score),
                dropped_by_user=r.dropped_by is not None,
                confirms=r.confirms,
                flags=r.flags,
                flag_reasons=list(r.reasons),
                source_urls=list(r.urls),
            )
            for r in rows
        ]
    }


def _set_status(conn: Connection, event_id: str, to: str, allowed_from: tuple[str, ...]):
    uid = ids.decode("event", event_id)
    row = (
        uid
        and conn.execute(
            text("SELECT status::text AS status FROM events WHERE id = :id FOR UPDATE"), {"id": uid}
        ).first()
    )
    if not row:
        raise not_found()
    if row.status not in allowed_from:
        raise conflict("wrong_status", f"Event is {row.status}.")
    conn.execute(
        text("UPDATE events SET status = CAST(:s AS event_status), updated_at = :now WHERE id = :id"),
        {"s": to, "id": uid, "now": clock.now()},
    )
    cache.tonight_changed(conn)
    return uid, row.status


@router.post(
    "/events/{id}/approve", response_model=AdminActionOut, dependencies=[Depends(require_admin)], responses=ERRORS
)
def approve(event_id: str = Path(..., alias="id"), conn: Connection = Depends(get_db)):
    """Put a pending or flagged event on the map. A user drop earns its dropper a scout point."""
    uid, was = _set_status(conn, event_id, "live", ("pending", "flagged"))
    # The flags it has now count as reviewed, so the flag threshold only counts newer flags.
    conn.execute(text("UPDATE events SET reviewed_at = :now WHERE id = :id"), {"now": clock.now(), "id": uid})
    s = get_settings()
    if was == "pending":
        conn.execute(
            text(
                "UPDATE users SET scout_points = scout_points + :p WHERE id = "
                "(SELECT dropped_by FROM events WHERE id = :id)"
            ),
            {"p": s.scout_points_per_live_drop, "id": uid},
        )
    return AdminActionOut(event_id=event_id, status="live")


@router.post(
    "/events/{id}/reject", response_model=AdminActionOut, dependencies=[Depends(require_admin)], responses=ERRORS
)
def reject(event_id: str = Path(..., alias="id"), conn: Connection = Depends(get_db)):
    """Keep an event off the map. The schema has no 'rejected' status, so it becomes flagged."""
    _set_status(conn, event_id, "flagged", ("pending", "live"))
    return AdminActionOut(event_id=event_id, status="flagged")


@router.post(
    "/events/{id}/verify", response_model=AdminActionOut, dependencies=[Depends(require_admin)], responses=ERRORS
)
def verify(body: VerifyIn, event_id: str = Path(..., alias="id"), conn: Connection = Depends(get_db)):
    """Record that the host or venue confirmed the event. A pending user drop goes live."""
    uid = ids.decode("event", event_id)
    row = (
        uid
        and conn.execute(
            text(
                "UPDATE events SET verified_by = :b, verified_at = :now, updated_at = :now WHERE id = :id RETURNING id"
            ),
            {"b": body.by, "now": clock.now(), "id": uid},
        ).first()
    )
    if not row:
        raise not_found()
    lifecycle.after_verify(conn, uid)
    status = conn.execute(text("SELECT status::text FROM events WHERE id = :id"), {"id": uid}).scalar_one()
    return AdminActionOut(event_id=event_id, status=status)


@router.get("", response_class=HTMLResponse, include_in_schema=False)
def admin_page():
    """The internal review page. It asks for the admin key and calls the endpoints above."""
    return resources.files("irl_api.static").joinpath("admin.html").read_text()
