"""Event listings from partner feeds: a calendar (.ics), a page's schema.org Event data, or JSON.

Listing sites and hosts that agree to share their listings give us a feed URL. We read only that
feed, never other pages of the site. Source config:
``{"feed_url": "https://.../events.ics", "format": "ics" | "jsonld" | "json"}``
(``json`` is a list of objects with title, starts_at, ends_at, venue, locality, price_inr, url, image).

Each listing becomes one raw post whose text spells out the fields, so stage 3 reads listings and
social posts the same way.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

import httpx
from irl_api.clock import IST

from .base import CollectedPost, CollectorError, NotConfigured, Source


def _when(dt: datetime | None) -> str:
    if not dt:
        return ""
    dt = dt.astimezone(IST)
    return dt.strftime("%A %d %b %Y, %I:%M %p").replace(" 0", " ")


def listing_text(title, starts, ends, venue, locality, price, description) -> str:
    lines = [title or ""]
    if starts:
        lines.append(f"When: {_when(starts)}" + (f" to {_when(ends)}" if ends else ""))
    if venue or locality:
        lines.append("Where: " + ", ".join(p for p in (venue, locality) if p))
    if price is not None:
        lines.append("Entry: free" if price == 0 else f"Tickets from Rs {price}")
    if description:
        lines.append(re.sub(r"\s+", " ", description).strip()[:1500])
    return "\n".join(lines)


# ---------- iCalendar ----------


def _unfold(ics: str) -> list[str]:
    out: list[str] = []
    for line in ics.replace("\r\n", "\n").split("\n"):
        if line.startswith((" ", "\t")) and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return out


def _ics_dt(value: str, params: str) -> datetime | None:
    value = value.strip()
    try:
        if value.endswith("Z"):
            return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        if "T" in value:
            return datetime.strptime(value, "%Y%m%dT%H%M%S").replace(tzinfo=IST)  # floating or TZID: city time
        return datetime.strptime(value, "%Y%m%d").replace(hour=19, tzinfo=IST)
    except ValueError:
        return None


def _ics_text(v: str) -> str:
    return v.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def parse_ics(ics: str) -> list[dict]:
    events, cur = [], None
    for line in _unfold(ics):
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT" and cur is not None:
            events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key, value = line.split(":", 1)
            name, _, params = key.partition(";")
            name = name.upper()
            if name in ("DTSTART", "DTEND"):
                cur[name] = _ics_dt(value, params)
            elif name in ("UID", "SUMMARY", "LOCATION", "DESCRIPTION", "URL"):
                cur[name] = _ics_text(value)
    return events


# ---------- schema.org JSON-LD ----------

_LD = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)


def jsonld_events(html_text: str) -> list[dict]:
    out = []
    for block in _LD.findall(html_text):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop()
            if not isinstance(item, dict):
                continue
            if "@graph" in item:
                stack.extend(item["@graph"])
            t = item.get("@type")
            types = t if isinstance(t, list) else [t]
            if any(isinstance(x, str) and x.endswith("Event") for x in types):
                out.append(item)
    return out


def _iso(v) -> datetime | None:
    if not v or not isinstance(v, str):
        return None
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=IST)


def _ld_price(offers) -> int | None:
    offers = offers if isinstance(offers, list) else [offers] if offers else []
    prices = []
    for o in offers:
        try:
            prices.append(int(float(o.get("price"))))
        except (TypeError, ValueError, AttributeError):
            pass
    return min(prices) if prices else None


def jsonld_to_fields(ev: dict) -> dict:
    loc = ev.get("location") or {}
    loc = loc[0] if isinstance(loc, list) and loc else loc
    addr = loc.get("address") if isinstance(loc, dict) else None
    locality = None
    if isinstance(addr, dict):
        locality = (
            addr.get("addressLocality") if addr.get("addressLocality") not in ("Bengaluru", "Bangalore") else None
        )
        locality = locality or addr.get("streetAddress")
    image = ev.get("image")
    image = image[0] if isinstance(image, list) and image else image
    if isinstance(image, dict):
        image = image.get("url")
    return {
        "id": ev.get("@id") or ev.get("url") or ev.get("name"),
        "title": ev.get("name"),
        "starts": _iso(ev.get("startDate")),
        "ends": _iso(ev.get("endDate")),
        "venue": loc.get("name") if isinstance(loc, dict) else None,
        "locality": locality,
        "price": _ld_price(ev.get("offers")),
        "description": ev.get("description"),
        "url": ev.get("url"),
        "image": image if isinstance(image, str) else None,
    }


class ListingCollector:
    platform = "listing"

    def fetch(self, source: Source, client: httpx.Client) -> list[CollectedPost]:
        url = source.config.get("feed_url")
        if not url:
            raise NotConfigured("source config needs feed_url (a feed the partner agreed to share)")
        fmt = source.config.get("format", "ics")
        r = client.get(url, headers={"User-Agent": "irl-events/0.1 (partner feed reader)"})
        r.raise_for_status()
        if fmt == "ics":
            items = [
                {
                    "id": e.get("UID") or f"{e.get('SUMMARY')}-{e.get('DTSTART')}",
                    "title": e.get("SUMMARY"),
                    "starts": e.get("DTSTART"),
                    "ends": e.get("DTEND"),
                    "venue": e.get("LOCATION"),
                    "locality": None,
                    "price": None,
                    "description": e.get("DESCRIPTION"),
                    "url": e.get("URL"),
                    "image": None,
                }
                for e in parse_ics(r.text)
            ]
        elif fmt == "jsonld":
            items = [jsonld_to_fields(e) for e in jsonld_events(r.text)]
        elif fmt == "json":
            items = [
                {
                    "id": e.get("id") or e.get("url") or e.get("title"),
                    "title": e.get("title"),
                    "starts": _iso(e.get("starts_at")),
                    "ends": _iso(e.get("ends_at")),
                    "venue": e.get("venue"),
                    "locality": e.get("locality"),
                    "price": e.get("price_inr"),
                    "description": e.get("description"),
                    "url": e.get("url"),
                    "image": e.get("image"),
                }
                for e in r.json()
            ]
        else:
            raise CollectorError(f"unknown listing format {fmt!r}")
        return [
            CollectedPost(
                external_id=str(i["id"])[:300],
                text=listing_text(
                    i["title"], i["starts"], i["ends"], i["venue"], i["locality"], i["price"], i["description"]
                ),
                url=i["url"],
                image_urls=[i["image"]] if i["image"] else [],
                posted_at=None,
            )
            for i in items
            if i["title"]
        ]
