# NAAIC events calendar

Reads every event on [naaic.ai](https://www.naaic.ai) and publishes them as a calendar file
that Outlook (and other calendar apps) can subscribe to. The terms used here are defined in
[GLOSSARY.md](GLOSSARY.md).

The calendar and a page explaining how to subscribe are published at
<https://national-applied-ai-consortium.github.io/eventsCalendar/>; the calendar's address is
<https://national-applied-ai-consortium.github.io/eventsCalendar/naaic-events.ics>.

## What the publishing job does

The workflow [`.github/workflows/publish.yml`](.github/workflows/publish.yml) runs on GitHub
Actions in this repo, every 3 hours (at 17 minutes past, in UTC) and whenever someone starts it
by hand. Each run:

1. runs the tests, then reads the website and writes the files (`uv run build.py`);
2. compares them with the record of what was last published, in `published/` (`uv run publish.py check`);
3. if they differ, publishes them on GitHub Pages, then commits the new record to `main`.
   If nothing changed, it publishes and commits nothing.

The record in `published/` is the repo's dated history of what the website said:

| File | What it is |
| --- | --- |
| `published/events.json` | `events.json` as last published. `git log -p published/events.json` shows every change and when. |
| `published/fingerprints.txt` | A hash of every published file, leaving out the build time. It changes when the page, the base address or the file format change while the events stay the same, so those get published too. |

Only the job writes `published/`. Delete it (in a commit) to make the next run publish again.

### When a run fails

Nothing is published and the last good calendar stays online. A run fails when:

- a page can't be fetched or a date can't be read (the build fails), or
- there are more than 10% fewer events than in `published/events.json` (the guardrail).

A failed run opens an issue titled "The events calendar was not updated", or comments on it if
it is still open, saying what went wrong. GitHub also emails whoever last changed the workflow.

What to do:

- **A page could not be fetched.** Usually the website was down for a moment. If the next run
  works, close the issue.
- **A date could not be read, or far fewer events.** The usual cause is a redesign of the events
  pages on naaic.ai. Run `uv run build.py` on your machine to see the problems, then update the
  reader (`naaic_events/site_reader.py`, or `naaic_events/dates.py` for dates). Save a fresh copy
  of the changed pages as test fixtures (see [Run the tests](#run-the-tests)) and make the tests pass.
- **Events really were removed from the website.** Run the job by hand with
  *Publish even if many events disappeared* ticked.

Close the issue once a run has worked again.

### Run the job by hand

On GitHub: **Actions**, then **Publish the calendar**, then **Run workflow** (branch `main`).
Or from a terminal with the [GitHub CLI](https://cli.github.com/):

```sh
gh workflow run publish.yml --ref main
gh workflow run publish.yml --ref main -f accept_drop=true   # after events were really removed
gh workflow run publish.yml --ref main -f test_failure=true  # test: fail on purpose, open the issue
```

*Test: make this run fail on purpose* (`test_failure`) reads the website as usual, then stops
where the guardrail would, so you can see that nothing is published and the failure issue
appears. Close the issue afterwards.

On a pull request the workflow runs too, but only builds and decides; it never publishes,
commits or opens issues.

### Keeping the schedule alive

GitHub switches off scheduled workflows in a public repo after 60 days without activity in the
repo. Each run on `main` switches its own workflow on again (the `keep-alive` job), so the
schedule keeps running even when the events don't change for months. If it was switched off
anyway, switch it on under **Actions**, **Publish the calendar**, **Enable workflow**.

### Settings this relies on

- **Settings, Pages, Source: GitHub Actions.**
- The `github-pages` environment (created by GitHub with Pages) only accepts deployments from
  `main`.
- No secrets: the job uses only the workflow's own token, with the least permissions each job
  needs.

## Move to a custom domain

1. In `build.py`, set `BASE_URL` to the new address, ending in `/`
   (for example `https://events.example.org/`), and merge that change into `main`.
2. In **Settings, Pages, Custom domain**, add the domain and follow GitHub's steps for its DNS
   records. Tick **Enforce HTTPS** once it is offered.

Nothing else. The next run sees that the published files changed and publishes them with the
new address (start it by hand to not wait). The page links only to files beside it, so it works
on any address. GitHub then redirects the old address to the new one; whether a calendar
subscribed to the old address follows that redirect is up to the calendar app, so check one
in Outlook and, if it stops updating, ask people to subscribe again with the new address.

## Run the build

You need [uv](https://docs.astral.sh/uv/); it brings its own Python (3.11 or later).

```sh
uv run build.py            # read the website, write out/
uv run build.py --cached   # reuse the pages saved in cache/ by an earlier run
uv run publish.py check    # would the job publish out/? (compares with published/)
```

It writes, and nothing else (this is exactly what gets published):

| File | What it is |
| --- | --- |
| `out/naaic-events.ics` | The calendar file: every event, past and upcoming. |
| `out/events/<slug>.ics` | One event file per event, to send a single event to someone. |
| `out/events.json` | The events as data. Same website, same bytes: it holds no build time and no past/upcoming status. |
| `out/index.html` | The page for people: what this is, the calendar's address, how to subscribe in Outlook. |

The last line says how many events it read, for example
`124 events (6 upcoming, 7 all-day, 37 with an assumed end time) written to out/`.

If any page can't be fetched or any event's date can't be read, the build lists every problem,
exits with status 1 and leaves `out/` exactly as it was.

The build fetches about 125 pages, one at a time with a pause between requests, sending a
`User-Agent` that names this repo, and keeps a copy of each in `cache/` (not kept in git).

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
| `publish.py` | The job's decisions: publish or not, the guardrail, the text of the failure issue. |
| `.github/workflows/publish.yml` | The publishing job. |
| `published/` | The record of what was last published (written only by the job). |
| `naaic_events/site_reader.py` | The reader: `read_events(get)` returns the list of events. The only code that knows the website's HTML. |
| `naaic_events/dates.py` | Reads dates and times as the website writes them. |
| `naaic_events/event.py` | The event as plain data, shared by the reader and the writers. |
| `naaic_events/calendar_file.py` | Writes the calendar file and the event files. |
| `naaic_events/events_json.py` | Writes `events.json`. |
| `naaic_events/page.py` | Writes `index.html`. |
| `naaic_events/output.py` | Puts all the files in `out/` at once. |
| `naaic_events/publishing.py` | Compares a build with the record; the 10% guardrail; the failure issue's text. |

### The base address

The calendar's address on the page and the event-file links in the calendar are built from
`BASE_URL` in `build.py`, currently
`https://national-applied-ai-consortium.github.io/eventsCalendar/`. When the calendar moves
to its own domain, change that one line (see [Move to a custom domain](#move-to-a-custom-domain)).

### Replacing the reader

The website runs on Webflow. A later reader can use Webflow's CMS API instead of the pages:
it has to return the same list of `Event`s (see `naaic_events/event.py`), using
`naaic_events.dates.read_when` for the dates, and `build.py` has to call it instead of
`read_events`. Nothing else changes: the files, the comparison with the record, the guardrail
and the publishing job stay as they are. The API needs a token; store it as a repository secret
and pass it to the build step in the workflow (the only change there).
