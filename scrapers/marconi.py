"""Children's seasons of Teatro Marconi and Teatro Nino Manfredi (Ostia).

Both theatres run the same site platform. The page /spettacoli/per-bambini-ragazzi
lists the family shows as cards (title, 'il 09/01/2027' or 'dal 30/01/2027 al
07/02/2027', show page, ticket link). Each show page has an "Orari" box, usually
with one line per performance ('sabato 30 gennaio 2027 alle ore 15:00 e alle ore
17:30'), sometimes only a time ('ORE 15:00') for a single-day show.
The adult seasons of these theatres come from another source.
"""
from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, rome, run_or_day, tidy_title, year_in_range

SITES = {
    "marconi": ("https://www.teatromarconi.it", "Teatro Marconi"),
    "ninomanfredi": ("https://www.teatroninomanfredi.it", "Teatro Nino Manfredi"),
}

_DMY = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
_TIME = re.compile(r"\b(\d{1,2})[:.](\d{2})\b")
_MONTH = re.compile(r"\b(" + "|".join(k for k in MONTHS_IT if len(k) > 3) + r")\b(?:\s+(\d{4}))?", re.I)
_SKIP = re.compile(r"laborator|corso|matin[eé]e|per le scuole", re.I)


def _card_range(text: str) -> tuple[date, date] | None:
    ds = [date(int(y), int(m), int(d)) for d, m, y in _DMY.findall(text)]
    return (ds[0], ds[-1]) if ds else None


def _performances(lines: list[str], rng: tuple[date, date]) -> list[tuple[date, int, int]]:
    """Dated lines of the "Orari" box -> (day, hh, mm) for every performance."""
    out = []
    for line in lines:
        times = [(int(h), int(m)) for h, m in _TIME.findall(line)]
        rest = _TIME.sub(" ", line)
        prev = 0
        for mm in _MONTH.finditer(rest):
            mon = MONTHS_IT[mm.group(1).lower()]
            y = int(mm.group(2)) if mm.group(2) else year_in_range(mon, rng)
            for d in re.findall(r"\b(\d{1,2})\b", rest[prev:mm.start()]):
                try:
                    day = date(y, mon, int(d))
                except ValueError:
                    continue
                for hh, mi in times or [(0, 0)]:
                    out.append((day, hh, mi))
            prev = mm.end()
    return out


def scrape_site(f: Fetcher, source: str) -> list[Event]:
    base, venue = SITES[source]
    today = date.today()
    soup = BeautifulSoup(f.get(f"{base}/spettacoli/per-bambini-ragazzi"), "html.parser")
    events: list[Event] = []
    for box in soup.select(".speaker_box")[:35]:
        name = box.select_one(".name")
        link = box.select_one('a[href*="/spettacoli/"]')
        rng = _card_range(box.get_text(" ", strip=True))
        if not (name and link and rng) or rng[1] < today:
            continue
        title = tidy_title(name.get_text(" ", strip=True))
        if _SKIP.search(title):
            continue
        ticket = box.select_one('a[href*="bigliettoveloce"]')
        kw = dict(venue=venue, organizer=venue, url=link["href"],
                  ticket_url=ticket["href"] if ticket else "", source=source,
                  tags=["bambini", "famiglie"])
        try:
            page = BeautifulSoup(f.get(link["href"]), "html.parser")
        except Exception:
            page = None
        head = page.find("h4", string=re.compile("Orari", re.I)) if page else None
        box_text = head.find_next("ul").get_text("\n", strip=True) if head else ""
        lines = [l for l in box_text.split("\n") if l.strip()]
        perf = _performances(lines, rng)
        if not perf and rng[0] == rng[1]:
            # Single-day show whose box gives only the time(s): 'ORE 15:00'.
            perf = [(rng[0], int(h), int(m)) for h, m in _TIME.findall(box_text)]
        perf = sorted({p for p in perf if p[0] >= today})
        if perf:
            for day, hh, mi in perf:
                events.append(Event(title=title, start=rome(day.year, day.month, day.day, hh, mi), **kw))
        else:
            events.append(run_or_day(title, rng[0], rng[1], **kw))
    return events


def marconi(f: Fetcher) -> list[Event]:
    return scrape_site(f, "marconi")


def ninomanfredi(f: Fetcher) -> list[Event]:
    return scrape_site(f, "ninomanfredi")
