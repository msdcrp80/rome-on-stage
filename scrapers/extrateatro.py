"""ExtraTeatro (extrateatro.it): bilingual (Italian/English) musical shows for
children and families, staged at various Rome theatres (Teatro Belli, Teatro
Garbatella, Teatro Don Bosco ...).

The "Spettacoli per famiglie" page lists each performance as a block:
  <h3>Sabato 19 Dicembre h 16 al Teatro Belli (Trastevere)</h3>
  <h2>La Principessa e... The Frog!</h2>
  <p><em>Età consigliata: dai 3 agli 8 anni</em></p> ... "Per Acquistare i Biglietti" link
The heading has no year: it is the next one whose weekday matches.
The site (Aruba CDN) often resets connections, so the page is retried (see _get).
"""
from __future__ import annotations

import re
from datetime import date, timedelta

import requests
from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, rome, tidy_title

URL = "https://www.extrateatro.it/spettacoli-per-famiglie/"
DAYS_IT = {"lunedì": 0, "lunedi": 0, "martedì": 1, "martedi": 1, "mercoledì": 2, "mercoledi": 2,
           "giovedì": 3, "giovedi": 3, "venerdì": 4, "venerdi": 4, "sabato": 5, "domenica": 6}
_HEAD = re.compile(
    r"(?:(?P<wd>[a-zì]+)\s+)?(?P<d>\d{1,2})\s+(?P<mon>[a-z]+)(?:\s+(?P<y>\d{4}))?"
    r"(?P<times>(?:\s*(?:,|e|ore|h|alle)\s*\d{1,2}(?:[.:]\d{2})?)*)"
    r"\s*(?:,|-|–)?\s*(?:al|alla|allo|all'|presso(?:\s+il|\s+la)?)\s*(?P<venue>.+)$", re.I)


def _year(d: int, mon: int, wd: int | None, today: date) -> int | None:
    """Earliest year (from last year on) whose d/mon falls on weekday wd and is not long past."""
    for y in range(today.year - 1, today.year + 3):
        try:
            day = date(y, mon, d)
        except ValueError:
            continue
        if day < today - timedelta(days=60):
            continue
        if wd is None or day.weekday() == wd:
            return y
    return None


def _get(f: Fetcher, url: str, tries: int = 4) -> str:
    """f.get already retries 3 times; from this machine most connections to the
    site are reset (roughly 1 in 3 to 4 gets through), so try a few rounds more.
    If all fail, build.py keeps the last good run's events."""
    for i in range(tries):
        try:
            return f.get(url)
        except requests.ConnectionError:
            if i == tries - 1:
                raise
    return ""


def scrape(f: Fetcher) -> list[Event]:
    today = date.today()
    soup = BeautifulSoup(_get(f, URL), "html.parser")
    events: list[Event] = []
    for h3 in soup.select(".tb_text_wrap h3"):
        head = " ".join(h3.get_text(" ", strip=True).split())
        m = _HEAD.search(head)
        if not m:
            continue
        mon = MONTHS_IT.get(m["mon"].lower())
        if not mon:
            continue
        wd = DAYS_IT.get((m["wd"] or "").lower())
        y = int(m["y"]) if m["y"] else _year(int(m["d"]), mon, wd, today)
        if not y:
            continue
        day = date(y, mon, int(m["d"]))
        if day < today:
            continue
        h2 = h3.find_next_sibling("h2")
        if not h2:
            continue
        title = tidy_title(h2.get_text(" ", strip=True))
        block = h3.parent
        text = block.get_text(" ", strip=True)
        if re.search(r"laborator|workshop|compleann|corso|acting class|scuol", title + " " + head, re.I):
            continue
        venue = re.sub(r"\s*\(.*?\)\s*$", "", m["venue"]).strip(" .")
        venue = venue[:1].upper() + venue[1:]
        tags = ["bambini", "famiglie"]
        if re.search(r"\b(in inglese|in english|interamente in inglese)\b", text, re.I):
            tags.append("in inglese")
        else:
            tags.append("bilingue italiano-inglese")
        age = re.search(r"dai\s+(\d+)\s+(?:ai|agli|a)\s+(\d+)\s+anni", text, re.I)
        if age:
            tags.append(f"{age.group(1)}-{age.group(2)} anni")
        if re.search(r"gratuit|ingresso libero", text, re.I):
            tags.append("gratis")
        # The booking link sits in the column after the text block.
        col = block.find_parent(class_="module_column")
        link = col.select_one("a[href*='prenotazione'], a.tb_link_block_container[href]") if col else None
        ticket = link["href"] if link else ""
        times = re.findall(r"(\d{1,2})(?:[.:](\d{2}))?", m["times"] or "")
        kw = dict(venue=venue, organizer="ExtraTeatro", url=ticket or URL, ticket_url=ticket,
                  source="extrateatro", tags=tags)
        for hh, mm in times or [("0", "0")]:
            events.append(Event(title=title, start=rome(y, mon, day.day, int(hh), int(mm or 0)), **kw))
    return events
