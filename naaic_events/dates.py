"""Reading an event's date and time as the website writes them.

The rules:
- The date reads like "December 10, 2026". Anything else is an error.
- Times are Eastern unless the time says Central. Any other time zone is an error.
- No end time: one hour is assumed. No time at all (empty, "All Day", "TBD"): all-day.
- An event with several sessions is dated on its first day only; the other dates stay as
  written. The exception: an all-day event whose dates read like "April 14-16, 2027" spans
  those days.
"""
from __future__ import annotations

import datetime as dt
import re
from zoneinfo import ZoneInfo

from .event import When

EASTERN, CENTRAL = ZoneInfo("America/New_York"), ZoneInfo("America/Chicago")
ASSUMED_LENGTH = dt.timedelta(hours=1)

CLOCK = r"(\d{1,2})(?::(\d{2}))?\s*([AaPp]\.?[Mm]\.?)?"
RANGE = re.compile(rf"{CLOCK}(?:\s*(?:-|–|—|to)\s*{CLOCK})?")
CENTRAL_WORDS = re.compile(r"\b(?:C[SD]?T|Central)\b")
OTHER_ZONES = re.compile(r"\b(?:[MP][SD]?T|AK[SD]?T|HST|UTC|GMT|Mountain|Pacific|Alaska|Hawaii)\b")
DAY_SPAN = re.compile(r"([A-Z][a-z]+) (\d{1,2})\s*[-–]\s*(\d{1,2}),? (\d{4})")


class DateError(ValueError):
    """An event's date or time can't be read."""


def read_date(date_text: str) -> dt.date:
    try:
        return dt.datetime.strptime(" ".join(date_text.split()), "%B %d, %Y").date()
    except ValueError:
        raise DateError(f'unreadable date "{date_text}"') from None


def read_when(date_text: str, time_text: str, all_dates: str = "") -> When:
    """When an event takes place. Raises DateError if the date or time can't be read."""
    day = read_date(date_text)
    m = RANGE.search(time_text)
    if not m or not (m.group(3) or m.group(6)):
        if re.search(r"\d", time_text):
            raise DateError(f'unreadable time "{time_text}"')
        return When(first_day=day, last_day=all_day_span_end(day, all_dates))

    if OTHER_ZONES.search(time_text):
        raise DateError(f'time zone other than Eastern or Central in "{time_text}"')
    zone = CENTRAL if CENTRAL_WORDS.search(time_text) else EASTERN

    def clock(hour: str, minutes: str | None, ampm: str) -> dt.datetime:
        h, mins = int(hour), int(minutes or 0)
        if not (1 <= h <= 12 and mins < 60):
            raise DateError(f'unreadable time "{time_text}"')
        h = h % 12 + (12 if ampm[0].lower() == "p" else 0)
        return dt.datetime.combine(day, dt.time(h, mins), zone)

    end_ampm = m.group(6) or m.group(3)
    start = clock(m.group(1), m.group(2), m.group(3) or end_ampm)
    if not m.group(4):
        return When(first_day=day, last_day=day, start=start, end=start + ASSUMED_LENGTH, end_assumed=True)
    end = clock(m.group(4), m.group(5), end_ampm)
    if end <= start and not m.group(3) and 7 <= start.hour - 12 <= 11:
        start -= dt.timedelta(hours=12)  # "11:00 - 1:00 PM": the start is in the morning
    if end <= start:
        raise DateError(f'the time ends before it starts: "{time_text}"')
    return When(first_day=day, last_day=day, start=start, end=end)


def all_day_span_end(day: dt.date, all_dates: str) -> dt.date:
    """The last day of an all-day event: the end of a range like "April 14-16, 2027", or `day`."""
    span = DAY_SPAN.fullmatch(" ".join(all_dates.split()))
    if not span:
        return day
    first = read_date(f"{span[1]} {span[2]}, {span[4]}")
    last = read_date(f"{span[1]} {span[3]}, {span[4]}")
    if first != day or last < first:
        raise DateError(f'the dates "{all_dates}" don\'t start on the event\'s date "{day:%B %-d, %Y}"')
    return last
