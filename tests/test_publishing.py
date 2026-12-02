"""Whether a build gets published: the comparison with the record and the guardrail."""
from __future__ import annotations

import datetime as dt
import re
from fractions import Fraction

import pytest
from conftest import FixtureSite, event_page

import build
import publish
from naaic_events.output import output_files, replace_folder
from naaic_events.publishing import (TooFewEvents, check_event_count, decide, failure_report,
                                     fingerprints, write_record)
from naaic_events.site_reader import read_events

NOW = dt.datetime(2026, 12, 1, 12, 0, 0, tzinfo=dt.timezone.utc)
LATER = NOW + dt.timedelta(hours=3)


def write_build(folder, events, now=NOW, base_url=build.BASE_URL):
    replace_folder(folder, output_files(events, now, base_url))
    return folder


@pytest.fixture
def events(site):
    return read_events(site)


# ------------------------------------------------------------ the guardrail

@pytest.mark.parametrize("new, old", [(90, 100), (100, 100), (120, 100), (9, 10), (0, 0), (1, 0)])
def test_up_to_ten_percent_fewer_events_passes(new, old):
    check_event_count(new, old)


@pytest.mark.parametrize("new, old", [(89, 100), (8, 10), (0, 1), (111, 124)])
def test_more_than_ten_percent_fewer_events_fails(new, old):
    with pytest.raises(TooFewEvents, match=rf"now shows {new} events.* had {old}\..*more than 10% fewer"):
        check_event_count(new, old)


def test_the_threshold_can_be_changed():
    check_event_count(99, 100, max_drop=Fraction(1, 100))
    with pytest.raises(TooFewEvents):
        check_event_count(100, 100, max_drop=Fraction(-1, 100))


# ----------------------------------------------------- publish or not

def test_first_run_publishes(tmp_path, events):
    out = write_build(tmp_path / "out", events)
    decision = decide(out, tmp_path / "published")
    assert decision.publish and "nothing published yet" in decision.reason


def test_unchanged_website_publishes_nothing_though_the_build_time_differs(tmp_path, events):
    write_record(write_build(tmp_path / "first", events, NOW), tmp_path / "published")
    out = write_build(tmp_path / "out", events, LATER)
    assert (out / "naaic-events.ics").read_bytes() != (tmp_path / "first" / "naaic-events.ics").read_bytes()
    decision = decide(out, tmp_path / "published")
    assert not decision.publish and "nothing changed" in decision.reason


def test_changed_events_publish(tmp_path, events):
    write_record(write_build(tmp_path / "first", events[1:]), tmp_path / "published")
    decision = decide(write_build(tmp_path / "out", events), tmp_path / "published")
    assert decision.publish and "the events changed" in decision.reason


def test_new_base_address_publishes_with_the_same_events(tmp_path, events):
    write_record(write_build(tmp_path / "first", events), tmp_path / "published")
    out = write_build(tmp_path / "out", events, LATER, "https://events.example.org/")
    decision = decide(out, tmp_path / "published")
    assert decision.publish and "published files changed" in decision.reason


def test_record_without_fingerprints_publishes(tmp_path, events):
    write_record(write_build(tmp_path / "first", events), tmp_path / "published")
    (tmp_path / "published" / "fingerprints.txt").unlink()
    assert decide(write_build(tmp_path / "out", events), tmp_path / "published").publish


def test_far_fewer_events_stops_the_run_unless_accepted(tmp_path, events):
    write_record(write_build(tmp_path / "first", events), tmp_path / "published")
    out = write_build(tmp_path / "out", events[: len(events) // 2])
    with pytest.raises(TooFewEvents):
        decide(out, tmp_path / "published")
    assert decide(out, tmp_path / "published", accept_drop=True).publish


def test_fingerprints_leave_out_only_the_build_time(tmp_path, events):
    a = fingerprints(write_build(tmp_path / "a", events, NOW))
    assert a == fingerprints(write_build(tmp_path / "b", events, LATER))
    assert len(a.splitlines()) == len(events) + 3
    assert "  index.html\n" in a and "  events.json\n" in a and "  naaic-events.ics\n" in a


# ------------------------------------------------------------ the command

@pytest.fixture
def folders(tmp_path, monkeypatch):
    monkeypatch.setattr(publish, "OUT", tmp_path / "out")
    monkeypatch.setattr(publish, "RECORD", tmp_path / "published")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "github-output"))
    return tmp_path


def test_check_publishes_and_writes_the_new_record(folders, events, capsys):
    write_build(folders / "out", events)
    assert publish.main(["check", "--record-to", str(folders / "record")]) == 0
    assert capsys.readouterr().out.startswith("Publish: nothing published yet")
    assert (folders / "github-output").read_text() == "publish=true\n"
    assert (folders / "record" / "events.json").read_bytes() == (folders / "out" / "events.json").read_bytes()
    assert (folders / "record" / "fingerprints.txt").read_text() == fingerprints(folders / "out")


def test_check_with_nothing_changed_writes_no_record(folders, events, capsys):
    write_record(write_build(folders / "out", events), folders / "published")
    assert publish.main(["check", "--record-to", str(folders / "record")]) == 0
    assert capsys.readouterr().out.startswith("Do not publish: nothing changed")
    assert (folders / "github-output").read_text() == "publish=false\n"
    assert not (folders / "record").exists()


def test_check_fails_on_far_fewer_events(folders, events, capsys):
    write_record(write_build(folders / "first", events), folders / "published")
    write_build(folders / "out", events[:1])
    assert publish.main(["check"]) == 1
    assert "Not published. The website now shows 1 events" in capsys.readouterr().err
    assert not (folders / "github-output").exists()


def test_check_fails_with_a_lowered_threshold(folders, events):
    write_record(write_build(folders / "out", events), folders / "published")
    assert publish.main(["check", "--max-drop", "-0.5"]) == 1


def test_check_fails_on_purpose_when_asked(folders, events, capsys):
    write_build(folders / "out", events)
    assert publish.main(["check", "--test-failure", "--record-to", str(folders / "record")]) == 1
    assert "made to fail on purpose, as a test" in capsys.readouterr().err
    assert not (folders / "github-output").exists() and not (folders / "record").exists()


def test_report_quotes_the_problems_in_plain_words(tmp_path, capsys):
    problems = tmp_path / "problems.txt"
    problems.write_text("Build failed; nothing written. 1 problem(s) reading naaic.ai:\n"
                        "  could not read the date of /events/x: 'Sometime soon'\n")
    assert publish.main(["report", "--run-url", "https://example.org/run/1", "--problems", str(problems)]) == 0
    body = capsys.readouterr().out
    assert "> could not read the date of /events/x" in body.replace(">   ", "> ")
    assert "the last run that worked" in body and "https://example.org/run/1" in body


def test_report_without_problems_says_the_publishing_step_failed():
    body = failure_report("", "https://example.org/run/1")
    assert "putting the calendar online" in body and "What went wrong" not in body


def test_a_real_build_failure_reaches_the_report(tmp_path, monkeypatch, capsys):
    """A fixture with an unreadable date: the build fails, and its message becomes the issue's text."""
    monkeypatch.setattr(build, "OUT", tmp_path / "out")
    page = re.sub(r'(<div class="date">.*?</div><div>)', r"\1Sometime in ",
                  event_page("naaic-info-session"), count=1, flags=re.S)
    monkeypatch.setattr(build, "SiteFetcher", lambda *a, **kw: FixtureSite({"/events/naaic-info-session": page}))
    assert build.main([]) == 1
    err = capsys.readouterr().err
    assert "naaic-info-session: unreadable date" in err
    assert "naaic-info-session: unreadable date" in failure_report(err, "https://example.org/run/1")
    assert not (tmp_path / "out").exists()
