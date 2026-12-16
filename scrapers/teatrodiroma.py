"""Teatro di Roma (teatrodiroma.net): Argentina, India, Valle, Torlonia.

The site's calendar block posts to /wp-json/tdr/v2/plays/calendar and gets
back HTML cards: theater, date range, title, link. Touring dates are skipped.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

from bs4 import BeautifulSoup

from .common import Fetcher, parse_it_range, run_or_day, tidy_title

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
    return events
