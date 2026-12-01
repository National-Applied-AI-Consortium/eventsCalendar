"""The reader against saved copies of the website's pages."""
from __future__ import annotations

import datetime as dt
import re

import pytest
from conftest import SAVED_EVENTS, FixtureSite, event_page, page

from naaic_events.dates import CENTRAL, EASTERN
from naaic_events.site_reader import (
    ReadError,
    event_from_page,
    list_page_entries,
    read_events,
    slugs_in_sitemap,
)


def test_sitemap_lists_the_event_pages():
    slugs = slugs_in_sitemap(page("sitemap.xml"))
    assert len(slugs) == 122
    assert "national-ai-conference-2027" in slugs
    assert "naaic-info-session" in slugs
    assert all("/" not in s for s in slugs)


def test_list_pages_give_summary_and_tags():
    upcoming = list_page_entries(page("upcoming-events.html"))
    assert len(upcoming) == 6
    dell = upcoming["exploring-ai-education-opportunities-with-dell-technologies"]
    assert dell["summary"].startswith("Join NAAIC and Dell Technologies")
    assert dell["tags"] == ("College", "Faculty", "Dell", "Info Session/Webinar")


def test_past_list_page_stops_at_100_events():
    # Webflow shows at most 100 items in a collection list, so the oldest events
    # are only in the sitemap, without a summary or tags.
    past = list_page_entries(page("past-events.html"))
    assert len(past) == 100
    assert "naaic-info-session" not in past


def test_reads_every_saved_event(site):
    events = read_events(site)
    assert sorted(e.slug for e in events) == SAVED_EVENTS
    assert set(site.requested) == {"/sitemap.xml", "/upcoming-events", "/past-events",
                                   *(f"/events/{s}" for s in SAVED_EVENTS)}


def test_events_come_oldest_first(site):
    days = [e.when.first_day for e in read_events(site)]
    assert days == sorted(days)


def by_slug(site, slug):
    return next(e for e in read_events(site) if e.slug == slug)


def test_timed_event(site):
    ev = by_slug(site, "info-session-teaching-with-github-github-spark-copilot")
    assert ev.title == "Info Session: Teaching with GitHub, GitHub Spark & Copilot"
    assert ev.time_text == "2:00 to 3:00 PM EST"
    assert ev.when.start == dt.datetime(2026, 1, 27, 14, 0, tzinfo=EASTERN)
    assert ev.when.end == dt.datetime(2026, 1, 27, 15, 0, tzinfo=EASTERN)
    assert not ev.when.end_assumed
    assert ev.location == "Zoom"
    assert ev.link == "https://www.youtube.com/watch?v=In5RL2LDYdQ"
    assert ev.link_label == "Recording"
    assert ev.tags == ("College", "Microsoft", "Training")
    assert ev.page == "https://www.naaic.ai/events/info-session-teaching-with-github-github-spark-copilot"


def test_no_end_time_assumes_one_hour(site):
    ev = by_slug(site, "exploring-ai-education-opportunities-with-dell-technologies")
    assert ev.when.start == dt.datetime(2026, 12, 8, 14, 0, tzinfo=EASTERN)
    assert ev.when.end == dt.datetime(2026, 12, 8, 15, 0, tzinfo=EASTERN)
    assert ev.when.end_assumed
    assert ev.link == "https://mdc-edu.zoom.us/meeting/register/WvJ3v05ST8OwOvUSrolWxg"
    assert ev.link_label == "Register"


def test_no_time_is_all_day(site):
    ev = by_slug(site, "microsoft-azure-ai-900-training-november-2024")
    assert ev.time_text == ""
    assert ev.when.all_day
    assert ev.when.first_day == ev.when.last_day == dt.date(2024, 11, 8)


def test_all_day_range(site):
    ev = by_slug(site, "national-ai-conference-2027")
    assert ev.when.all_day
    assert (ev.when.first_day, ev.when.last_day) == (dt.date(2027, 4, 14), dt.date(2027, 4, 16))
    assert ev.all_dates == "April 14-16, 2027"
    assert ev.link_label == "Become a Speaker"
    assert "&amp;" not in ev.link and "&origin=lprLink" in ev.link


def test_central_time_and_several_sessions(site):
    ev = by_slug(site, "annual-conference-2025")
    assert ev.when.start == dt.datetime(2025, 4, 9, 9, 0, tzinfo=CENTRAL)
    assert ev.when.end == dt.datetime(2025, 4, 9, 17, 0, tzinfo=CENTRAL)
    assert ev.all_dates == "04/09/2025 - 04/11/2025"
    assert ev.when.last_day == dt.date(2025, 4, 9)  # timed: one entry on the first day


def test_several_sessions_kept_as_written(site):
    ev = by_slug(site, "aws-ai-practitioner-faculty-training")
    assert ev.all_dates == "10/24, 10/31, 11/7 & 11/14"
    assert ev.when.start == dt.datetime(2025, 10, 24, 12, 0, tzinfo=EASTERN)


def test_oldest_event_has_no_tags_or_summary(site):
    ev = by_slug(site, "naaic-info-session")
    assert ev.tags == () and ev.summary == ""
    assert ev.title == "NAAIC Introductory Info Session"
    assert ev.when.start == dt.datetime(2024, 10, 16, 15, 0, tzinfo=EASTERN)


def test_hidden_button_is_not_a_link(site):
    # Past events keep their registration link in the CMS, but the website hides the button.
    ev = by_slug(site, "ai-tools-for-college-faculty-series-4")
    assert ev.link == "" and ev.link_label == ""


def test_time_without_zone_is_eastern(site):
    ev = by_slug(site, "info-session-googles-ai-for-education-accelerator")
    assert ev.time_text == "12:00 - 1:00 PM"
    assert ev.when.start.tzinfo is EASTERN


# ------------------------------------------------------------- failing loudly

def test_a_page_that_cannot_be_fetched_fails_the_read():
    site = FixtureSite({"/events/naaic-info-session": None})
    with pytest.raises(ReadError) as e:
        read_events(site)
    assert e.value.problems == [
        "naaic-info-session: could not fetch https://www.naaic.ai/events/naaic-info-session: HTTP Error 404: Not Found"]


def test_an_unreadable_date_fails_the_read_and_names_every_event():
    pages = {}
    for slug in ("naaic-info-session", "annual-conference-2025"):
        pages[f"/events/{slug}"] = re.sub(
            r'(<div class="date">.*?</div><div>)', r"\1Sometime in ", event_page(slug), count=1, flags=re.S)
    with pytest.raises(ReadError) as e:
        read_events(FixtureSite(pages))
    assert [p.split(":")[0] for p in e.value.problems] == ["annual-conference-2025", "naaic-info-session"]
    assert all("unreadable date" in p for p in e.value.problems)


def test_a_missing_list_page_fails_the_read():
    with pytest.raises(ReadError):
        read_events(FixtureSite({"/past-events": None}))


def test_a_redesigned_page_fails_the_read():
    with pytest.raises(ValueError, match="layout"):
        event_from_page("x", "<html><body><h1>New design</h1></body></html>")


def test_a_page_without_a_title_fails():
    html = event_page("naaic-info-session").replace("NAAIC Introductory Info Session</h1>", "</h1>")
    with pytest.raises(ValueError, match="no title"):
        event_from_page("naaic-info-session", html)


def test_a_redesigned_list_page_fails():
    with pytest.raises(ValueError):
        list_page_entries("<html><body>No events here</body></html>")


def test_an_empty_upcoming_list_is_not_an_error():
    upcoming = page("upcoming-events.html")
    start = upcoming.index('<div role="list" class="event1_list w-dyn-items">')
    end = upcoming.index('<div class="button-group padding-top padding-medium">', start)
    empty = upcoming[:start] + '<div class="w-dyn-empty"><div>No items found.</div></div></div>' + upcoming[end:]
    assert list_page_entries(empty) == {}
