"""Accademia Nazionale di Santa Cecilia (santacecilia.it).

The concert calendar page accepts ?pg=N and returns N pages' worth of concerts
at once, so one request with a large N gives the whole announced season.
Each concert carries a Google Calendar link with its exact start time, which
is far more reliable than the visible text.
"""
from __future__ import annotations

from datetime import datetime
from urllib.parse import urlparse, parse_qs

from bs4 import BeautifulSoup

from .common import Event, Fetcher, ROME

URL = "https://santacecilia.it/concerti/calendario-concerti/?pg={pg}"
VENUE = "Auditorium Parco della Musica"
# Spaces in Rome. Anything else is the orchestra on tour abroad and is skipped.
ROME_SPACES = ("sala", "teatro studio", "spazio", "cavea", "studio", "museo degli strumenti",
               "auditorium", "roma", "aula", "teatro", "basilica", "chiesa")


def scrape(f: Fetcher) -> list[Event]:
    events: dict[str, Event] = {}
    pg = 40
    while True:
        soup = BeautifulSoup(f.get(URL.format(pg=pg)), "html.parser")
        boxes = soup.select("article.boxReplicaLoop")
        for box in boxes:
            g = box.select_one('a[href*="google.com/calendar/render"]')
            if not g:
                continue
            q = parse_qs(urlparse(g["href"]).query)
            start_s = q["dates"][0].split("/")[0]          # 20270114T193000
            start = datetime.strptime(start_s, "%Y%m%dT%H%M%S").replace(tzinfo=ROME)
            detail = q.get("details", [""])[0]
            title_el = box.select_one("h3.titolo")
            title = title_el.get_text(" ", strip=True) if title_el else q["text"][0]
            buy = next((a["href"] for a in box.select("a[href]")
                        if "Acquista" in a.get_text()), "")
            hall = q.get("location", [""])[0]
            if hall and ("," in hall or not hall.lower().startswith(ROME_SPACES)):
                continue
            ev = Event(
                title=title, start=start, venue=VENUE,
                hall=hall, category="Classical", organizer="Santa Cecilia",
                url=detail, ticket_url=buy, source="santacecilia",
            )
            events[ev.id] = ev
        # If the page was "full", there may be more: ask for a bigger page.
        if len(boxes) >= pg * 18 - 5 and pg < 200:
            pg *= 2
            continue
        break
    return list(events.values())
