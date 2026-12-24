"""A model-free extractor: regular expressions and a word list.

It is free and needs no key, so it is the bake-off's baseline and what tests run against. It is not
meant for production: it misses anything phrased unusually. Dates resolve against the post's
publish time in Asia/Kolkata, the same rule the models are given.
"""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta

from irl_api.clock import IST
from irl_api.services.extractor import ExtractedDraft

from .models import ExtractResult
from .prompt import PostInput

LOCALITIES = [
    "Indiranagar", "Koramangala", "HSR Layout", "Jayanagar", "JP Nagar", "Whitefield", "Malleshwaram",
    "Basavanagudi", "Church Street", "MG Road", "Brigade Road", "Lavelle Road", "Residency Road",
    "Ulsoor", "Frazer Town", "Cooke Town", "Richmond Town", "Shivajinagar", "Sadashivanagar", "Hebbal",
    "Yelahanka", "Electronic City", "Bellandur", "Sarjapur Road", "Marathahalli", "BTM Layout",
    "Banashankari", "Rajajinagar", "Domlur", "Cubbon Park", "Lalbagh", "Hennur", "Kammanahalli",
    "Sanjaynagar", "RT Nagar", "Vasanth Nagar", "Old Airport Road", "Bannerghatta Road", "Kanakapura Road",
    "Nandi Hills", "Hosur Road", "Wilson Garden", "Langford Town", "Seshadripuram", "Yeshwanthpur",
]  # fmt: skip

CATEGORY_WORDS = {
    "Music": ["gig", "live music", "band", "dj", "concert", "jam", "acoustic", "techno", "jazz", "music", "singer"],
    "Food": ["pop-up", "popup", "tasting", "food walk", "brunch", "dinner", "supper", "biryani", "menu", "chef",
             "coffee", "bake sale", "food"],
    "Outdoors": ["run club", "run ", "5k", "10k", "trek", "hike", "cycling", "cycle", "ride", "picnic", "football",
                 "frisbee", "yoga in the park", "birding", "walk", "marathon", "sunrise"],
    "Art": ["exhibition", "gallery", "workshop", "pottery", "painting", "theatre", "theater", "play", "comedy",
            "stand-up", "standup", "poetry", "open mic", "film screening", "screening", "art"],
    "Meetups": ["meetup", "networking", "talk", "quiz", "board game", "boardgame", "book club", "community",
                "hackathon", "founders", "discussion", "language exchange"],
}  # fmt: skip

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WD_SHORT = {d[:3]: i for i, d in enumerate(WEEKDAYS)}
MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}  # fmt: skip

NOT_EVENT_HINTS = [
    "last night", "last weekend", "was amazing", "thank you for coming", "thanks for coming", "thanks to everyone",
    "recap", "anyone know", "any recommendations", "recommend", "looking for", "hiring", "job opening",
    "for sale", "selling", "lost my", "found a", "every saturday", "every sunday", "every weekend", "daily",
    "use code", "% off", "rant", "traffic",
]  # fmt: skip

_MONTH_RE = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_TIME_RE = re.compile(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)\b|\b([01]?\d|2[0-3]):([0-5]\d)\b", re.I)
_PRICE_RE = re.compile(r"(?:₹|rs\.?|inr)\s?(\d[\d,]*)|(\d[\d,]*)\s?(?:rs\b|rupees|/-)", re.I)
_VENUE_RE = re.compile(
    r"(?:📍\s*|(?i:venue|where|location)\s*[:\-]\s*|\bat[ \t]+|@[ \t]?)"
    r"((?:The[ \t]+)?[A-Z0-9][\w'&.]*(?:[ \t]+(?:[A-Z0-9][\w'&.]*|&|of|the|and))*)",
    re.M,
)


def _next_weekday(d: date, wd: int, skip_week: bool = False) -> date:
    delta = (wd - d.weekday()) % 7
    out = d + timedelta(days=delta)
    return out + timedelta(days=7) if skip_week else out


def find_date(text: str, posted: datetime) -> tuple[date | None, bool]:
    """Return (date, explicit) where explicit means a calendar date was written."""
    low = text.lower()
    base = posted.astimezone(IST).date()
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?{_MONTH_RE}", low) or None
    if m:
        day, mon = int(m.group(1)), MONTHS[m.group(2)[:3]]
        return _year_for(base, mon, day), True
    m = re.search(rf"\b{_MONTH_RE}\s*(\d{{1,2}})(?:st|nd|rd|th)?\b", low)
    if m:
        mon, day = MONTHS[m.group(1)[:3]], int(m.group(2))
        return _year_for(base, mon, day), True
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\b", low)
    if m and 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(1)) <= 31:
        return _year_for(base, int(m.group(2)), int(m.group(1))), True
    if re.search(r"\b(tonight|today|this evening)\b", low):
        return base, False
    if re.search(r"\btomorrow\b", low):
        return base + timedelta(days=1), False
    m = re.search(r"\b(next|this|coming|on)?\s*(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", low)
    if m:
        return _next_weekday(base, WEEKDAYS.index(m.group(2)), m.group(1) == "next"), False
    m = re.search(r"\b(mon|tue|wed|thu|fri|sat|sun)\b", low)
    if m:
        return _next_weekday(base, WD_SHORT[m.group(1)]), False
    return None, False


def _year_for(base: date, month: int, day: int) -> date | None:
    try:
        d = date(base.year, month, day)
    except ValueError:
        return None
    if d < base - timedelta(days=60):  # "5 Jan" written in late December means next year
        d = date(base.year + 1, month, day)
    return d


def find_time(text: str) -> tuple[int, int] | None:
    # "6-9pm" or "6 to 9 pm": the first number takes the am/pm of the range
    m = re.search(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(?:-|–|to)\s*\d{1,2}(?:[:.]\d{2})?\s*(am|pm)\b", text, re.I)
    if m and 1 <= int(m.group(1)) <= 12:
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
        return h, int(m.group(2) or 0)
    for m in _TIME_RE.finditer(text):
        if m.group(3):
            h, mi = int(m.group(1)), int(m.group(2) or 0)
            if not 1 <= h <= 12:
                continue
            ap = m.group(3).lower()
            h = (h % 12) + (12 if ap == "pm" else 0)
            return h, mi
        if m.group(4):
            return int(m.group(4)), int(m.group(5))
    return None


def find_price(text: str) -> int | None:
    low = text.lower()
    if re.search(r"\bfree\b(?!\s*(?:drink|shot|beer|coffee|gift))", low) and not _PRICE_RE.search(text):
        return 0
    prices = []
    for m in _PRICE_RE.finditer(text):
        raw = (m.group(1) or m.group(2) or "").replace(",", "")
        if raw.isdigit():
            prices.append(int(raw))
    return min(prices) if prices else None


def find_locality(text: str) -> str | None:
    low = text.lower()
    best = None
    for loc in LOCALITIES:
        i = low.find(loc.lower())
        if i != -1 and (best is None or i < best[0]):
            best = (i, loc)
    return best[1] if best else None


def find_venue(text: str, locality: str | None) -> str | None:
    for m in _VENUE_RE.finditer(text):
        name = m.group(1).strip(" .,")
        name = re.split(r",|\s+-\s+|\s+in\s+", name)[0].strip()
        if not name or name.lower() in (WEEKDAYS + ["tonight", "today", "tomorrow"]):
            continue
        if locality and name.lower() == locality.lower():
            continue
        if find_time(name) or re.match(r"^\d", name):
            continue
        return name[:80]
    return None


def find_category(text: str) -> str | None:
    low = f" {text.lower()} "
    scores = {c: sum(low.count(w) for w in words) for c, words in CATEGORY_WORDS.items()}
    cat, n = max(scores.items(), key=lambda kv: kv[1])
    return cat if n else None


def make_title(text: str) -> str | None:
    for line in text.splitlines():
        line = re.sub(r"#\w+", "", line)
        line = re.sub(r"[^\w\s&'’:!,.\-/()|]", "", line).strip(" -|:.")
        if len(line) >= 4:
            return line[:80]
    return None


def extract_rules(post: PostInput) -> ExtractedDraft:
    text = "\n".join(t for t in (post.text, post.poster_text) if t)
    low = text.lower()
    day, explicit = find_date(text, post.posted_at)
    hm = find_time(text)
    looks_negative = any(h in low for h in NOT_EVENT_HINTS)
    if day is None or looks_negative:
        return ExtractedDraft(is_event=False, confidence=0.6 if looks_negative else 0.5)
    h, mi = hm or (19, 0)
    starts = datetime(day.year, day.month, day.day, h, mi, tzinfo=IST)
    locality = find_locality(text)
    venue = find_venue(text, locality)
    conf = 0.45 + (0.2 if explicit else 0.1) + (0.15 if hm else 0) + (0.1 if venue else 0) + (0.05 if locality else 0)
    return ExtractedDraft(
        is_event=True,
        title=make_title(post.text or post.poster_text or ""),
        category=find_category(text),
        starts_at=starts,
        venue_name=venue,
        locality=locality,
        price_inr=find_price(text),
        vibe=None,
        confidence=round(min(conf, 0.95), 2),
    )


class RulesExtractor:
    name = "rules"
    reads_images = False

    def extract(self, post: PostInput) -> ExtractResult:
        t0 = time.perf_counter()
        draft = extract_rules(post)
        return ExtractResult(draft, True, True, 0, 0, time.perf_counter() - t0)
