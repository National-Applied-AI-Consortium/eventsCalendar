# NAAIC events calendar

Reads every event on [naaic.ai](https://www.naaic.ai) and writes them as a calendar file
that Outlook (and other calendar apps) can subscribe to. The terms used here are defined in
[GLOSSARY.md](GLOSSARY.md).

## Run the build

You need [uv](https://docs.astral.sh/uv/); it brings its own Python (3.11 or later).

```sh
uv run build.py            # read the website, write out/
uv run build.py --cached   # reuse the pages saved in cache/ by an earlier run
```

It writes, and nothing else:

| File | What it is |
| --- | --- |
| `out/naaic-events.ics` | The calendar file: every event, past and upcoming. |
| `out/events/<slug>.ics` | One event file per event, to send a single event to someone. |
| `out/events.json` | The events as data. Same website, same bytes: it holds no build time and no past/upcoming status. |

The last line says how many events it read, for example
`124 events (6 upcoming, 7 all-day, 37 with an assumed end time) written to out/`.

If any page can't be fetched or any event's date can't be read, the build lists every problem,
exits with status 1 and leaves `out/` exactly as it was.

The build fetches about 125 pages, one at a time with a pause between requests, and keeps a
copy of each in `cache/` (not kept in git).

## Run the tests

```sh
uv run pytest
```

The tests read saved copies of real pages in `tests/fixtures/` and never touch the network.
To refresh a fixture, copy the page from `cache/` after a build (`cache/events--<slug>` becomes
`tests/fixtures/events/<slug>.html`; `cache/past-events` becomes `tests/fixtures/past-events.html`).

## How it reads the website

- The events are those in the sitemap and on the Upcoming and Past list pages. The details
  come from each event's own page; the summary and tags only appear on the list pages.
- An event with several sessions is one entry on its first day; the other dates go in the
  description as written. An all-day event whose dates read like "April 14-16, 2027" spans
  those days.
- No end time on the page: one hour is assumed. No time: all-day.
- Times are Eastern unless the page says Central. Any other time zone fails the build.
- The link in the description is the event page's button (Register, Apply, ...) when the
  website shows it, otherwise the recording embedded in the page, if any.

## Where things are

| Path | What it does |
| --- | --- |
| `build.py` | Runs the build. Holds `BASE_URL`, the public address the files are published under. |
| `naaic_events/site_reader.py` | The reader: `read_events(get)` returns the list of events. The only code that knows the website's HTML. |
| `naaic_events/dates.py` | Reads dates and times as the website writes them. |
| `naaic_events/event.py` | The event as plain data, shared by the reader and the writers. |
| `naaic_events/calendar_file.py` | Writes the calendar file and the event files. |
| `naaic_events/events_json.py` | Writes `events.json`. |
| `naaic_events/output.py` | Puts all the files in `out/` at once. |

### The base address

The event-file links in the calendar are built from `BASE_URL` in `build.py`, currently
`https://national-applied-ai-consortium.github.io/eventsCalendar/`. When the calendar moves
to its own domain, change that one line.

### Replacing the reader

The website runs on Webflow. A later reader can use Webflow's CMS API instead of the pages:
it has to return the same list of `Event`s (see `naaic_events/event.py`), using
`naaic_events.dates.read_when` for the dates, and `build.py` has to call it instead of
`read_events`. Nothing else changes.
