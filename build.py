# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Read every event on naaic.ai and write the calendar file, the event files and events.json.

    uv run build.py            # read the website, write out/
    uv run build.py --cached   # reuse the pages already saved in cache/

Writes, and nothing else:
    out/naaic-events.ics       the calendar file: every event, past and upcoming
    out/events/<slug>.ics      one event file per event
    out/events.json            the events as data

If any page can't be fetched or any event's date can't be read, it says why,
exits with status 1 and leaves out/ as it was.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from naaic_events.dates import EASTERN
from naaic_events.fetch import SiteFetcher
from naaic_events.output import output_files, replace_folder
from naaic_events.site_reader import ReadError, read_events

# The public address the files are published under, ending in "/".
# The event-file links in the calendar are built from it. Change it here, and only here,
# when the calendar moves to its own domain.
BASE_URL = "https://national-applied-ai-consortium.github.io/eventsCalendar/"

HERE = Path(__file__).resolve().parent
CACHE, OUT = HERE / "cache", HERE / "out"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cached", action="store_true", help="reuse the pages saved in cache/")
    args = parser.parse_args(argv)

    try:
        events = read_events(SiteFetcher(CACHE, cached=args.cached))
    except ReadError as e:
        print(f"Build failed; nothing written. {len(e.problems)} problem(s) reading naaic.ai:", file=sys.stderr)
        for problem in e.problems:
            print(f"  {problem}", file=sys.stderr)
        return 1

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    replace_folder(OUT, output_files(events, now, BASE_URL))

    today = now.astimezone(EASTERN).date()
    upcoming = sum(ev.when.last_day >= today for ev in events)
    all_day = sum(ev.when.all_day for ev in events)
    assumed = sum(ev.when.end_assumed for ev in events)
    print(f"{len(events)} events ({upcoming} upcoming, {all_day} all-day, "
          f"{assumed} with an assumed end time) written to {OUT.name}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
