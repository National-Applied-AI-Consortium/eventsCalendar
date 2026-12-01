"""Reading dates and times as the website writes them, case by case."""
from __future__ import annotations

import datetime as dt

import pytest

from naaic_events.dates import CENTRAL, EASTERN, DateError, read_when

D = dt.date(2026, 12, 10)


def at(h, m=0, zone=EASTERN, day=D):
    return dt.datetime.combine(day, dt.time(h, m), zone)


@pytest.mark.parametrize("time_text, start, end", [
    ("12:00 - 1:00 PM EST", at(12), at(13)),
    ("1:00 - 2:00 PM ET", at(13), at(14)),
    ("2:00 to 3:00 PM EST", at(14), at(15)),
    ("10:00 AM to 4:30 PM EST", at(10), at(16, 30)),
    ("9:00 AM - 5 PM EST", at(9), at(17)),
    ("10:00 AM to 3 PM ET", at(10), at(15)),
    ("6:00 PM to 8:00 PM ET", at(18), at(20)),
    ("9:00 - 10:00 AM EST", at(9), at(10)),
    ("11:00 - 1:00 PM ET", at(11), at(13)),  # the start is in the morning
    ("12:00 - 1:00 PM", at(12), at(13)),  # no zone: Eastern
    ("1:00 – 2:00 PM ET", at(13), at(14)),  # en dash
    ("9:00 AM - 5:00 PM CST", at(9, zone=CENTRAL), at(17, zone=CENTRAL)),
    ("9:00 AM - 5:00 PM CT", at(9, zone=CENTRAL), at(17, zone=CENTRAL)),
    ("9:00 AM - 5:00 PM Central", at(9, zone=CENTRAL), at(17, zone=CENTRAL)),
])
def test_start_and_end(time_text, start, end):
    w = read_when("December 10, 2026", time_text)
    assert (w.start, w.end, w.end_assumed, w.all_day) == (start, end, False, False)
    assert w.start.tzinfo is start.tzinfo
    assert w.first_day == w.last_day == D


@pytest.mark.parametrize("time_text, start", [
    ("12:00 PM ET", at(12)),
    ("6:30 PM ET", at(18, 30)),
    ("11:00 AM ET", at(11)),
    ("3:00 PM EST", at(15)),
    ("12:00 AM ET", at(0)),
])
def test_no_end_time_assumes_one_hour(time_text, start):
    w = read_when("December 10, 2026", time_text)
    assert w.start == start
    assert w.end == start + dt.timedelta(hours=1)
    assert w.end_assumed


def test_eastern_follows_daylight_saving():
    # The site writes "EST" all year; the time is the clock time in the Eastern zone.
    w = read_when("October 24, 2025", "12:00 to 2:00 PM EST")
    assert w.start.utcoffset() == dt.timedelta(hours=-4)
    w = read_when("December 10, 2026", "12:00 to 2:00 PM EST")
    assert w.start.utcoffset() == dt.timedelta(hours=-5)


@pytest.mark.parametrize("time_text", ["", "All Day", "all day", "TBD"])
def test_no_time_is_all_day(time_text):
    w = read_when("December 10, 2026", time_text)
    assert w.all_day and w.start is None and w.end is None
    assert w.first_day == w.last_day == D


@pytest.mark.parametrize("all_dates, last", [
    ("April 14-16, 2027", dt.date(2027, 4, 16)),
    ("April 14 - 16, 2027", dt.date(2027, 4, 16)),
    ("April 14–16, 2027", dt.date(2027, 4, 16)),
    ("", dt.date(2027, 4, 14)),
    ("4/14/27 & 4/16/27", dt.date(2027, 4, 14)),  # other free text is not read
])
def test_all_day_range(all_dates, last):
    w = read_when("April 14, 2027", "All Day", all_dates)
    assert (w.first_day, w.last_day) == (dt.date(2027, 4, 14), last)


def test_range_on_a_timed_event_is_not_read():
    w = read_when("October 6, 2026", "6:00 PM to 8:00 PM ET", "October 6-14, 2026")
    assert w.last_day == dt.date(2026, 10, 6)
    assert w.start == at(18, day=dt.date(2026, 10, 6))


def test_range_that_does_not_start_on_the_date_fails():
    with pytest.raises(DateError):
        read_when("April 13, 2027", "All Day", "April 14-16, 2027")


@pytest.mark.parametrize("date_text", ["", "TBD", "Dec 10, 2026", "12/10/2026", "December 32, 2026", "Spring 2027"])
def test_unreadable_date_fails(date_text):
    with pytest.raises(DateError, match="unreadable date"):
        read_when(date_text, "12:00 PM ET")


@pytest.mark.parametrize("time_text", [
    "12:00 - 1:00",  # no AM or PM
    "13:00 PM ET",
    "12:75 PM ET",
    "2:00 - 1:00 PM ET",  # ends before it starts
    "12:00 PM PT",
    "11:00 AM MST",
    "12:00 PM Pacific",
])
def test_unreadable_time_fails(time_text):
    with pytest.raises(DateError):
        read_when("December 10, 2026", time_text)
