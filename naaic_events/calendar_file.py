"""The calendar file and the event files (iCalendar, RFC 5545), written for Outlook on Microsoft 365.

- Times in UTC, so no time-zone definitions are needed.
- All-day events have a date-only DTSTART, an exclusive DTEND and
  X-MICROSOFT-CDO-ALLDAYEVENT:TRUE, which Exchange needs to show them as all-day.
- DESCRIPTION is plain text; Exchange ignores X-ALT-DESC.
- UID comes from the event's slug, so an event keeps its identity between builds.
- No alarms; events are free time (TRANSP:TRANSPARENT).
"""
from __future__ import annotations

import datetime as dt

from .event import Event

CALENDAR_NAME = "NAAIC events"
PRODID = "-//NAAIC//Events from naaic.ai//EN"


def event_file_url(base_url: str, event: Event) -> str:
    return f"{base_url}events/{event.slug}.ics"


def calendar_file(events: list[Event], now: dt.datetime, base_url: str) -> bytes:
    """The calendar file: every event, past and upcoming."""
    header = [
        f"X-WR-CALNAME:{escape(CALENDAR_NAME)}",
        f"NAME:{escape(CALENDAR_NAME)}",
        "X-WR-TIMEZONE:America/New_York",
        "REFRESH-INTERVAL;VALUE=DURATION:PT3H",
        "X-PUBLISHED-TTL:PT3H",
    ]
    body = [line for ev in events for line in vevent(ev, now, base_url)]
    return _calendar(header + body)


def event_file(event: Event, now: dt.datetime, base_url: str) -> bytes:
    """An event file: one event, the same as in the calendar file."""
    return _calendar(vevent(event, now, base_url))


def _calendar(lines: list[str]) -> bytes:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", *lines, "END:VCALENDAR"]
    return "".join(fold(line) + "\r\n" for line in lines).encode("utf-8")


def vevent(ev: Event, now: dt.datetime, base_url: str) -> list[str]:
    w = ev.when
    lines = ["BEGIN:VEVENT", f"UID:{ev.slug}@naaic.ai", f"DTSTAMP:{utc(now)}"]
    if w.all_day:
        lines += [f"DTSTART;VALUE=DATE:{w.first_day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{w.last_day + dt.timedelta(days=1):%Y%m%d}",
                  "X-MICROSOFT-CDO-ALLDAYEVENT:TRUE"]
    else:
        lines += [f"DTSTART:{utc(w.start)}", f"DTEND:{utc(w.end)}"]
    lines.append(f"SUMMARY:{escape(ev.title)}")
    if ev.location:
        lines.append(f"LOCATION:{escape(ev.location)}")
    lines += [f"DESCRIPTION:{escape(description(ev, base_url))}", f"URL:{ev.page}",
              "TRANSP:TRANSPARENT", "END:VEVENT"]
    return lines


def description(ev: Event, base_url: str) -> str:
    """Plain text: the link, the summary, the other dates, the event page, the event file."""
    parts = []
    if ev.link:
        parts.append(f"{ev.link_label or 'Link'}: {ev.link}")
    if ev.summary:
        parts.append(ev.summary)
    if ev.all_dates:
        parts.append(f"All dates: {ev.all_dates}")
    parts.append(f"Event page: {ev.page}")
    parts.append(f"Event file: {event_file_url(base_url, ev)}")
    return "\n\n".join(parts)


def utc(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def escape(value: str) -> str:
    """Escape a TEXT value (RFC 5545 section 3.3.11)."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    return (value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def fold(line: str) -> str:
    """Fold a content line to at most 75 octets per line, never inside a UTF-8 character."""
    raw, parts, limit = line.encode("utf-8"), [], 75
    while len(raw) > limit:
        cut = limit
        while raw[cut] & 0xC0 == 0x80:  # a continuation byte: step back to the character's start
            cut -= 1
        parts.append(raw[:cut].decode("utf-8"))
        raw = raw[cut:]
        limit = 74  # continuation lines start with a space
    parts.append(raw.decode("utf-8"))
    return "\r\n ".join(parts)
