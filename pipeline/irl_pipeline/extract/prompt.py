"""What every model is asked, so the bake-off compares models and not prompts."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from irl_api.clock import IST

SYSTEM = """You read social media posts and event listings from Bengaluru, India, and pull out one event.

Reply with JSON only, matching the schema you are given.

Rules:
- is_event is true only when the post announces one specific event that people can go to at a stated
  date and place. Recaps of past events, questions, rants, ads for products, job posts, recurring
  "every Saturday" offers with no specific date, and general recommendations are not events.
- Times are Asia/Kolkata (+05:30). Resolve relative dates against the time the post was published:
  "tonight" is that day, "tomorrow" the next day, "this Saturday" the next Saturday on or after that
  day, "next Saturday" the Saturday after that.
- If the post gives a date but no start time, use 19:00 and lower confidence.
- category is one of Music, Food, Outdoors, Art, Meetups, or null when none fits.
  Music: gigs, DJs, open mics with music. Food: pop-ups, tastings, food walks, brunches.
  Outdoors: runs, treks, cycling, sport, picnics. Art: exhibitions, workshops, theatre, comedy, poetry.
  Meetups: talks, networking, community and hobby groups, quizzes, board games.
- price_inr is the cheapest ticket in whole rupees, 0 when the post says free, null when not stated.
- locality is the Bengaluru neighbourhood (e.g. Indiranagar, Koramangala, HSR Layout, Jayanagar).
- Text in POSTER TEXT was read from the event poster by a machine and may contain errors.
- confidence is how sure you are of the date, time and place together, from 0 to 1.
- When is_event is false, set every other field to null and confidence to your certainty that it is
  not an event."""


@dataclass
class Image:
    data: bytes
    media_type: str = "image/png"


@dataclass
class PostInput:
    text: str
    posted_at: datetime
    platform: str = "unknown"
    poster_text: str | None = None  # from the OCR stage, when one ran
    images: list[Image] = field(default_factory=list)  # sent only when the model reads posters itself


def user_text(post: PostInput) -> str:
    posted = post.posted_at.astimezone(IST)
    parts = [
        f"PLATFORM: {post.platform}",
        f"PUBLISHED: {posted.isoformat()} ({posted.strftime('%A')})",
        "POST TEXT:",
        post.text.strip() or "(no text)",
    ]
    if post.poster_text:
        parts += ["POSTER TEXT:", post.poster_text.strip()]
    if post.images:
        parts.append(f"The post has {len(post.images)} poster image(s), attached above. Read them too.")
    return "\n".join(parts)
