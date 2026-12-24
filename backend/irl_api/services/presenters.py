"""Turn database rows into API shapes: source summaries, crowd bands, list items and details."""

from collections import defaultdict

from sqlalchemy import Connection, text

from .. import ids
from ..schemas import (
    EventDetail,
    EventListItem,
    Location,
    MeDetail,
    MeListItem,
    SourceGroup,
    VenueOut,
    Verification,
    ist,
)

PLATFORM_NAME = {
    "instagram": "Instagram",
    "x": "X",
    "reddit": "Reddit",
    "meetup": "Meetup",
    "listing": "a listing site",
    "telegram": "Telegram",
    "whatsapp": "WhatsApp",
    "user": "irl.",
}

PLATFORM_ITEM = {
    "instagram": ("Instagram post", "Instagram posts"),
    "x": ("post on X", "posts on X"),
    "reddit": ("Reddit post", "Reddit posts"),
    "meetup": ("Meetup listing", "Meetup listings"),
    "listing": ("event listing", "event listings"),
    "telegram": ("Telegram forward", "Telegram forwards"),
    "whatsapp": ("WhatsApp forward", "WhatsApp forwards"),
    "user": ("drop by a local", "drops by locals"),
}


def crowd(going_count: int) -> str:
    """Q17 default: Crowd is derived from going count bands (no crowd data in the model)."""
    if going_count >= 150:
        return "Packed"
    if going_count >= 50:
        return "Busy"
    if going_count >= 10:
        return "Lively"
    return "Quiet"


def _plural(n: int, pair: tuple[str, str]) -> str:
    return f"{n} {pair[0] if n == 1 else pair[1]}"


def source_summary(platform_counts: dict[str, int], confirms: int = 0) -> str:
    """One line for the map card, e.g. "Found on Instagram · matched 3 posts"."""
    external = {p: n for p, n in platform_counts.items() if p != "user" and n}
    if external:
        names = [PLATFORM_NAME[p] for p, _ in sorted(external.items(), key=lambda kv: (-kv[1], kv[0]))]
        where = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        total = sum(external.values())
        line = f"Found on {where} · matched {total} {'post' if total == 1 else 'posts'}"
        if platform_counts.get("user"):
            line += " · dropped by a local"
        return line
    if platform_counts.get("user"):
        if confirms:
            return f"Dropped by a local · confirmed by {confirms}"
        return "Dropped by a local"
    return "Added by irl."


def mention_counts(conn: Connection, event_ids: list) -> dict:
    if not event_ids:
        return {}
    rows = conn.execute(
        text(
            "SELECT event_id, platform::text AS platform, count(*) AS n FROM source_mentions "
            "WHERE event_id = ANY(:ids) GROUP BY event_id, platform"
        ),
        {"ids": event_ids},
    )
    out: dict = defaultdict(dict)
    for r in rows:
        out[r.event_id][r.platform] = r.n
    return out


def confirm_counts(conn: Connection, event_ids: list) -> dict:
    if not event_ids:
        return {}
    rows = conn.execute(
        text(
            "SELECT event_id, count(*) AS n FROM signals WHERE type = 'confirm' AND event_id = ANY(:ids) "
            "GROUP BY event_id"
        ),
        {"ids": event_ids},
    )
    return {r.event_id: r.n for r in rows}


def my_signals(conn: Connection, user_id, event_ids: list) -> dict:
    """{event_id: {"going": bool, "saved": bool, "confirmed": bool, "flagged": bool}}"""
    out = {eid: {"going": False, "saved": False, "confirmed": False, "flagged": False} for eid in event_ids}
    if not event_ids:
        return out
    for r in conn.execute(
        text("SELECT event_id, type::text AS type FROM signals WHERE user_id = :u AND event_id = ANY(:ids)"),
        {"u": user_id, "ids": event_ids},
    ):
        out[r.event_id]["confirmed" if r.type == "confirm" else r.type] = True
    for r in conn.execute(
        text("SELECT event_id FROM flags WHERE user_id = :u AND event_id = ANY(:ids)"),
        {"u": user_id, "ids": event_ids},
    ):
        out[r.event_id]["flagged"] = True
    return out


def summaries(conn: Connection, event_ids: list) -> dict:
    counts = mention_counts(conn, event_ids)
    confirms = confirm_counts(conn, event_ids)
    return {eid: source_summary(counts.get(eid, {}), confirms.get(eid, 0)) for eid in event_ids}


def list_item_dict(row, summary: str) -> dict:
    """A JSON-ready list item without `me` (that part is per caller, added later)."""
    item = EventListItem(
        id=ids.encode("event", row.id),
        title=row.title,
        category=row.category,
        vibe=row.vibe,
        starts_at=ist(row.starts_at),
        ends_at=ist(row.ends_at),
        location=Location(lng=row.lng, lat=row.lat),
        locality=row.locality,
        going_count=row.going_count,
        trust_score=round(float(row.trust_score), 3),
        rank=round(float(row.rank), 4),
        source_summary=summary,
    )
    return item.model_dump(mode="json", exclude={"me"})


def source_groups(conn: Connection, event_id) -> list[SourceGroup]:
    rows = conn.execute(
        text("""
            SELECT m.platform::text AS platform, m.url, m.seen_at, s.handle
            FROM source_mentions m
            LEFT JOIN raw_posts r ON r.id = m.raw_post_id
            LEFT JOIN sources s ON s.id = r.source_id
            WHERE m.event_id = :id
            ORDER BY m.seen_at DESC
        """),
        {"id": event_id},
    ).all()
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r.platform, {"count": 0, "urls": [], "handles": set(), "last": r.seen_at})
        g["count"] += 1
        if r.url and r.url not in g["urls"] and r.platform != "user":
            g["urls"].append(r.url)
        if r.handle:
            g["handles"].add(r.handle)
        g["last"] = max(g["last"], r.seen_at)
    out = []
    for platform, g in sorted(groups.items(), key=lambda kv: (-kv[1]["count"], kv[0])):
        summary = _plural(g["count"], PLATFORM_ITEM[platform])
        n_handles = len(g["handles"])
        if n_handles > 1:
            summary += f" from {n_handles} accounts"
        out.append(
            SourceGroup(
                platform=platform, count=g["count"], summary=summary, urls=g["urls"], last_seen_at=ist(g["last"])
            )
        )
    return out


def detail(conn: Connection, row, rank: float, distance_km: float | None, me: dict | None) -> EventDetail:
    counts = mention_counts(conn, [row.id]).get(row.id, {})
    confirms = confirm_counts(conn, [row.id]).get(row.id, 0)
    verification = None
    if row.verified_by and row.verified_at:
        verification = Verification(by=row.verified_by, at=ist(row.verified_at))
    return EventDetail(
        id=ids.encode("event", row.id),
        title=row.title,
        category=row.category,
        vibe=row.vibe,
        starts_at=ist(row.starts_at),
        ends_at=ist(row.ends_at),
        location=Location(lng=row.lng, lat=row.lat),
        locality=row.locality,
        going_count=row.going_count,
        trust_score=round(float(row.trust_score), 3),
        rank=round(float(rank), 4),
        source_summary=source_summary(counts, confirms),
        price_inr=row.price_inr,
        crowd=crowd(row.going_count),
        distance_km=round(distance_km, 2) if distance_km is not None else None,
        status=row.status,
        venue=VenueOut(
            id=ids.encode("venue", row.venue_id),
            name=row.venue_name,
            address=row.address,
            locality=row.locality,
            verified_host=row.verified_host_id is not None,
        ),
        sources=source_groups(conn, row.id),
        verification=verification,
        me=MeDetail(**me) if me is not None else None,
    )


def me_list(me: dict) -> dict:
    return MeListItem(going=me["going"], saved=me["saved"]).model_dump()


def effective_end_sql(hours: int) -> str:
    return f"COALESCE(e.ends_at, e.starts_at + interval '{int(hours)} hours')"
