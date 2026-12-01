"""index.html: the page that tells people how to subscribe."""
from __future__ import annotations

import re

from naaic_events.page import subscribe_page

GITHUB = "https://national-applied-ai-consortium.github.io/eventsCalendar/"


def test_page_shows_the_full_address_built_from_the_base_address():
    page = subscribe_page(GITHUB, "naaic-events.ics").decode()
    assert f'value="{GITHUB}naaic-events.ics"' in page
    other = subscribe_page("https://events.example.org/", "naaic-events.ics").decode()
    assert 'value="https://events.example.org/naaic-events.ics"' in other
    assert "github.io" not in other  # nothing else on the page names the old address


def test_page_links_are_relative_and_it_loads_nothing_from_outside():
    page = subscribe_page(GITHUB, "naaic-events.ics").decode()
    assert re.findall(r'href="([^"]*)"', page) == ["naaic-events.ics"]
    assert "src=" not in page and "<link" not in page and "@import" not in page


def test_page_explains_outlook_on_the_web_in_plain_words():
    page = subscribe_page(GITHUB, "naaic-events.ics").decode()
    for words in ("Add calendar", "Subscribe from web", "Copy", "within some hours", "download the calendar"):
        assert words in page
    text = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", page, flags=re.S).lower()
    for jargon in ("feed", "ics", "cron", "json", "url"):
        assert not re.search(rf"\b{jargon}\b", text), jargon


def test_page_is_readable_on_a_phone():
    page = subscribe_page(GITHUB, "naaic-events.ics").decode()
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in page
    assert page.startswith("<!DOCTYPE html>") and '<html lang="en">' in page


def test_address_is_escaped():
    page = subscribe_page('https://example.org/"a&b/', "naaic-events.ics").decode()
    assert 'value="https://example.org/&quot;a&amp;b/naaic-events.ics"' in page
