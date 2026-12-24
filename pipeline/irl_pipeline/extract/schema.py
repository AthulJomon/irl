"""The fixed JSON shape every extractor returns (spec: "a fixed JSON schema"), and its checker.

A model's reply is only used after ``parse_draft`` accepts it, so a bad reply can never reach the
database. The bake-off counts how often each model's reply passes this check ("valid JSON").
"""

from __future__ import annotations

from datetime import datetime

from irl_api.clock import IST
from irl_api.services.extractor import ExtractedDraft

CATEGORIES = ("Music", "Food", "Outdoors", "Art", "Meetups")

DRAFT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "is_event": {"type": "boolean", "description": "true only for one specific upcoming event people can go to"},
        "title": {"type": ["string", "null"], "description": "short event name, no emoji or hashtags"},
        "category": {"type": ["string", "null"], "enum": [*CATEGORIES, None]},
        "starts_at": {
            "type": ["string", "null"],
            "description": "ISO 8601 local time with +05:30, e.g. 2026-12-26T19:30:00+05:30",
        },
        "ends_at": {"type": ["string", "null"], "description": "ISO 8601 with +05:30, or null if not stated"},
        "venue_name": {"type": ["string", "null"]},
        "locality": {"type": ["string", "null"], "description": "Bengaluru neighbourhood, e.g. Indiranagar"},
        "price_inr": {"type": ["integer", "null"], "description": "cheapest ticket in rupees; 0 if free"},
        "vibe": {"type": ["string", "null"], "description": "one or two words, e.g. Chill, Buzzing, Family"},
        "confidence": {"type": "number", "description": "0 to 1: how sure you are of the date, time and place"},
    },
    "required": [
        "is_event",
        "title",
        "category",
        "starts_at",
        "ends_at",
        "venue_name",
        "locality",
        "price_inr",
        "vibe",
        "confidence",
    ],
    "additionalProperties": False,
}


class InvalidDraft(ValueError):
    """The reply did not match the schema."""


def _dt(value, field: str) -> datetime | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise InvalidDraft(f"{field} must be a string")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as e:
        raise InvalidDraft(f"{field} is not ISO 8601: {value!r}") from e
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)  # the prompt asks for Bengaluru time
    return dt.astimezone(IST)


def _str(value, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidDraft(f"{field} must be a string or null")
    value = value.strip()
    return value or None


def parse_draft(data) -> ExtractedDraft:
    """Check one reply against DRAFT_SCHEMA and turn it into a draft. Raises InvalidDraft."""
    if not isinstance(data, dict):
        raise InvalidDraft("reply is not a JSON object")
    missing = [k for k in DRAFT_SCHEMA["required"] if k not in data]
    if missing:
        raise InvalidDraft(f"missing fields: {', '.join(missing)}")
    extra = set(data) - set(DRAFT_SCHEMA["properties"])
    if extra:
        raise InvalidDraft(f"unexpected fields: {', '.join(sorted(extra))}")
    if not isinstance(data["is_event"], bool):
        raise InvalidDraft("is_event must be true or false")
    category = data["category"]
    if category is not None and category not in CATEGORIES:
        raise InvalidDraft(f"category {category!r} is not one of {CATEGORIES}")
    price = data["price_inr"]
    if price is not None:
        if isinstance(price, bool) or not isinstance(price, int | float) or price < 0 or price != int(price):
            raise InvalidDraft("price_inr must be a whole number of rupees or null")
        price = int(price)
    conf = data["confidence"]
    if isinstance(conf, bool) or not isinstance(conf, int | float):
        raise InvalidDraft("confidence must be a number")
    return ExtractedDraft(
        is_event=data["is_event"],
        title=_str(data["title"], "title"),
        category=category,
        starts_at=_dt(data["starts_at"], "starts_at"),
        ends_at=_dt(data["ends_at"], "ends_at"),
        venue_name=_str(data["venue_name"], "venue_name"),
        locality=_str(data["locality"], "locality"),
        price_inr=price,
        vibe=_str(data["vibe"], "vibe"),
        confidence=max(0.0, min(1.0, float(conf))),
    )


def draft_to_json(d: ExtractedDraft) -> dict:
    return {
        "is_event": d.is_event,
        "title": d.title,
        "category": d.category,
        "starts_at": d.starts_at.isoformat() if d.starts_at else None,
        "ends_at": d.ends_at.isoformat() if d.ends_at else None,
        "venue_name": d.venue_name,
        "locality": d.locality,
        "price_inr": d.price_inr,
        "vibe": d.vibe,
        "confidence": d.confidence,
    }
