"""One place to read the time, so tests can freeze it."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

_frozen: datetime | None = None


def now() -> datetime:
    """Current time as an aware datetime in Asia/Kolkata."""
    if _frozen is not None:
        return _frozen.astimezone(IST)
    return datetime.now(UTC).astimezone(IST)


def freeze(at: datetime | None) -> None:
    global _frozen
    _frozen = at
