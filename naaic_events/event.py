"""The events as plain data: what every reader returns and every writer consumes."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class When:
    """When an event takes place, as read from the website.

    A timed event has `start` and `end` (aware, in the time zone the page names).
    An all-day event has neither and runs from `first_day` to `last_day`, both included.
    """

    first_day: dt.date
    last_day: dt.date
    start: dt.datetime | None = None
    end: dt.datetime | None = None
    end_assumed: bool = False  # the page gives no end time, so one hour is assumed

    @property
    def all_day(self) -> bool:
        return self.start is None


@dataclass(frozen=True)
class Event:
    """One event on naaic.ai.

    Text fields hold what the website says, as written. `when` is that text read as dates.
    """

    slug: str
    title: str
    page: str  # the event's page on the website
    when: When
    date_text: str  # "December 10, 2026"
    time_text: str  # "12:00 - 1:00 PM EST", "All Day" or empty
    all_dates: str = ""  # every session's date as written, for an event with several sessions
    location: str = ""
    link: str = ""  # join, register or recording link
    link_label: str = ""  # the website's label for the link, such as "Register"
    summary: str = ""
    tags: tuple[str, ...] = ()
