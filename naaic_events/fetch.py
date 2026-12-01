"""Getting pages from naaic.ai, politely, with a local copy of each page."""
from __future__ import annotations

import time
import urllib.error
import urllib.request
from pathlib import Path

SITE = "https://www.naaic.ai"
USER_AGENT = "NAAIC-eventsCalendar/1.0 (+https://github.com/National-Applied-AI-Consortium/eventsCalendar)"
DELAY = 0.3  # seconds between requests


class FetchError(Exception):
    """A page could not be fetched."""


class SiteFetcher:
    """Fetches pages of naaic.ai by path ("/past-events") and keeps a copy in `cache`.

    With `cached=True` a page already in `cache` is read from there instead.
    """

    def __init__(self, cache: Path, cached: bool = False, delay: float = DELAY):
        self.cache, self.cached, self.delay = cache, cached, delay
        self._last = 0.0

    def __call__(self, path: str) -> str:
        copy = self.cache / (path.strip("/").replace("/", "--") or "home")
        if not (self.cached and copy.exists()):
            body = self._download(SITE + path)
            self.cache.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(body)
        return copy.read_bytes().decode("utf-8")

    def _download(self, url: str) -> bytes:
        wait = self._last + self.delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise FetchError(f"could not fetch {url}: {e}") from e
        finally:
            self._last = time.monotonic()
