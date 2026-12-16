"""Teatro Vittoria (teatrovittoria.it).

Shows of the current and next season come from the WordPress API; each show
page has a "Calendario delle repliche" table (month, day, time) and a heading
such as 'dal 13 al 18 aprile 2027' that supplies the year.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, parse_it_range, rome, run_or_day, tidy_title, year_in_range

BASE = "https://www.teatrovittoria.it/wp-json/wp/v2"


def scrape(f: Fetcher) -> list[Event]:
    year = date.today().year
    seasons = json.loads(f.get(f"{BASE}/stagione?per_page=100&_fields=id,slug"))
    ids = [s["id"] for s in seasons
           if (m := re.search(r"(\d{4})-(\d{4})", s["slug"])) and int(m.group(2)) >= year]
    if not ids:
        return []
    types = {t["id"]: t["name"] for t in json.loads(f.get(f"{BASE}/tipologia_spettacolo?per_page=100&_fields=id,name"))}
    shows, page = [], 1
    while True:
        batch = json.loads(f.get(f"{BASE}/spettacolo?stagione={','.join(map(str, ids))}&per_page=100&page={page}"
                                 "&_fields=id,link,title,tipologia_spettacolo"))
        shows += batch
        if len(batch) < 100:
            break
        page += 1
    today = date.today()
    events: list[Event] = []
    for s in shows:
        title = tidy_title(html.unescape(s["title"]["rendered"]))
        kind = [types.get(t, "") for t in s.get("tipologia_spettacolo", [])]
        soup = BeautifulSoup(f.get(s["link"]), "html.parser")
        heading = next((p.get_text(" ", strip=True) for p in soup.select(".elementor-heading-title")
                        if parse_it_range(p.get_text(" ", strip=True))), "")
        rng = parse_it_range(heading) if heading else None
        if not rng or rng[1] < today:
            continue
        kw = dict(venue="Teatro Vittoria", organizer="Teatro Vittoria", url=s["link"],
                  source="vittoria", tags=[k for k in kind if k])
        found = False
        for block in soup.select(".tv-repliche-mese"):
            mon = MONTHS_IT.get(block.select_one(".tv-repliche-mese__titolo").get_text(strip=True).lower())
            if not mon:
                continue
            y = year_in_range(mon, rng)
            for row in block.select("tr.tv-repliche__riga"):
                d = row.select_one(".tv-repliche__data")
                t = row.select_one(".tv-repliche__orario")
                tm = re.search(r"(\d{1,2})[.:](\d{2})", t.get_text() if t else "")
                if not (d and d.get_text(strip=True).isdigit()):
                    continue
                events.append(Event(title=title, start=rome(y, mon, int(d.get_text(strip=True)),
                                                            *(map(int, tm.groups()) if tm else (0, 0))), **kw))
                found = True
        if not found:
            events.append(run_or_day(title, rng[0], rng[1], **kw))
    return events
