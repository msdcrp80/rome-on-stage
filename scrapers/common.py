"""Shared helpers: the Event record, a polite HTTP session, Italian date words."""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field, asdict
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

ROME = ZoneInfo("Europe/Rome")

# Identify honestly and go slowly: this is a personal calendar, not a crawler.
USER_AGENT = "rome-on-stage/1.0 (personal events calendar; one run per day)"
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
    # For a show that runs over several days and whose site gives no per-night
    # times: `start` is midnight of the first day and `end` is the last day.
    end: date | None = None

    @property
    def id(self) -> str:
        key = f"{self.source}|{self.url}|{self.start.isoformat()}"
        return hashlib.sha1(key.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["start"] = self.start.isoformat()
        d["end"] = self.end.isoformat() if self.end else None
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

    @staticmethod
    def _retry(call, tries: int = 3):
        """Retry dropped connections, timeouts and server errors (5xx), which small
        theatre sites have now and then."""
        for i in range(tries):
            try:
                r = call()
                if r.status_code < 500 or i == tries - 1:
                    return r
            except (requests.ConnectionError, requests.Timeout):
                if i == tries - 1:
                    raise
            time.sleep(20 * (i + 1))

    def get(self, url: str, **kw) -> str:
        self._wait()
        kw.setdefault("timeout", 40)
        r = self._retry(lambda: self.s.get(url, **kw))
        r.raise_for_status()
        r.encoding = r.encoding or "utf-8"
        return r.text

    def post(self, url: str, data: dict, **kw) -> str:
        self._wait()
        kw.setdefault("timeout", 40)
        r = self._retry(lambda: self.s.post(url, data=data, **kw))
        r.raise_for_status()
        return r.text


def rome(y: int, m: int, d: int, hh: int = 0, mm: int = 0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=ROME)


def run_or_day(title: str, first: date, last: date, **kw) -> "Event":
    """An event known only by its dates (no showtimes)."""
    return Event(title=title, start=rome(first.year, first.month, first.day),
                 end=last if last != first else None, **kw)


_MON = r"([A-Za-zàèéìòù]{3,})"
_RANGE = re.compile(
    r"(\d{1,2})(?:\s+" + _MON + r")?(?:\s+(\d{4}))?\s*(?:-|–|al|all')\s*(\d{1,2})\s+" + _MON + r"\s+(\d{4})",
    re.I)
_SINGLE = re.compile(r"(\d{1,2})\s+" + _MON + r"\s+(\d{4})", re.I)


def parse_it_range(text: str) -> tuple[date, date] | None:
    """'15 - 19 dic 2026', '17 dic 2026 - 06 gen 2027', 'dal 13 al 18 aprile 2027',
    'dal 30 dicembre 2026 al 4 gennaio 2027', '29 dic 2026' -> (first day, last day)."""
    m = _RANGE.search(text)
    if m:
        d1, m1, y1, d2, m2, y2 = m.groups()
        mo2 = MONTHS_IT.get(m2.lower()) or MONTHS_IT.get(m2.lower()[:3])
        mo1 = (MONTHS_IT.get(m1.lower()) or MONTHS_IT.get(m1.lower()[:3])) if m1 else mo2
        if mo1 and mo2:
            y2 = int(y2)
            y1 = int(y1) if y1 else (y2 if mo1 <= mo2 else y2 - 1)
            try:
                return date(y1, mo1, int(d1)), date(y2, mo2, int(d2))
            except ValueError:
                pass
    m = _SINGLE.search(text)
    if m:
        mo = MONTHS_IT.get(m.group(2).lower()) or MONTHS_IT.get(m.group(2).lower()[:3])
        if mo:
            d = date(int(m.group(3)), mo, int(m.group(1)))
            return d, d
    return None


def year_in_range(month: int, rng: tuple[date, date]) -> int:
    """The year that puts `month` inside the range."""
    for y in range(rng[0].year, rng[1].year + 1):
        if (rng[0].year, rng[0].month) <= (y, month) <= (rng[1].year, rng[1].month):
            return y
    return rng[1].year


def tidy_title(t: str) -> str:
    """'AGGIUNGI UN POSTO A TAVOLA' -> 'Aggiungi un posto a tavola' (sites shout)."""
    t = " ".join(t.split())
    letters = [c for c in t if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        words = t.split()
        if len(words) <= 4:
            return " ".join(w[:1] + w[1:].lower() for w in words)
        return t[:1] + t[1:].lower()
    return t
