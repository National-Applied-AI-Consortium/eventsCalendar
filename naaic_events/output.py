"""Turning the events into the published files, and putting them in place all at once."""
from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

from .calendar_file import calendar_file, event_file
from .event import Event
from .events_json import events_json
from .page import subscribe_page

CALENDAR_FILE = "naaic-events.ics"
EVENTS_JSON = "events.json"
PAGE = "index.html"


def output_files(events: list[Event], now: dt.datetime, base_url: str) -> dict[str, bytes]:
    """Every published file by its path under the output folder."""
    if not base_url.endswith("/"):
        raise ValueError(f"the base address must end with '/': {base_url}")
    files = {CALENDAR_FILE: calendar_file(events, now, base_url), EVENTS_JSON: events_json(events),
             PAGE: subscribe_page(base_url, CALENDAR_FILE)}
    for ev in events:
        files[f"events/{ev.slug}.ics"] = event_file(ev, now, base_url)
    return files


def replace_folder(folder: Path, files: dict[str, bytes]) -> None:
    """Make `folder` hold exactly `files`, swapping in a complete new copy."""
    new, old = folder.with_name(folder.name + ".new"), folder.with_name(folder.name + ".old")
    for leftover in (new, old):
        if leftover.exists():
            shutil.rmtree(leftover)
    for name, data in files.items():
        path = new / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if folder.exists():
        folder.rename(old)
    new.rename(folder)
    if old.exists():
        shutil.rmtree(old)
