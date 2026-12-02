"""events.json and the build as a whole: the right files, all or nothing."""
from __future__ import annotations

import datetime as dt
import json

import pytest
from conftest import SAVED_EVENTS, FixtureSite

import build
from naaic_events.output import output_files, replace_folder
from naaic_events.events_json import events_json
from naaic_events.site_reader import read_events

NOW = dt.datetime(2026, 12, 1, 12, 0, 0, tzinfo=dt.timezone.utc)


def test_events_json_holds_only_what_the_website_says(site):
    data = events_json(read_events(site))
    records = json.loads(data)
    assert [r["slug"] for r in records] == [e.slug for e in read_events(site)]
    conference = next(r for r in records if r["slug"] == "national-ai-conference-2027")
    assert conference["all_day"] is True
    assert (conference["first_day"], conference["last_day"]) == ("2027-04-14", "2027-04-16")
    dell = next(r for r in records if r["slug"] == "exploring-ai-education-opportunities-with-dell-technologies")
    assert (dell["start"], dell["end"], dell["end_assumed"]) == ("2026-12-08T14:00:00-05:00", "2026-12-08T15:00:00-05:00", True)
    assert dell["time_zone"] == "America/New_York"
    text = data.decode()
    assert "2026-12-01" not in text  # no build time
    assert not any(k in r for r in records for k in ("past", "upcoming", "status", "built"))


def test_events_json_is_byte_identical_between_runs(site):
    assert events_json(read_events(site)) == events_json(read_events(FixtureSite()))
    later = NOW + dt.timedelta(days=30)
    a = output_files(read_events(site), NOW, build.BASE_URL)["events.json"]
    b = output_files(read_events(site), later, "https://events.example.org/")["events.json"]
    assert a == b


def test_output_files_are_the_calendar_file_events_json_and_one_event_file_each(site):
    files = output_files(read_events(site), NOW, build.BASE_URL)
    assert set(files) == {"naaic-events.ics", "events.json", "index.html", *(f"events/{s}.ics" for s in SAVED_EVENTS)}


def test_base_address_must_end_with_a_slash(site):
    with pytest.raises(ValueError):
        output_files(read_events(site), NOW, "https://example.org/calendar")


def test_default_base_address():
    assert build.BASE_URL == "https://national-applied-ai-consortium.github.io/eventsCalendar/"


def test_replace_folder_leaves_exactly_the_new_files(tmp_path):
    out = tmp_path / "out"
    (out / "events").mkdir(parents=True)
    (out / "events" / "removed-from-the-website.ics").write_text("old")
    (out / "naaic-events.xlsx").write_text("old")
    replace_folder(out, {"naaic-events.ics": b"new", "events/a.ics": b"a"})
    assert sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()) == ["events/a.ics", "naaic-events.ics"]
    assert [p.name for p in tmp_path.iterdir()] == ["out"]


# --------------------------------------------------------------- the build

@pytest.fixture
def run_build(tmp_path, monkeypatch, capsys):
    out = tmp_path / "out"
    monkeypatch.setattr(build, "OUT", out)

    def run(site: FixtureSite) -> tuple[int, str, str]:
        monkeypatch.setattr(build, "SiteFetcher", lambda *a, **kw: site)
        code = build.main([])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run, out


def test_build_writes_the_files_and_reports_counts(run_build):
    run, out = run_build
    code, stdout, _ = run(FixtureSite())
    assert code == 0
    assert (out / "naaic-events.ics").exists() and (out / "events.json").exists()
    assert len(list((out / "events").iterdir())) == len(SAVED_EVENTS)
    assert stdout.startswith(f"{len(SAVED_EVENTS)} events (")


def test_failed_build_exits_non_zero_and_writes_nothing(run_build):
    run, out = run_build
    run(FixtureSite())
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}

    code, _, err = run(FixtureSite({"/events/naaic-info-session": None}))
    assert code == 1
    assert "nothing written" in err and "naaic-info-session" in err
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


def test_failed_first_build_creates_no_output(run_build):
    run, out = run_build
    code, _, _ = run(FixtureSite({"/sitemap.xml": None}))
    assert code == 1
    assert not out.exists()
