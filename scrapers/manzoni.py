"""Teatro Manzoni (teatromanzoniroma.it).

The programme page (/programma/) lists the current and coming shows. Each show
page has its date range in `.evSing__info__date h2` ("14 Dicembre 2026 -
16 Dicembre 2026") and, for short engagements, one line per performance under
"Dettaglio orari" ("lunedì 14 dicembre ore 21"). Longer runs give no times and
become runs. Year-long series pages (talks, the children's season) are skipped.
The site's Events Manager API needs a login, so the HTML is read instead.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, parse_it_range, rome, run_or_day, tidy_title, year_in_range

BASE = "https://teatromanzoniroma.it/programma/"
LONGEST_RUN = 60  # days; longer entries are season placeholders, not shows
_LINE = re.compile(r"(\d{1,2})\s+([a-zà-ù]+)\b(.*)", re.I)
_TIME = re.compile(r"ore\s+(\d{1,2})(?:[.:](\d{2}))?", re.I)


def scrape(f: Fetcher) -> list[Event]:
    listing = BeautifulSoup(f.get(BASE), "html.parser")
    links = sorted({a["href"] for a in listing.select(f'a[href^="{BASE}"]')
                    if "/categorie/" not in a["href"] and a["href"].rstrip("/") != BASE.rstrip("/")})
    events: list[Event] = []
    for url in links:
        soup = BeautifulSoup(f.get(url), "html.parser")
        when = soup.select_one(".evSing__info__date h2")
        name = soup.select_one(".evSing__info__title h1")
        rng = parse_it_range(when.get_text(" ", strip=True)) if when else None
        if not (rng and name) or (rng[1] - rng[0]).days > LONGEST_RUN:
            continue
        main, _, rest = name.get_text(" ", strip=True).partition(" (")
        title = tidy_title(main) + (f" ({rest}" if rest else "")
        title = title[:1].upper() + title[1:]
        ticket = next((a["href"] for a in soup.select(".evSing a[href]")
                       if "biglietto" in a["href"] or "ticket" in a["href"]), None)
        kw = dict(venue="Teatro Manzoni", organizer="Teatro Manzoni", url=url,
                  ticket_url=ticket, source="manzoni")
        found = False
        for line in soup.select(".evSing__info > div.h5"):
            m = _LINE.search(line.get_text(" ", strip=True))
            mon = m and MONTHS_IT.get(m.group(2).lower())
            if not mon:
                continue
            y = year_in_range(mon, rng)
            for t in _TIME.finditer(m.group(3)) or ():
                events.append(Event(title=title, start=rome(y, mon, int(m.group(1)),
                                                            int(t.group(1)), int(t.group(2) or 0)), **kw))
                found = True
        if not found:
            events.append(run_or_day(title, rng[0], rng[1], **kw))
    return events
