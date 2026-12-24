"""B6: signals (going, saved, confirm), flags, and the saved list."""

from datetime import timedelta

from fastapi import APIRouter, Depends, Path
from sqlalchemy import Connection, text

from .. import clock, ids
from ..auth.tokens import CurrentUser, required_user
from ..config import get_settings
from ..db import get_db
from ..errors import bad_input, conflict, not_found, rate_limited
from ..schemas import ErrorOut, FlagIn, FlagOut, MeDetail, SavedList, SignalOut, SignalType
from ..services import lifecycle, presenters, ranking
from .events import load_event, visible_to

router = APIRouter(tags=["signals"])

ERRORS = {
    400: {"model": ErrorOut},
    401: {"model": ErrorOut},
    404: {"model": ErrorOut},
    409: {"model": ErrorOut},
    429: {"model": ErrorOut},
}


def _recount_going(conn: Connection, event_id) -> int:
    """going_count always equals the number of going signals."""
    return conn.execute(
        text(
            "UPDATE events SET going_count = (SELECT count(*) FROM signals WHERE event_id = :id "
            "AND type = 'going'), updated_at = :now WHERE id = :id RETURNING going_count"
        ),
        {"id": event_id, "now": clock.now()},
    ).scalar_one()


def _out(conn: Connection, user: CurrentUser, event_id, going_count: int) -> SignalOut:
    me = presenters.my_signals(conn, user.id, [event_id])[event_id]
    return SignalOut(going_count=going_count, me=MeDetail(**me))


@router.put("/v1/events/{id}/signals/{type}", response_model=SignalOut, responses=ERRORS)
def put_signal(
    event_id: str = Path(..., alias="id"),
    type: SignalType = Path(...),
    user: CurrentUser = Depends(required_user),
    conn: Connection = Depends(get_db),
):
    row = load_event(conn, event_id, lock=True)
    if row is None:
        raise not_found()
    if type == SignalType.confirm:
        # Confirm is how pending drops reach the map, so it works on pending events by id.
        if row.status != "pending":
            raise conflict("not_pending", "Only pending events can be confirmed.")
        if row.dropped_by == user.id:
            raise conflict("own_event", "You can't confirm an event you dropped.")
    elif not visible_to(row, user):
        raise not_found()
    inserted = conn.execute(
        text(
            "INSERT INTO signals (user_id, event_id, type, created_at) VALUES (:u, :e, :t, :now) ON CONFLICT DO NOTHING"
        ),
        {"u": user.id, "e": row.id, "t": type.value, "now": clock.now()},
    ).rowcount
    going = _recount_going(conn, row.id) if type == SignalType.going else row.going_count
    if inserted:
        lifecycle.after_signal(conn, row.id, type.value)
    return _out(conn, user, row.id, going)


@router.delete("/v1/events/{id}/signals/{type}", response_model=SignalOut, responses=ERRORS)
def delete_signal(
    event_id: str = Path(..., alias="id"),
    type: SignalType = Path(...),
    user: CurrentUser = Depends(required_user),
    conn: Connection = Depends(get_db),
):
    if type == SignalType.confirm:
        raise bad_input("A confirm can't be removed.", "confirm_permanent")
    row = load_event(conn, event_id, lock=True)
    if row is None or not visible_to(row, user):
        raise not_found()
    conn.execute(
        text("DELETE FROM signals WHERE user_id = :u AND event_id = :e AND type = :t"),
        {"u": user.id, "e": row.id, "t": type.value},
    )
    going = _recount_going(conn, row.id) if type == SignalType.going else row.going_count
    return _out(conn, user, row.id, going)


@router.post("/v1/events/{id}/flags", status_code=201, response_model=FlagOut, responses=ERRORS)
def flag_event(
    body: FlagIn,
    event_id: str = Path(..., alias="id"),
    user: CurrentUser = Depends(required_user),
    conn: Connection = Depends(get_db),
):
    s = get_settings()
    row = load_event(conn, event_id, lock=True)
    if row is None or not visible_to(row, user):
        raise not_found()
    now = clock.now()
    today = conn.execute(
        text("SELECT count(*) FROM flags WHERE user_id = :u AND created_at > :since"),
        {"u": user.id, "since": now - timedelta(days=1)},
    ).scalar_one()
    if today >= s.max_flags_per_day:
        raise rate_limited("You've sent a lot of flags today. Try again tomorrow.")
    inserted = conn.execute(
        text(
            "INSERT INTO flags (user_id, event_id, reason, note, created_at) VALUES (:u, :e, :r, :n, :now) "
            "ON CONFLICT DO NOTHING"
        ),
        {"u": user.id, "e": row.id, "r": body.reason.value, "n": body.note, "now": now},
    ).rowcount
    if not inserted:
        raise conflict("already_flagged", "You've already flagged this event.")
    lifecycle.after_flag(conn, row.id)
    return FlagOut(event_id=ids.encode("event", row.id), reason=body.reason)


@router.get("/v1/me/saved", response_model=SavedList, responses={401: {"model": ErrorOut}})
def saved(user: CurrentUser = Depends(required_user), conn: Connection = Depends(get_db)):
    """Saved events, soonest first. Ended and flagged events drop off."""
    s = get_settings()
    rows = conn.execute(
        text(f"""
            SELECT e.id, e.title, e.category::text AS category, e.vibe, e.starts_at, e.ends_at,
                   ST_X(CAST(v.location AS geometry)) AS lng, ST_Y(CAST(v.location AS geometry)) AS lat,
                   v.locality, e.going_count, e.trust_score, 0.0 AS rank
            FROM signals sg
            JOIN events e ON e.id = sg.event_id
            JOIN venues v ON v.id = e.venue_id
            WHERE sg.user_id = :u AND sg.type = 'saved'
              AND (e.status = 'live' OR (e.status = 'pending' AND e.dropped_by = :u))
              AND {presenters.effective_end_sql(s.default_duration_hours)} > :now
            ORDER BY e.starts_at ASC, e.id
        """),
        {"u": user.id, "now": clock.now()},
    ).all()
    summaries = presenters.summaries(conn, [r.id for r in rows])
    mine = presenters.my_signals(conn, user.id, [r.id for r in rows])
    now = clock.now()
    items = []
    for r in rows:
        item = presenters.list_item_dict(r, summaries[r.id])
        item["rank"] = round(
            ranking.rank_python(
                s, (r.starts_at - now).total_seconds() / 3600, r.going_count, float(r.trust_score), None
            ),
            4,
        )
        item["me"] = presenters.me_list(mine[r.id])
        items.append(item)
    return {"events": items}
