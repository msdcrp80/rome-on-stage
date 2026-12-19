"""Teatro Verde (teatroverde.it), children's theatre in Trastevere.

The "Famiglie a teatro" page lists the coming public (weekend/holiday)
performances as cards: title, groups of days per month ("2 e 3" Gennaio,
"24 e 25" Aprile), a ticket link and the show page. The show page adds the
time ("17:00") under `.event-times`. School matinées live under a separate
category ("Scuole a Teatro") and are not on this page, so they are left out.
The WordPress API exposes the shows but not their dates, hence the HTML.
The site gives no years: a date is put in the current year unless that would
place it more than two months in the past, in which case it is next year's.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, rome, tidy_title

LISTING = "https://www.teatroverde.it/famiglie-a-teatro/"
VENUE = "Teatro Verde"
_TIME = re.compile(r"(\d{1,2})[:.](\d{2})")
_SPAN = re.compile(r"(\d{1,2})\s*(?:-|–|al)\s*(\d{1,2})")


def _days(text: str) -> list[int]:
    """'19 e 20' -> [19, 20]; '3, 4 e 5' -> [3, 4, 5]; 'dal 2 al 4' -> [2, 3, 4]."""
    out: list[int] = []
    for a, b in _SPAN.findall(text):
        out += range(int(a), int(b) + 1)
    out += [int(n) for n in re.findall(r"\d{1,2}", _SPAN.sub(" ", text))]
    return sorted(set(out))


def _year(month: int, day: int, today: date) -> int:
    try:
        return today.year if date(today.year, month, day) >= today - timedelta(days=60) else today.year + 1
    except ValueError:
        return today.year


def scrape(f: Fetcher) -> list[Event]:
    today = date.today()
    listing = BeautifulSoup(f.get(LISTING), "html.parser")
    events: list[Event] = []
    seen: set[str] = set()
    for card in listing.select("article.event"):
        name = card.select_one(".say-post-card__title")
        page = next((a["href"] for a in card.select("a[href]")
                     if "teatroverde.it/spettacolo/" in a["href"]), "")
        if not name or not page or page in seen:
            continue
        if "event_category-famiglie-a-teatro" not in (card.get("class") or []):
            continue
        seen.add(page)
        ticket = next((a["href"] for a in card.select("a[href]") if "bigliett" in a.get_text().lower()), "")
        dates: list[date] = []
        for g in card.select(".event-month-group"):
            mon = g.get("data-month")
            mon = int(mon) if mon and mon.isdigit() else MONTHS_IT.get(
                g.select_one(".month-name").get_text(strip=True).lower() if g.select_one(".month-name") else "")
            days = g.select_one(".days")
            if not (mon and days):
                continue
            for d in _days(days.get_text(" ", strip=True)):
                try:
                    dates.append(date(_year(mon, d, today), mon, d))
                except ValueError:
                    pass
        dates = sorted(d for d in set(dates) if d >= today)
        if not dates:
            continue
        show = BeautifulSoup(f.get(page), "html.parser")
        times_el = show.select_one(".event-times")
        times = [(int(h), int(m)) for h, m in _TIME.findall(times_el.get_text(" ", strip=True))] if times_el else []
        title = tidy_title(name.get_text(" ", strip=True))
        kw = dict(venue=VENUE, organizer=VENUE, url=page, ticket_url=ticket,
                  source="teatroverde", tags=["bambini", "Famiglie a Teatro"])
        for d in dates:
            for hh, mm in times or [(0, 0)]:
                events.append(Event(title=title, start=rome(d.year, d.month, d.day, hh, mm), **kw))
    return events
