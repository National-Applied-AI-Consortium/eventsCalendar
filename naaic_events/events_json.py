"""events.json: the events as data.

Only what the website says, and the dates read from it: no build time, no past or upcoming
status. Same events in, same bytes out, so the publishing job can compare it with the last run.
"""
from __future__ import annotations

import json

from .event import Event


def event_record(ev: Event) -> dict:
    w = ev.when
    return {
        "slug": ev.slug,
        "title": ev.title,
        "page": ev.page,
        "date_text": ev.date_text,
        "time_text": ev.time_text,
        "all_dates": ev.all_dates,
        "all_day": w.all_day,
        "first_day": w.first_day.isoformat(),
        "last_day": w.last_day.isoformat(),
        "start": w.start.isoformat() if w.start else None,
        "end": w.end.isoformat() if w.end else None,
        "time_zone": w.start.tzinfo.key if w.start else None,
        "end_assumed": w.end_assumed,
        "location": ev.location,
        "link": ev.link,
        "link_label": ev.link_label,
        "summary": ev.summary,
        "tags": list(ev.tags),
    }


def events_json(events: list[Event]) -> bytes:
    """The events in the order given (the reader's stable order)."""
    text = json.dumps([event_record(ev) for ev in events], indent=1, ensure_ascii=False)
    return (text + "\n").encode("utf-8")
