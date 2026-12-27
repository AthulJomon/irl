"""B7: drop an event, by link (preview) or by hand."""

import concurrent.futures
import logging
from datetime import timedelta
from urllib.parse import urlsplit, urlunsplit

from fastapi import APIRouter, Depends, Response
from psycopg.types.json import Jsonb
from sqlalchemy import Connection, text

from .. import clock, ids
from ..auth.tokens import CurrentUser, required_user
from ..config import get_settings
from ..db import get_db
from ..errors import ApiError, bad_input, rate_limited
from ..schemas import Draft, DropIn, DropOut, ErrorOut, Location, PreviewIn, PreviewOut, ist
from ..services import extractor, geocoder, venues

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/drops", tags=["drops"])
ERRORS = {
    400: {"model": ErrorOut},
    401: {"model": ErrorOut},
    422: {"model": ErrorOut, "description": "Could not process"},
    429: {"model": ErrorOut},
}

_pool = concurrent.futures.ThreadPoolExecutor(max_workers=8, thread_name_prefix="drop-preview")

TRACKING_PARAMS = ("utm_", "igsh", "igshid", "fbclid", "si")


def normalise_url(url: str) -> str:
    """Same link, same key: lower-case host, no tracking params or fragment, no trailing slash."""
    parts = urlsplit(url.strip())
    query = "&".join(
        kv
        for kv in parts.query.split("&")
        if kv
        and not any(
            (k := kv.split("=")[0].lower()) == p or (p.endswith("_") and k.startswith(p)) for p in TRACKING_PARAMS
        )
    )
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, query, ""))


def _existing_event(conn: Connection, url: str):
    return conn.execute(text("SELECT event_id FROM source_mentions WHERE url = :u"), {"u": normalise_url(url)}).scalar()


def _draft_from_event(conn: Connection, event_id) -> Draft:
    r = conn.execute(
        text("""SELECT e.title, e.category::text AS category, e.starts_at, e.ends_at, e.price_inr,
                       v.name AS venue_name, v.locality,
                       ST_X(CAST(v.location AS geometry)) AS lng, ST_Y(CAST(v.location AS geometry)) AS lat
                FROM events e JOIN venues v ON v.id = e.venue_id WHERE e.id = :id"""),
        {"id": event_id},
    ).one()
    return Draft(
        title=r.title,
        category=r.category,
        starts_at=ist(r.starts_at),
        ends_at=ist(r.ends_at),
        venue_name=r.venue_name,
        locality=r.locality,
        location=Location(lng=r.lng, lat=r.lat),
        price_inr=r.price_inr,
    )


def _could_not_read() -> ApiError:
    return ApiError(422, "could_not_read", "We couldn't read that link. Fill it in by hand.")


def _extract_and_place(url: str):
    draft = extractor.get_extractor().extract_url(url)
    if draft is None or not draft.is_event:
        return None, None
    place = None
    if draft.venue_name:
        query = f"{draft.venue_name}, {draft.locality}" if draft.locality else draft.venue_name
        found = geocoder.get_geocoder().search(query, None, 1)
        place = found[0] if found else None
    return draft, place


@router.post("/preview", response_model=PreviewOut, responses=ERRORS)
def preview(body: PreviewIn, user: CurrentUser = Depends(required_user), conn: Connection = Depends(get_db)):
    s = get_settings()
    existing = _existing_event(conn, body.url)
    if existing is not None:
        return PreviewOut(
            draft=_draft_from_event(conn, existing), confidence=1.0, existing_event_id=ids.encode("event", existing)
        )
    future = _pool.submit(_extract_and_place, body.url)
    try:
        draft, place = future.result(timeout=s.preview_timeout_seconds)
    except concurrent.futures.TimeoutError as e:
        future.cancel()
        raise _could_not_read() from e
    except Exception as e:  # the extractor is pluggable; any failure means "fill it in by hand"
        log.warning("drop preview failed for a link: %s", e)
        raise _could_not_read() from e
    if draft is None:
        raise _could_not_read()
    category = draft.category if draft.category in ("Music", "Food", "Outdoors", "Art", "Meetups") else None
    return PreviewOut(
        draft=Draft(
            title=draft.title,
            category=category,
            starts_at=ist(draft.starts_at),
            ends_at=ist(draft.ends_at),
            venue_name=place.name if place else draft.venue_name,
            locality=(place.locality if place and place.locality else draft.locality),
            location=Location(lng=place.lng, lat=place.lat) if place else None,
            price_inr=draft.price_inr,
        ),
        confidence=max(0.0, min(1.0, draft.confidence)),
        existing_event_id=None,
    )


@router.post(
    "",
    status_code=201,
    response_model=DropOut,
    responses={
        **ERRORS,
        200: {"model": DropOut, "description": "The link was already on the map; this is the existing event."},
    },
)
def create_drop(
    body: DropIn,
    response: Response,
    user: CurrentUser = Depends(required_user),
    conn: Connection = Depends(get_db),
):
    s = get_settings()
    now = clock.now()

    if body.source_url and not body.source_url.strip().lower().startswith(("https://", "http://")):
        raise bad_input("source_url must be an http(s) link")
    url = normalise_url(body.source_url) if body.source_url else None
    if url:
        existing = _existing_event(conn, url)
        if existing is not None:
            # Dropping the same link twice links to the first event instead of making a duplicate.
            status = conn.execute(text("SELECT status::text FROM events WHERE id = :id"), {"id": existing}).scalar_one()
            response.status_code = 200
            return DropOut(event_id=ids.encode("event", existing), status=status)

    if body.starts_at.tzinfo is None:
        raise bad_input("starts_at needs a time zone, e.g. +05:30")
    starts = body.starts_at
    if starts < now - timedelta(minutes=5):
        raise bad_input("starts_at is in the past", "date_in_past")
    # The day picker offers whole days, so "60 days ahead" is a calendar day in Bengaluru time,
    # not 60 x 24 hours from this minute: any time on day 60 is fine, day 61 is not.
    if starts.astimezone(clock.IST).date() > now.astimezone(clock.IST).date() + timedelta(days=s.drop_max_days_ahead):
        raise bad_input(f"starts_at is more than {s.drop_max_days_ahead} days ahead", "date_too_far")
    if body.ends_at is not None:
        if body.ends_at.tzinfo is None or body.ends_at <= starts:
            raise bad_input("ends_at must be after starts_at, with a time zone")

    dropped_today = conn.execute(
        text("SELECT count(*) FROM events WHERE dropped_by = :u AND created_at > :since"),
        {"u": user.id, "since": now - timedelta(days=1)},
    ).scalar_one()
    if dropped_today >= s.max_drops_per_day:
        raise rate_limited("You've dropped a lot of events today. Try again tomorrow.")

    if body.venue_id:
        venue_uuid = ids.decode("venue", body.venue_id)
        exists = venue_uuid and conn.execute(text("SELECT 1 FROM venues WHERE id = :id"), {"id": venue_uuid}).first()
        if not exists:
            raise bad_input("venue_id is not a known venue", "unknown_venue")
    elif body.venue:
        v = body.venue
        if not s.in_city(v.location.lng, v.location.lat):
            raise bad_input("The place must be in Bengaluru.", "outside_city")
        venue_uuid = venues.find_or_create(
            conn, v.name.strip(), v.location.lng, v.location.lat, v.locality.strip(), v.address
        )
    else:
        raise bad_input("Send venue_id or venue.", "missing_venue")

    event_id = ids.new_uuid()
    conn.execute(
        text("""INSERT INTO events (id, title, category, starts_at, ends_at, venue_id, price_inr, status,
                                    dropped_by, created_at, updated_at)
                VALUES (:id, :t, CAST(:c AS event_category), :s, :e, :v, :p, 'pending', :u, :now, :now)"""),
        {
            "id": event_id,
            "t": body.title.strip(),
            "c": body.category.value,
            "s": starts,
            "e": body.ends_at,
            "v": venue_uuid,
            "p": body.price_inr,
            "u": user.id,
            "now": now,
        },
    )
    conn.execute(
        text("""INSERT INTO source_mentions (id, event_id, platform, url, extracted_json, seen_at)
                VALUES (:id, :e, 'user', :url, :j, :now)"""),
        {
            "id": ids.new_uuid(),
            "e": event_id,
            "url": url,
            "now": now,
            "j": Jsonb(body.model_dump(mode="json", exclude_none=True)),
        },
    )
    return DropOut(event_id=ids.encode("event", event_id), status="pending")
