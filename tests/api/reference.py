"""The When windows Athul decided (spec open question Q2), written out independently of the
backend so the tests check the backend against the decision, not against itself.

- Tonight: from now until the next 4:00 AM.
- This weekend: Friday 6:00 PM to Sunday midnight (Monday 00:00). Inside the weekend it starts now.
- Anytime: from now for 30 days.

All in Asia/Kolkata.
"""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def expected_window(when: str, now: datetime) -> tuple[datetime, datetime]:
    now = now.astimezone(IST)
    if when == "tonight":
        end = datetime.combine(now.date(), time(4, 0), IST)
        while end <= now:
            end += timedelta(days=1)
        return now, end
    if when == "weekend":
        # Walk back to the most recent Friday 6 PM at or before now.
        friday = datetime.combine(now.date(), time(18, 0), IST)
        while friday.weekday() != 4 or friday > now:
            friday -= timedelta(days=1)
        monday = datetime.combine(friday.date() + timedelta(days=3), time(0, 0), IST)
        if now < monday:  # we are inside that weekend
            return now, monday
        next_friday = friday + timedelta(days=7)
        return next_friday, next_friday.replace(hour=0) + timedelta(days=3)
    if when == "any":
        return now, now + timedelta(days=30)
    raise ValueError(when)
