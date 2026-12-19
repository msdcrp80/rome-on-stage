"""Teatro San Carlino (sancarlino.it), the puppet theatre in Villa Borghese.

Every performance is its own Modern Events Calendar post, readable through the
WordPress API (`/wp/v2/mec-events`): the title carries weekday, day, month and
time ("Le Favole di Esopo – Sabato 2 Gennaio ore 16.30") and the excerpt the
technique and age ("Attori, maschere e musica dal vivo · dai 4 anni · ...").
The title has no year: it is the year after publication in which the weekday
matches (the event pages confirm this, e.g. startDate 2027-01-02T16:30).
The MEC API itself wants a token. Birthday parties, workshops and courses are
skipped; the holiday "Feste" (show plus games and snacks, open to all) are kept.
The show page (e.g. /le-favole-di-esopo/) is taken from the programme page when
it links one; otherwise the performance's own page is used.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, rome, tidy_title

API = "https://www.sancarlino.it/wp-json/wp/v2/mec-events"
LISTING = "https://www.sancarlino.it/spettacoli-bambini-roma/"
VENUE = "Teatro San Carlino"
_WD = {"lunedì": 0, "martedì": 1, "mercoledì": 2, "giovedì": 3, "venerdì": 4, "sabato": 5, "domenica": 6}
_WHEN = re.compile(r"\s*[–—-]?\s*\b(lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica)\s+(\d{1,2})\s+"
                   r"([a-z]+)[,\s]*(?:ore\s*)?(\d{1,2})(?:[.:](\d{2}))?", re.I)
_SKIP = re.compile(r"compleann|laborator|workshop|\bcors[oi]\b", re.I)


def _slug(t: str) -> str:
    t = t.lower().replace("’", "").replace("'", "")
    for a, b in (("à", "a"), ("è", "e"), ("é", "e"), ("ì", "i"), ("ò", "o"), ("ù", "u")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def scrape(f: Fetcher) -> list[Event]:
    today = date.today()
    since = (today - timedelta(days=240)).isoformat()
    posts, page = [], 1
    while page <= 5:
        batch = json.loads(f.get(f"{API}?per_page=100&page={page}&after={since}T00:00:00"
                                 "&_fields=id,date,link,title,excerpt"))
        posts += batch
        if len(batch) < 100:
            break
        page += 1
    listing = BeautifulSoup(f.get(LISTING), "html.parser")
    show_pages = {a["href"].rstrip("/").rsplit("/", 1)[-1]: a["href"] for a in listing.select("a[href]")
                  if re.fullmatch(r"https://www\.sancarlino\.it/[a-z0-9-]+/?", a["href"])}
    events: list[Event] = []
    for p in posts:
        raw = html.unescape(p["title"]["rendered"])
        m = _WHEN.search(raw)
        mon = m and MONTHS_IT.get(m.group(3).lower())
        if not mon or _SKIP.search(raw):
            continue
        day, wd = int(m.group(2)), _WD[m.group(1).lower()]
        published = datetime.fromisoformat(p["date"]).date()
        years = [y for y in (published.year, published.year + 1) if _valid(y, mon, day)]
        cands = [y for y in years if date(y, mon, day) >= published - timedelta(days=7)]
        y = next((y for y in cands if date(y, mon, day).weekday() == wd), cands[0] if cands else None)
        if y is None:
            continue
        start = rome(y, mon, day, int(m.group(4)), int(m.group(5) or 0))
        if start.date() < today:
            continue
        title = tidy_title(raw[:m.start()].strip(" –—-,"))
        about = BeautifulSoup(p.get("excerpt", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
        tags = ["bambini"] if re.search(r"dai \d+ anni|bambin|famigli", about, re.I) or start.hour < 19 else []
        names = [title, title.split(" con ")[0]]
        if title.lower().startswith("festa"):
            tags.append("festa")
            if (w := re.match(r"con (.+?)\s*·", about, re.I)):  # "Con Le Favole di Esopo · giochi..."
                names.insert(0, w.group(1))
                title = f"{title} con {w.group(1)}"
        url = next((show_pages[_slug(n)] for n in names if _slug(n) in show_pages), p["link"])
        events.append(Event(title=title, start=start, venue=VENUE, organizer=VENUE, url=url,
                            ticket_url=p["link"], source="sancarlino", tags=tags))
    events.sort(key=lambda e: e.start)
    return events


def _valid(y: int, m: int, d: int) -> bool:
    try:
        date(y, m, d)
        return True
    except ValueError:
        return False
