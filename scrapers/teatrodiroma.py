"""Teatro di Roma (teatrodiroma.net): Argentina, India, Valle, Torlonia.

The site's calendar block posts to /wp-json/tdr/v2/plays/calendar and gets
back HTML cards: theater, date range, title, link. Touring dates are skipped.

The kids' season ("Teatro Ragazzi – il programma", at India, Torlonia and Elsa
Morante) is not in that calendar: it is one page of text, found through the
site's search, with a venue heading, a date line, the title in capitals and an
age range ("[dai 6 anni]") for each show.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date, timedelta

from bs4 import BeautifulSoup

from .common import MONTHS_IT, Fetcher, parse_it_range, run_or_day, tidy_title

URL = "https://www.teatrodiroma.net/wp-json/tdr/v2/plays/calendar"
BLOCK = {"theater": "", "blockid": "block_6a4786b963272", "postid": "85", "numberOfElements": 500}


def scrape(f: Fetcher) -> list:
    today = date.today()
    seen, events = set(), []
    for page in range(1, 20):
        body = dict(BLOCK, startDate=today.isoformat(),
                    endDate=(today + timedelta(days=550)).isoformat(), page=page, calendarTextData="")
        f._wait()
        r = f.s.post(URL, json=body, timeout=60)
        r.raise_for_status()
        soup = BeautifulSoup(json.loads(r.text), "html.parser")
        cards = soup.select("div.w-full.max-w-sm")
        new = 0
        for c in cards:
            where = c.select_one("h5.text-crimson-500")
            when = c.select_one("time")
            title = c.select_one("h5[role=heading]")
            link = c.select_one("a[href]")
            if not (where and when and title and link):
                continue
            theater = where.get_text(" ", strip=True)
            if not theater or "tourn" in theater.lower():
                continue
            rng = parse_it_range(when.get_text(" ", strip=True))
            key = (link["href"], theater)
            if not rng or key in seen:
                continue
            seen.add(key)
            new += 1
            events.append(run_or_day(
                tidy_title(title.get_text(" ", strip=True)), rng[0], rng[1],
                venue=theater, organizer="Teatro di Roma", url=link["href"], source="teatrodiroma",
                category="Music" if "orchestra" in link["href"] or "concert" in link["href"] else "",
            ))
        if not new:
            break
    return events + ragazzi(f)


SEARCH = "https://www.teatrodiroma.net/wp-json/wp/v2/search?search=Teatro%20Ragazzi%20il%20programma&per_page=10"
_DATES = re.compile(r"^(\d{1,2})(?:\s+([a-z]+))?(?:\s*[–-]\s*(\d{1,2})\s+([a-z]+))?\s*/?$", re.I)
_AGE = re.compile(r"^\[(da.*anni)\]$", re.I)
VENUES = ("Teatro India", "Teatro Torlonia", "Teatro Elsa Morante")


def ragazzi(f: Fetcher) -> list:
    hits = [h for h in json.loads(f.get(SEARCH))
            if h.get("subtype") == "plays" and html.unescape(h["title"]).startswith("Teatro Ragazzi")]
    if not hits:
        return []
    url = hits[0]["url"]
    soup = BeautifulSoup(f.get(url), "html.parser")
    lines = [l.strip() for l in (soup.find("main") or soup).get_text("\n", strip=True).split("\n") if l.strip()]
    season = re.search(r"Stagione\s+(20\d\d)", " ".join(lines))
    if not season:
        return []
    y0 = int(season.group(1))
    year = lambda mon: y0 if mon >= 9 else y0 + 1  # season runs Sep-Aug
    today, events = date.today(), []
    venue, dates, title = None, [], None
    for line in lines:
        if line in VENUES:
            venue, dates, title = line, [], None
            continue
        m = _DATES.match(line)
        if m and (m.group(2) or m.group(4)):
            if title:  # a new show starts
                dates, title = [], None
            d1, m1, d2, m2 = m.groups()
            mo1 = MONTHS_IT.get((m1 or m2).lower())
            mo2 = MONTHS_IT.get((m2 or m1).lower())
            if mo1 and mo2:
                first = date(year(mo1), mo1, int(d1))
                dates.append((first, date(year(mo2), mo2, int(d2)) if d2 else first))
            continue
        if dates and title is None and line.isupper() and len(line) > 2:
            title = line
            continue
        a = _AGE.match(line)
        if a and dates and title and venue:
            for first, last in dates:
                if last >= today:
                    events.append(run_or_day(tidy_title(title), first, last, venue=venue,
                                             organizer="Teatro di Roma", url=url, source="teatrodiroma",
                                             tags=["bambini", a.group(1)]))
            dates, title = [], None
    return events
