"""Teatro Le Maschere (teatrolemaschere.it), Trastevere.

A children's theatre: its public season is "Fiabe e biscottini" (weekend
afternoons), plus the odd evening show for adults. Shows are the `spettacoli`
custom post type of the WordPress API (the category taxonomy is not exposed,
so recent posts are listed and each page is read). A page has a "Date e orari:"
block, one line per day ("Domenica 20 dicembre 2026 – ore 16.00 e ore 18.00",
or "15 – 16 – 17 ottobre alle ore 20.00" without the year), and kids' shows
carry an "Età" box ("Dai 3 ai 10 anni"), which is what marks them as family
shows. School matinees (slugs ending in -scuole, booked by phone) are skipped.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, parse_it_range, rome, run_or_day, tidy_title

API = "https://www.teatrolemaschere.it/wp-json/wp/v2/spettacoli"
VENUE = "Teatro Le Maschere"
LOOKBACK_DAYS = 300   # shows are published a few months before they open
MAX_PAGES = 35
_DAYS = re.compile(r"((?:\d{1,2}\s*(?:[–-]|,|e)\s*)*\d{1,2})\s+([a-zà-ù]+)(?:\s+(\d{4}))?", re.I)
_TIME = re.compile(r"(?:ore|alle)\s+(\d{1,2})(?:[.:](\d{2}))?", re.I)
_AGE = re.compile(r"\b(?:dai|dagli|da)\s+\d{1,2}\s+(?:ai|agli|a)\s+\d{1,2}\s+anni|\bdai\s+\d{1,2}\s+anni", re.I)


def _performances(lines: list[str], published: date) -> list[tuple[datetime | date, bool]]:
    out = []
    for line in lines:
        times = [(int(h), int(m or 0)) for h, m in _TIME.findall(line)]
        if not times or len(line) > 120:
            continue
        for days, mon, year in _DAYS.findall(line.split(" ore ")[0].split(" alle ")[0]):
            mo = MONTHS_IT.get(mon.lower())
            if not mo:
                continue
            for d in map(int, re.findall(r"\d{1,2}", days)):
                if year:
                    y = int(year)
                else:  # first such date on or after publication
                    y = published.year if date(published.year, mo, min(d, 28)) >= published - timedelta(days=31) \
                        else published.year + 1
                for hh, mm in times:
                    try:
                        out.append(rome(y, mo, d, hh, mm))
                    except ValueError:
                        pass
    return out


def scrape(f: Fetcher) -> list[Event]:
    today = date.today()
    after = (today - timedelta(days=LOOKBACK_DAYS)).isoformat()
    posts = json.loads(f.get(f"{API}?per_page=100&after={after}T00:00:00&orderby=date&order=desc"
                             "&_fields=id,slug,link,title,date"))
    events: list[Event] = []
    for p in posts[:MAX_PAGES]:
        if re.search(r"scuol", p["slug"]):
            continue
        soup = BeautifulSoup(f.get(p["link"]), "html.parser")
        body = soup.select_one("main") or soup.body
        text = body.get_text("\n", strip=True)
        lines = text.split("\n")
        title = html.unescape(p["title"]["rendered"])
        title = re.split(r"\s+[–-]\s+INGRESSO", title, flags=re.I)[0]
        title = tidy_title(title)
        # the "Età" box and the dates come after the description
        kids = bool(re.search(r"\nEtà\n[^\n]*anni", text)) or bool(_AGE.search(text))
        tags = ["bambini"] if kids else []
        ticket = next((a["href"] for a in body.select("a[href]")
                       if re.search(r"acquista|prenota", a.get_text(), re.I) and a["href"].startswith("http")), "")
        kw = dict(venue=VENUE, organizer=VENUE, url=p["link"], ticket_url=ticket, source="lemaschere", tags=tags)
        start = next((i for i, l in enumerate(lines) if l.lower().startswith("date e orari")), 0)
        stop = next((i for i, l in enumerate(lines) if i > start and l in ("Età", "Al teatro Le Maschere")), len(lines))
        published = datetime.fromisoformat(p["date"]).date()
        shows = sorted(set(_performances(lines[start:stop] if start else lines, published)))
        if shows:
            events += [Event(title=title, start=s, **kw) for s in shows if s.date() >= today]
            continue
        rng = next((r for l in lines if len(l) < 120 and (r := parse_it_range(l))), None)
        if rng and rng[1] >= today:
            events.append(run_or_day(title, rng[0], rng[1], **kw))
    return events
