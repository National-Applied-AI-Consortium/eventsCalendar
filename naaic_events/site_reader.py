"""The reader for the naaic.ai pages.

    read_events(get) -> list[Event]

`get` takes a path on the site ("/past-events") and returns the page's HTML. The list of
events comes from the sitemap and the Upcoming and Past list pages; each event's details
come from its own page; the summary and tags come from the list pages, which are the only
place the website shows them.

Everything that knows the website's HTML lives in this module. A reader that uses
Webflow's CMS API instead would return the same list of events.
"""
from __future__ import annotations

import html
import re
from collections.abc import Callable

from .dates import DateError, read_when
from .event import Event
from .fetch import SITE, FetchError

LIST_PAGES = ("/upcoming-events", "/past-events")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")


class ReadError(Exception):
    """The website could not be read. Holds one line per problem."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


def read_events(get: Callable[[str], str]) -> list[Event]:
    """Every event on the website, in a stable order. Raises ReadError if any can't be read."""
    try:
        slugs = set(slugs_in_sitemap(get("/sitemap.xml")))
        listed: dict[str, dict] = {}
        for path in LIST_PAGES:
            for slug, extra in list_page_entries(get(path)).items():
                listed.setdefault(slug, extra)
    except (FetchError, ValueError) as e:
        raise ReadError([str(e)]) from e
    slugs |= set(listed)

    events, problems = [], []
    for slug in sorted(slugs):
        try:
            if not SLUG.fullmatch(slug):
                raise ValueError(f"unexpected characters in the address /events/{slug}")
            extra = listed.get(slug, {})
            events.append(event_from_page(slug, get(f"/events/{slug}"), **extra))
        except (FetchError, ValueError, DateError) as e:
            problems.append(f"{slug}: {e}")
    if problems:
        raise ReadError(problems)
    return sort_events(events)


def sort_events(events: list[Event]) -> list[Event]:
    """Oldest first; a timed event after an all-day one on the same day; then by slug."""
    def key(ev: Event):
        start = ev.when.start
        return (ev.when.first_day, start is not None, start.timestamp() if start else 0, ev.slug)
    return sorted(events, key=key)


# ------------------------------------------------------------------ pages

def text(fragment: str) -> str:
    """The text of an HTML fragment, tags removed, entities decoded, spaces collapsed."""
    fragment = re.sub(r"<br\s*/?>", " ", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def slugs_in_sitemap(xml: str) -> list[str]:
    slugs = re.findall(r"<loc>https://www\.naaic\.ai/events/([^<]+?)/?</loc>", xml)
    if not slugs:
        raise ValueError("the sitemap lists no event pages")
    return slugs


def list_page_entries(page: str) -> dict[str, dict]:
    """Summary and tags per event slug, from an Upcoming or Past list page."""
    items = re.split(r'(?=<div data-event-date=")', page)[1:]
    if not items:
        # Webflow writes an empty state in place of the items when a list is empty.
        if "event1_list-wrapper" in page and "w-dyn-empty" in page:
            return {}
        raise ValueError("a list page shows no events; has its layout changed?")
    found = {}
    for item in items:
        link = re.search(r'href="/events/([^"/?#]+)"', item)
        if not link:
            continue
        summary = re.search(r"<p>(.*?)</p>", item, re.S)
        found[link.group(1)] = {
            "summary": text(summary.group(1)) if summary else "",
            "tags": tuple(text(t) for t in re.findall(r'class="tag-text[^"]*"[^>]*>(.*?)</div>', item, re.S)),
        }
    return found


def event_from_page(slug: str, page: str, summary: str = "", tags: tuple[str, ...] = ()) -> Event:
    """Read one event page. Raises ValueError or DateError when something needed is missing."""
    start = page.find('class="heading-style-h2"')
    stop = page.find("content29_content-wrapper", start)
    if start < 0 or stop < 0:
        raise ValueError("the event heading is missing from the page; has the layout changed?")
    head = page[page.rfind("<h1", 0, start) : stop]

    def field(name: str) -> str:
        m = re.search(rf'<div class="{name}">.*?</div><div[^>]*>(.*?)</div>', head, re.S)
        return text(m.group(1)) if m else ""

    title = re.search(r"<h1[^>]*>(.*?)</h1>", head, re.S)
    title = text(title.group(1)) if title else ""
    if not title:
        raise ValueError("the page has no title")
    date_text, time_text = field("date"), field("time")
    if not date_text:
        raise DateError("the page has no date")
    dates = re.search(r'class="multiple-day-div[^"]*"><div[^>]*>(.*?)</div>', head, re.S)
    all_dates = text(dates.group(1)) if dates else ""

    link, link_label = event_link(head, page[stop:])

    return Event(
        slug=slug,
        title=title,
        page=f"{SITE}/events/{slug}",
        when=read_when(date_text, time_text, all_dates),
        date_text=date_text,
        time_text=time_text,
        all_dates=all_dates,
        location=field("location"),
        link=link,
        link_label=link_label,
        summary=summary,
        tags=tuple(tags),
    )


HIDDEN = re.compile(r'<div class="[^"]*w-condition-invisible[^"]*">.*?</div>', re.S)


def event_link(head: str, body: str) -> tuple[str, str]:
    """The join or register link and its label, or else the recording embedded in the page.

    The website hides the button on past events (Webflow marks it w-condition-invisible);
    a hidden button doesn't count. Past events often embed their recording from YouTube.
    """
    button = re.search(r'<a href="([^"]*)"[^>]*class="(button[^"]*)"[^>]*>(.*?)</a>', head, re.S)
    if button and "w-condition-invisible" not in button.group(2):
        href = html.unescape(button.group(1)).strip()
        if href not in ("", "#"):
            return href, text(HIDDEN.sub("", button.group(3))) or "Link"
    video = re.search(r'<iframe src="https://www\.youtube(?:-nocookie)?\.com/embed/([\w-]+)', body)
    if video:
        return f"https://www.youtube.com/watch?v={video.group(1)}", "Recording"
    return "", ""
