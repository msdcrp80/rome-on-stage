"""Auditorium Parco della Musica, Fondazione Musica per Roma (auditorium.com).

The listing at /it/eventi/page/N/ shows event cards with genre, title, date,
time and hall. Concerts that link to santacecilia.it are skipped: the
santacecilia scraper already has them with exact times.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, rome

BASE = "https://www.auditorium.com"
LIST = BASE + "/it/eventi/page/{n}/"
VENUE = "Auditorium Parco della Musica"
MAX_PAGES = 80

DATE_RE = re.compile(r"(\d{1,2})\s+([A-Za-zàèéìòù]+)\s+(\d{4})")
TIME_RE = re.compile(r"(\d{1,2})[:.](\d{2})")


def _parse_card(card) -> Event | None:
    link = card.select_one("a.apm-card-link")
    if not link:
        return None
    href = link.get("href", "")
    if "santacecilia.it" in href:
        return None
    title = link.select_one(".text-card-title")
    sub = link.select_one(".text-subtitle")
    intro = link.select_one(".text-intro")
    hall = link.select_one(".text-body-small")
    label = link.select_one(".text-label")
    info = link.select_one(".event-info-flex")  # alternative card layout
    date_txt = (sub.get_text(" ", strip=True) if sub else "") + " " + \
               (intro.get_text(" ", strip=True) if intro else "")
    hall_txt = hall.get_text(" ", strip=True) if hall else ""
    if info:  # "Sabato 26 Dicembre 2026, h. 20:00 - Sala Petrassi"
        t = info.get_text(" ", strip=True)
        date_txt = t
        if " - " in t:
            hall_txt = t.rsplit(" - ", 1)[1]
    m = DATE_RE.search(date_txt)
    if not (title and m):
        return None
    month = MONTHS_IT.get(m.group(2).lower())
    if not month:
        return None
    tm = TIME_RE.search(date_txt.split(m.group(0), 1)[1])
    hh, mm = (int(tm.group(1)), int(tm.group(2))) if tm else (0, 0)
    cats = [c.strip() for c in (label.get_text(" ", strip=True) if label else "").split("|") if c.strip()]
    ticket = card.select_one("a.event-ticket-link")
    return Event(
        title=title.get_text(" ", strip=True),
        start=rome(int(m.group(3)), month, int(m.group(1)), hh, mm),
        venue=VENUE, hall=hall_txt,
        category=cats[0] if cats else "",
        tags=cats[1:],
        organizer="Fondazione Musica per Roma",
        url=href if href.startswith("http") else BASE + href,
        ticket_url=(BASE + ticket["href"]) if ticket and ticket["href"].startswith("/") else (ticket["href"] if ticket else ""),
        source="auditorium",
    )


def scrape(f: Fetcher) -> list[Event]:
    events: dict[str, Event] = {}
    for n in range(1, MAX_PAGES + 1):
        try:
            html = f.get(LIST.format(n=n))
        except Exception as e:  # past the last page the site answers 404
            if "404" in str(e):
                break
            raise
        soup = BeautifulSoup(html, "html.parser")
        # Skip the "In primo piano" carousel, which repeats listed events.
        cards = [c for c in soup.select("div.event-card") if not c.find_parent(class_="swiper-slide")]
        if not cards:
            break
        for c in cards:
            ev = _parse_card(c)
            if ev:
                events[ev.id] = ev
        if not soup.select_one("a.next.page-numbers"):
            break
    return list(events.values())
