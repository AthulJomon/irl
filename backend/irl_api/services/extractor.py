"""Reading a link into a draft event (pipeline stage 3, owned by the Pipeline agent as P3).

The AI model and the poster text reader are not chosen yet (Q4: a 50-post bake-off in P3), so
the drop preview calls whatever implements ``Extractor``. Until P3 plugs one in with
``set_extractor``, previews return 422 could_not_read and the app falls back to manual entry,
which the spec already allows.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass
class ExtractedDraft:
    is_event: bool
    title: str | None = None
    category: str | None = None  # Music, Food, Outdoors, Art, Meetups
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue_name: str | None = None
    locality: str | None = None
    price_inr: int | None = None
    vibe: str | None = None
    confidence: float = 0.0


class Extractor(Protocol):
    def extract_url(self, url: str) -> ExtractedDraft | None:
        """Read one link and return a draft, or None if it could not be read."""
        ...


class NotConfiguredExtractor:
    def extract_url(self, url: str) -> ExtractedDraft | None:
        return None


_extractor: Extractor = NotConfiguredExtractor()


def set_extractor(e: Extractor | None) -> None:
    global _extractor
    _extractor = e or NotConfiguredExtractor()


def get_extractor() -> Extractor:
    return _extractor
