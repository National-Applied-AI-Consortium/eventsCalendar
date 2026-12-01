# /// script
# requires-python = ">=3.11"
# dependencies = ["openpyxl"]
# ///
"""Prototype: read every event on naaic.ai and write the three things NAAIC could use.

    uv run build.py            # fetch the site, write out/
    uv run build.py --cached   # reuse pages already in cache/

Outputs (out/):
    naaic-events.xlsx   the list, with Past / Upcoming worked out by a formula
    naaic-events.ics    a calendar file Outlook can import or subscribe to
    events.json         the same data, for anything else
"""
import datetime as dt
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

SITE = "https://www.naaic.ai"
HERE = Path(__file__).parent
CACHE, OUT = HERE / "cache", HERE / "out"
EASTERN, CENTRAL = ZoneInfo("America/New_York"), ZoneInfo("America/Chicago")
AUDIENCES = ["College", "High School", "Faculty"]
TYPES = ["Training", "Info Session/Webinar", "Community of Practice", "Annual Conference"]


def fetch(url: str, name: str, cached: bool) -> str:
    path = CACHE / name
    if not (cached and path.exists()):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (events reader)"})
        path.write_bytes(urllib.request.urlopen(req, timeout=30).read())
        time.sleep(0.3)
    return path.read_text(encoding="utf-8")


def text(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def read_lists(cached: bool) -> dict:
    """Summary and tags per event, from the Upcoming and Past list pages."""
    found = {}
    for page in ("upcoming-events", "past-events"):
        body = fetch(f"{SITE}/{page}", f"{page}.html", cached)
        for item in re.split(r'(?=<div data-event-date=")', body)[1:]:
            link = re.search(r'href="(/events/[^"]+)"', item)
            if not link:
                continue
            summary = re.search(r"<p>(.*?)</p>", item, re.S)
            found[link.group(1).rsplit("/", 1)[1]] = {
                "summary": text(summary.group(1)) if summary else "",
                "tags": [text(t) for t in re.findall(r"tag-text[^>]*>(.*?)</div>", item, re.S)],
            }
    return found


def read_event(slug: str, cached: bool) -> dict:
    body = fetch(f"{SITE}/events/{slug}", f"event-{slug}.html", cached)
    head = body[body.find("heading-style-h2") - 30 :]
    head = head[: head.find("content29_content-wrapper")]

    def field(cls):
        m = re.search(rf'<div class="{cls}">.*?</div><div>(.*?)</div>', head, re.S)
        return text(m.group(1)) if m else ""

    title = re.search(r"<h1[^>]*>(.*?)</h1>", head, re.S)
    dates = re.search(r'multiple-day-div[^"]*"><div>(.*?)</div>', head, re.S)
    button = re.search(r'<a href="([^"]*)"[^>]*class="button[^"]*"', head)
    link = html.unescape(button.group(1)) if button else ""
    return {
        "slug": slug,
        "url": f"{SITE}/events/{slug}",
        "title": text(title.group(1)) if title else slug,
        "date_text": field("date"),
        "time_text": field("time"),
        "location": field("location"),
        "dates_text": text(dates.group(1)) if dates else "",
        "link": "" if link in ("", "#") else link,
    }


CLOCK = r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?"


def parse_when(ev: dict) -> None:
    """Add start/end (timezone-aware), all_day, end_date and a note about any guess."""
    day = dt.datetime.strptime(ev["date_text"], "%B %d, %Y").date()
    t = ev["time_text"]
    zone = CENTRAL if re.search(r"\bC[SD]?T\b", t) else EASTERN
    ev["note"] = ""
    ev["end_date"] = day
    m = re.search(rf"{CLOCK}(?:\s*(?:-|–|to)\s*{CLOCK})?", t, re.I)
    if not m or not (m.group(3) or m.group(6)):
        ev["all_day"] = True
        ev["start"] = ev["end"] = None
        # A conference written like "April 14-16, 2027" spans those days.
        span = re.fullmatch(r"([A-Z][a-z]+) (\d{1,2})\s*[-–]\s*(\d{1,2}), (\d{4})", ev["dates_text"])
        if span:
            ev["end_date"] = dt.datetime.strptime(f"{span[1]} {span[3]}, {span[4]}", "%B %d, %Y").date()
        elif t and t.lower() != "all day":
            ev["note"] = f'No time on the page ("{t}")'
        elif not t:
            ev["note"] = "No time on the page"
        ev["day"] = day
        return

    def clock(h, mins, ampm):
        h = int(h) % 12 + (12 if ampm.upper() == "PM" else 0)
        return dt.datetime.combine(day, dt.time(h, int(mins or 0)), zone)

    end_ampm = m.group(6) or m.group(3)
    start_ampm = m.group(3) or end_ampm
    ev["start"] = clock(m.group(1), m.group(2), start_ampm)
    if m.group(4):
        ev["end"] = clock(m.group(4), m.group(5), end_ampm)
        if ev["end"] <= ev["start"]:  # "11:00 - 1:00 PM"
            ev["start"] -= dt.timedelta(hours=12)
    else:
        ev["end"] = ev["start"] + dt.timedelta(hours=1)
        ev["note"] = "No end time on the page; one hour assumed"
    ev["all_day"] = False
    ev["day"] = day
    if ev["dates_text"]:
        ev["note"] = (ev["note"] + ". " if ev["note"] else "") + "Several sessions; only the first is dated"


def load(cached: bool) -> list[dict]:
    CACHE.mkdir(exist_ok=True)
    sitemap = fetch(f"{SITE}/sitemap.xml", "sitemap.xml", cached)
    slugs = set(re.findall(r"<loc>https://www\.naaic\.ai/events/([^<]+)</loc>", sitemap))
    lists = read_lists(cached)
    slugs |= set(lists)
    events = []
    for slug in sorted(slugs):
        ev = read_event(slug, cached)
        extra = lists.get(slug, {"summary": "", "tags": []})
        tags = extra["tags"]
        ev["summary"] = extra["summary"]
        ev["audience"] = ", ".join(t for t in tags if t in AUDIENCES)
        ev["type"] = ", ".join(t for t in tags if t in TYPES)
        ev["partner"] = ", ".join(t for t in tags if t not in AUDIENCES + TYPES)
        parse_when(ev)
        events.append(ev)
    events.sort(key=lambda e: (e["day"], e["start"] or dt.datetime.min.replace(tzinfo=EASTERN)), reverse=True)
    return events


def clock_text(d: dt.datetime | None) -> str:
    return d.strftime("%-I:%M %p") if d else ""


# ---------------------------------------------------------------- Excel list

def write_xlsx(events: list[dict], path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Events"
    cols = ["Status", "Date", "Ends", "Starts", "Finishes", "Time zone", "Event", "Type", "Audience",
            "Partner", "Where", "All dates (as written)", "Event page", "Sign-up or recording link", "Check"]
    ws.append(cols)
    for i, ev in enumerate(events, start=2):
        zone = "" if ev["all_day"] else ("Central" if ev["start"].tzinfo is CENTRAL else "Eastern")
        ws.append([
            f'=IF(C{i}<TODAY(),"Past","Upcoming")', ev["day"], ev["end_date"],
            "All day" if ev["all_day"] else clock_text(ev["start"]), clock_text(ev["end"]), zone,
            ev["title"], ev["type"], ev["audience"], ev["partner"], ev["location"], ev["dates_text"],
            ev["url"], ev["link"], ev["note"],
        ])
        for col in ("B", "C"):
            ws[f"{col}{i}"].number_format = "ddd d mmm yyyy"
        for col in ("M", "N"):
            cell = ws[f"{col}{i}"]
            if cell.value:
                cell.hyperlink = cell.value
                cell.font = Font(color="0563C1", underline="single")
    last = len(events) + 1
    table = Table(displayName="Events", ref=f"A1:O{last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False)
    ws.add_table(table)
    for col, width in zip("ABCDEFGHIJKLMNO", [11, 17, 17, 10, 10, 10, 60, 22, 22, 16, 24, 30, 40, 40, 38]):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    rows = f"A2:O{last}"
    ws.conditional_formatting.add(rows, FormulaRule(formula=['$A2="Upcoming"'], fill=PatternFill("solid", bgColor="E2F0D9")))
    ws.conditional_formatting.add(rows, FormulaRule(formula=['$A2="Past"'], font=Font(color="808080")))

    about = wb.create_sheet("About")
    about.column_dimensions["A"].width = 110
    lines = [
        ("NAAIC events spreadsheet (prototype)", True),
        (f"Read from naaic.ai on {dt.date.today():%d %B %Y}: {len(events)} events.", False),
        ("", False),
        ("Status works itself out: an event turns from Upcoming to Past the day after its last date. Nobody edits it.", False),
        ("Use the arrow on the Status heading to show only upcoming events.", False),
        ("The Check column says where the website left something out, such as an end time.", False),
        ("Every time shown is the time written on the website, in the time zone named beside it.", False),
        ("Trainings with several sessions show their first date. The other dates are in 'All dates (as written)'.", False),
    ]
    for line, bold in lines:
        about.append([line])
        cell = about.cell(row=about.max_row, column=1)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell.font = Font(bold=bold, size=14 if bold else 11)
    wb.save(path)


# ------------------------------------------------------------- calendar file

def ics_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> str:
    raw, parts = line.encode(), []
    while len(raw) > 73:
        cut = 73
        while (raw[cut] & 0xC0) == 0x80:  # don't split a multi-byte character
            cut -= 1
        parts.append(raw[:cut].decode())
        raw = raw[cut:]
    parts.append(raw.decode())
    return "\r\n ".join(parts)


def write_ics(events: list[dict], path: Path) -> None:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//NAAIC//Events from naaic.ai//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:NAAIC events", "X-WR-TIMEZONE:America/New_York",
             "REFRESH-INTERVAL;VALUE=DURATION:P1D", "X-PUBLISHED-TTL:P1D"]
    for ev in events:
        about = [ev["summary"]] if ev["summary"] else []
        if ev["dates_text"]:
            about.append(f"All dates: {ev['dates_text']}")
        if ev["link"]:
            about.append(f"Sign up or watch: {ev['link']}")
        about.append(f"Details: {ev['url']}")
        lines += ["BEGIN:VEVENT", f"UID:{ev['slug']}@naaic.ai", f"DTSTAMP:{stamp}"]
        if ev["all_day"]:
            lines += [f"DTSTART;VALUE=DATE:{ev['day']:%Y%m%d}",
                      f"DTEND;VALUE=DATE:{ev['end_date'] + dt.timedelta(days=1):%Y%m%d}"]
        else:
            utc = dt.timezone.utc
            lines += [f"DTSTART:{ev['start'].astimezone(utc):%Y%m%dT%H%M%SZ}",
                      f"DTEND:{ev['end'].astimezone(utc):%Y%m%dT%H%M%SZ}"]
        lines += [f"SUMMARY:{ics_escape(ev['title'])}", f"LOCATION:{ics_escape(ev['location'])}",
                  f"DESCRIPTION:{ics_escape(chr(10).join(about))}", f"URL:{ev['url']}",
                  "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    path.write_bytes(("\r\n".join(fold(l) for l in lines) + "\r\n").encode())


def write_json(events: list[dict], path: Path) -> None:
    def plain(ev):
        return {k: (v.isoformat() if isinstance(v, (dt.date, dt.datetime)) else v) for k, v in ev.items()}
    path.write_text(json.dumps([plain(e) for e in events], indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    events = load(cached="--cached" in sys.argv)
    write_xlsx(events, OUT / "naaic-events.xlsx")
    write_ics(events, OUT / "naaic-events.ics")
    write_json(events, OUT / "events.json")
    today = dt.date.today()
    upcoming = [e for e in events if e["end_date"] >= today]
    print(f"{len(events)} events, {len(upcoming)} upcoming, {sum(bool(e['note']) for e in events)} with a note")
