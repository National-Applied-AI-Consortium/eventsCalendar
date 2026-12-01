"""Deciding whether a new build gets published, and saying why a run failed.

The repo keeps a record of what was last published, in `published/`:
    events.json        the events as last published
    fingerprints.txt   one line per published file: a hash of its content and its path

A new build is published when its events.json or any of its fingerprints differ from the
record. The fingerprints leave out the time of the build (DTSTAMP), so a build of an unchanged
website matches, while a change to the page, the base address or the file format does not.

Before that, the guardrail: a build with more than 10% fewer events than the record is not
published, because that usually means the reader missed events rather than that the website
lost them.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

EVENTS_JSON = "events.json"
FINGERPRINTS = "fingerprints.txt"
MAX_DROP = Fraction(1, 10)


class TooFewEvents(Exception):
    """The guardrail stopped the run; the message says why, in plain words."""


@dataclass(frozen=True)
class Decision:
    publish: bool
    reason: str


def fingerprints(folder: Path) -> str:
    """One line per file under `folder`, sorted by path: the SHA-256 of its content, then its path.

    In calendar and event files the DTSTAMP lines (the time of the build) are left out.
    """
    lines = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        name = path.relative_to(folder).as_posix()
        data = path.read_bytes()
        if name.endswith(".ics"):
            data = b"\r\n".join(line for line in data.split(b"\r\n") if not line.startswith(b"DTSTAMP:"))
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
    return "".join(line + "\n" for line in lines)


def event_count(events_json: bytes) -> int:
    return len(json.loads(events_json))


def check_event_count(new: int, old: int, max_drop: Fraction = MAX_DROP) -> None:
    """Raise TooFewEvents when `new` is more than `max_drop` below `old`."""
    if new < old * (1 - max_drop):
        raise TooFewEvents(
            f"The website now shows {new} events, but the calendar last published had {old}. "
            f"That is more than {float(max_drop):.0%} fewer, which usually means the events "
            f"could not all be read, not that they were removed from the website.")


def decide(build: Path, record: Path, *, max_drop: Fraction = MAX_DROP, accept_drop: bool = False) -> Decision:
    """Whether the build in folder `build` gets published, given the record in folder `record`.

    Raises TooFewEvents when the guardrail stops it (unless `accept_drop`).
    """
    new_events = (build / EVENTS_JSON).read_bytes()
    old_events_path, old_prints_path = record / EVENTS_JSON, record / FINGERPRINTS
    if not old_events_path.exists():
        return Decision(True, f"nothing published yet; publishing {event_count(new_events)} events")
    old_events = old_events_path.read_bytes()
    new_count, old_count = event_count(new_events), event_count(old_events)
    if not accept_drop:
        check_event_count(new_count, old_count, max_drop)
    if new_events != old_events:
        return Decision(True, f"the events changed ({old_count} before, {new_count} now)")
    if not old_prints_path.exists() or fingerprints(build) != old_prints_path.read_text():
        return Decision(True, f"the events are the same ({new_count}), but the published files changed")
    return Decision(False, f"nothing changed ({new_count} events); nothing to publish")


def write_record(build: Path, record: Path) -> None:
    """Write the record of the build in `build` to the folder `record`."""
    record.mkdir(parents=True, exist_ok=True)
    (record / EVENTS_JSON).write_bytes((build / EVENTS_JSON).read_bytes())
    (record / FINGERPRINTS).write_text(fingerprints(build))


def failure_report(problems: str, run_url: str) -> str:
    """The text of the issue (or comment) a failed run leaves, for a reader who does not program."""
    problems = problems.strip()
    if problems:
        what = "What went wrong:\n\n" + "\n".join(f"> {line}" for line in problems.splitlines())
    else:
        what = ("The website was read, but putting the calendar online or saving the record of it "
                "did not work. This is usually a passing problem at GitHub: if the next run "
                "(within 3 hours) works, nothing needs doing.")
    return "\n\n".join([
        "The events calendar could not be updated from naaic.ai.",
        "**Nothing is broken for the people who subscribe:** they keep seeing the calendar from "
        "the last run that worked. It will stay that way until a run works again.",
        what,
        "**What to do**",
        "- If the message mentions a page that could not be fetched, the website may have been "
        "down for a moment. Wait for the next run (every 3 hours). If it works, close this issue.\n"
        "- If it keeps failing, or says a date could not be read, or that there are far fewer "
        "events, the events pages on naaic.ai have most likely been changed or redesigned. "
        "Someone who can program needs to update the reader; the README explains how.\n"
        "- If events really were removed from the website, run the job by hand with "
        "\"Publish even if many events disappeared\" ticked (see the README).",
        "Each further failed run adds a comment here. Close this issue once a run has worked again.",
        f"Details of this run: {run_url}",
    ]) + "\n"
