"""Shared helpers: the Event record, a polite HTTP session, Italian date words."""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

ROME = ZoneInfo("Europe/Rome")

# Identify honestly and go slowly: this is a personal calendar, not a crawler.
USER_AGENT = "roma-musica/1.0 (personal events calendar; one run per day)"
DELAY_SECONDS = 1.5

MONTHS_IT = {
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6,
    "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
    # abbreviations used by operaroma.it
    "gen": 1, "feb": 2, "mar": 3, "apr": 4, "mag": 5, "giu": 6,
    "lug": 7, "ago": 8, "set": 9, "ott": 10, "nov": 11, "dic": 12,
}


@dataclass
class Event:
    title: str
    start: datetime            # timezone-aware, Europe/Rome
    venue: str                 # building, e.g. "Auditorium Parco della Musica"
    hall: str = ""             # room inside it, e.g. "Sala Santa Cecilia"
    category: str = ""         # Opera / Ballet / Classical / Jazz / Pop/Rock ...
    organizer: str = ""        # who programs it
    url: str = ""              # page with details and tickets
    ticket_url: str = ""
    source: str = ""           # scraper name
    tags: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        key = f"{self.source}|{self.url}|{self.start.isoformat()}"
        return hashlib.sha1(key.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["start"] = self.start.isoformat()
        d["id"] = self.id
        return d


class Fetcher:
    """requests.Session with a fixed delay between calls to the same site."""

    def __init__(self) -> None:
        self.s = requests.Session()
        self.s.headers["User-Agent"] = USER_AGENT
        self._last = 0.0

    def _wait(self) -> None:
        gap = time.monotonic() - self._last
        if gap < DELAY_SECONDS:
            time.sleep(DELAY_SECONDS - gap)
        self._last = time.monotonic()

    def get(self, url: str, **kw) -> str:
        self._wait()
        r = self.s.get(url, timeout=40, **kw)
        r.raise_for_status()
        r.encoding = r.encoding or "utf-8"
        return r.text

    def post(self, url: str, data: dict, **kw) -> str:
        self._wait()
        r = self.s.post(url, data=data, timeout=40, **kw)
        r.raise_for_status()
        return r.text


def rome(y: int, m: int, d: int, hh: int = 0, mm: int = 0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=ROME)
