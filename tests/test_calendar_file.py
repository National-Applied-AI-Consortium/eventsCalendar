"""The calendar file and event files."""
from __future__ import annotations

import datetime as dt
import re

import pytest

from naaic_events.calendar_file import calendar_file, escape, event_file, fold
from naaic_events.dates import read_when
from naaic_events.event import Event
from naaic_events.site_reader import read_events

NOW = dt.datetime(2026, 12, 1, 12, 0, 0, tzinfo=dt.timezone.utc)
BASE = "https://example.org/calendar/"


def make(slug="an-event", date="December 10, 2026", time="12:00 - 1:00 PM ET", all_dates="", **kw):
    return Event(slug=slug, title=kw.pop("title", "An event"), page=f"https://www.naaic.ai/events/{slug}",
                 when=read_when(date, time, all_dates), date_text=date, time_text=time,
                 all_dates=all_dates, **kw)


def unfold(data: bytes) -> list[str]:
    return data.decode("utf-8").replace("\r\n ", "").split("\r\n")[:-1]


def vevents(lines: list[str]) -> list[list[str]]:
    blocks, current = [], None
    for line in lines:
        if line == "BEGIN:VEVENT":
            current = []
        if current is not None:
            current.append(line)
        if line == "END:VEVENT":
            blocks.append(current)
            current = None
    return blocks


def prop(block: list[str], name: str) -> str:
    return next(line.split(":", 1)[1] for line in block if re.match(rf"{name}[;:]", line))


# ------------------------------------------------------------------ lines

def test_fold_keeps_lines_within_75_octets_and_unfolds_to_the_original():
    line = "DESCRIPTION:" + "Café “quoted” — " * 20 + "日本語テキスト" * 10
    folded = fold(line)
    parts = folded.split("\r\n")
    assert all(len(p.encode("utf-8")) <= 75 for p in parts)
    assert all(p.startswith(" ") for p in parts[1:])
    assert folded.replace("\r\n ", "") == line
    for p in parts:
        p.encode("utf-8").decode("utf-8")  # no character split across lines


def test_fold_leaves_short_lines_alone():
    assert fold("SUMMARY:Short") == "SUMMARY:Short"
    exactly = "X" * 75
    assert fold(exactly) == exactly
    assert fold(exactly + "Y") == exactly + "\r\n Y"


def test_escape_text():
    assert escape("a,b;c\\d\ne\r\nf") == "a\\,b\\;c\\\\d\\ne\\nf"


def test_every_line_ends_in_crlf_and_fits():
    events = [make(title="Ünïcödé, “long” title; " * 6, location="Room 1, Building B; Floor 2",
                   summary="Ñ" * 200)]
    data = calendar_file(events, NOW, BASE)
    assert data.endswith(b"\r\n")
    assert b"\n" not in data.replace(b"\r\n", b"")
    assert all(len(line) <= 75 for line in data.split(b"\r\n"))
    assert prop(vevents(unfold(data))[0], "SUMMARY") == escape("Ünïcödé, “long” title; " * 6)


# ---------------------------------------------------------------- events

def test_timed_event_in_utc():
    block = vevents(unfold(calendar_file([make()], NOW, BASE)))[0]
    assert prop(block, "UID") == "an-event@naaic.ai"
    assert prop(block, "DTSTAMP") == "20261201T120000Z"
    assert prop(block, "DTSTART") == "20261210T170000Z"
    assert prop(block, "DTEND") == "20261210T180000Z"
    assert not any(line.startswith("X-MICROSOFT-CDO-ALLDAYEVENT") for line in block)
    assert prop(block, "TRANSP") == "TRANSPARENT"


def test_central_time_in_utc():
    block = vevents(unfold(calendar_file([make(time="9:00 AM - 5:00 PM CST")], NOW, BASE)))[0]
    assert prop(block, "DTSTART") == "20261210T150000Z"
    assert prop(block, "DTEND") == "20261210T230000Z"


def test_all_day_event_has_exclusive_end_and_the_microsoft_property():
    one_day = make(time="")
    span = make(slug="conference", date="April 14, 2027", time="All Day", all_dates="April 14-16, 2027")
    a, b = vevents(unfold(calendar_file([one_day, span], NOW, BASE)))
    assert "DTSTART;VALUE=DATE:20261210" in a and "DTEND;VALUE=DATE:20261211" in a
    assert "DTSTART;VALUE=DATE:20270414" in b and "DTEND;VALUE=DATE:20270417" in b
    assert "X-MICROSOFT-CDO-ALLDAYEVENT:TRUE" in a and "X-MICROSOFT-CDO-ALLDAYEVENT:TRUE" in b


def test_description_is_plain_text_in_order():
    ev = make(link="https://zoom.example/j/1", link_label="Register", summary="What it is.",
              all_dates="12/10, 12/17 & 12/24")
    block = vevents(unfold(calendar_file([ev], NOW, BASE)))[0]
    assert prop(block, "DESCRIPTION") == escape(
        "Register: https://zoom.example/j/1\n\n"
        "What it is.\n\n"
        "All dates: 12/10, 12/17 & 12/24\n\n"
        "Event page: https://www.naaic.ai/events/an-event\n\n"
        "Event file: https://example.org/calendar/events/an-event.ics")
    assert not any(line.startswith(("X-ALT-DESC", "BEGIN:VALARM")) for line in block)


def test_description_leaves_out_what_the_website_does_not_say():
    block = vevents(unfold(calendar_file([make()], NOW, BASE)))[0]
    assert prop(block, "DESCRIPTION") == escape(
        "Event page: https://www.naaic.ai/events/an-event\n\n"
        "Event file: https://example.org/calendar/events/an-event.ics")
    assert not any(line.startswith("LOCATION") for line in block)


# ------------------------------------------------------------- the files

def test_calendar_file_has_its_name_and_every_event(site):
    events = read_events(site)
    lines = unfold(calendar_file(events, NOW, BASE))
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR"
    assert "X-WR-CALNAME:NAAIC events" in lines
    assert "METHOD:PUBLISH" in lines
    # the refresh hint matches the publishing schedule (every 3 hours)
    assert "REFRESH-INTERVAL;VALUE=DURATION:PT3H" in lines and "X-PUBLISHED-TTL:PT3H" in lines
    blocks = vevents(lines)
    assert [prop(b, "UID") for b in blocks] == [f"{e.slug}@naaic.ai" for e in events]
    for block in blocks:
        for name in ("UID", "DTSTAMP", "DTSTART", "DTEND", "SUMMARY"):
            prop(block, name)


def test_event_file_holds_the_same_event_as_the_calendar_file(site):
    events = read_events(site)
    calendar = vevents(unfold(calendar_file(events, NOW, BASE)))
    for ev, block in zip(events, calendar):
        lines = unfold(event_file(ev, NOW, BASE))
        assert vevents(lines) == [block]
        assert lines[0] == "BEGIN:VCALENDAR" and "METHOD:PUBLISH" in lines


def test_output_is_the_same_for_the_same_now(site):
    events = read_events(site)
    assert calendar_file(events, NOW, BASE) == calendar_file(read_events(site), NOW, BASE)
    later = NOW + dt.timedelta(hours=3)
    assert calendar_file(events, NOW, BASE) != calendar_file(events, later, BASE)


@pytest.mark.parametrize("slug", ["national-ai-conference-2027", "exploring-ai-education-opportunities-with-dell-technologies"])
def test_real_event_files_match_the_website(site, slug):
    ev = next(e for e in read_events(site) if e.slug == slug)
    block = vevents(unfold(event_file(ev, NOW, BASE)))[0]
    description = prop(block, "DESCRIPTION")
    assert description.startswith(escape(f"{ev.link_label}: {ev.link}"))
    assert escape(ev.summary) in description
    assert description.endswith(escape(f"Event file: {BASE}events/{slug}.ics"))
