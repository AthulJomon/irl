"""The When filter (open question Q2, Athul's pick: the spec defaults), all in Asia/Kolkata.

- tonight: now until 4 AM. After midnight and before 4 AM that is 4 AM today; otherwise 4 AM tomorrow.
- weekend: Friday 6 PM to Sunday midnight (Monday 00:00). During the weekend it starts now;
  on Monday to Friday before 6 PM it is the coming weekend.
- any: now until 30 days from now.
"""

from datetime import datetime, time, timedelta

from ..clock import IST

WHENS = ("tonight", "weekend", "any")


def window(when: str, now: datetime) -> tuple[datetime, datetime]:
    now = now.astimezone(IST)
    if when == "tonight":
        four_am = datetime.combine(now.date(), time(4, 0), IST)
        end = four_am if now < four_am else four_am + timedelta(days=1)
        return now, end
    if when == "weekend":
        # Monday is 0 ... Friday 4, Saturday 5, Sunday 6
        days_to_friday = (4 - now.weekday()) % 7
        friday = datetime.combine(now.date() + timedelta(days=days_to_friday), time(18, 0), IST)
        if now.weekday() in (5, 6) or (now.weekday() == 4 and now >= friday):
            # inside the weekend: the Friday that started it
            friday = datetime.combine(now.date() - timedelta(days=(now.weekday() - 4) % 7), time(18, 0), IST)
        end = datetime.combine(friday.date() + timedelta(days=3), time(0, 0), IST)
        return max(now, friday), end
    if when == "any":
        return now, now + timedelta(days=30)
    raise ValueError(when)
