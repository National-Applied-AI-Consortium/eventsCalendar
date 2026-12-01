"""Saved copies of naaic.ai pages, served to the reader in place of the website."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
SAVED_EVENTS = sorted(p.stem for p in (FIXTURES / "events").glob("*.html"))


def page(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def event_page(slug: str) -> str:
    return page(f"events/{slug}.html")


def only_saved_events(site_page: str) -> str:
    """A saved sitemap or list page cut down to the events whose pages are saved too."""
    if site_page.lstrip().startswith("<?xml"):
        keep = lambda entry: any(f"/events/{s}</loc>" in entry for s in SAVED_EVENTS)
        entries = re.split(r"(?=<url>)", site_page)
        return "".join(e for e in entries if "/events/" not in e or keep(e))
    items = re.split(r'(?=<div data-event-date=")', site_page)
    keep = lambda item: any(f'href="/events/{s}"' in item for s in SAVED_EVENTS)
    return items[0] + "".join(i for i in items[1:] if keep(i))


class FixtureSite:
    """Serves the saved pages by site path; never touches the network."""

    def __init__(self, overrides: dict[str, str] | None = None):
        self.pages = {
            "/sitemap.xml": only_saved_events(page("sitemap.xml")),
            "/upcoming-events": only_saved_events(page("upcoming-events.html")),
            "/past-events": only_saved_events(page("past-events.html")),
            **{f"/events/{slug}": event_page(slug) for slug in SAVED_EVENTS},
            **(overrides or {}),
        }
        self.requested: list[str] = []

    def __call__(self, path: str) -> str:
        from naaic_events.fetch import FetchError

        self.requested.append(path)
        if path not in self.pages or self.pages[path] is None:
            raise FetchError(f"could not fetch https://www.naaic.ai{path}: HTTP Error 404: Not Found")
        return self.pages[path]


@pytest.fixture
def site() -> FixtureSite:
    return FixtureSite()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Fail any test that tries to reach the network."""
    import socket

    def refuse(*args, **kwargs):
        raise RuntimeError("tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
