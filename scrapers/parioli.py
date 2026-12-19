"""Il Parioli Kids: the children's season of Teatro Parioli Costanzo (ilparioli.it).

Only the family shows: adult Parioli shows come from another source. The site
runs Modern Events Calendar; its WordPress API lists the shows (post type
"mec-events") by category, e.g. "Il Parioli Kids" or "Spettacoli per famiglie
2025-26", but not their dates. Each show page has an "Orari Repliche" table
(weekday, dd/mm/yyyy, hh:mm) and a "Data" line such as '12 - 13 Dic 2026'.
School matinées ("MAGnifiche matinée") are left out.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date

from bs4 import BeautifulSoup

from .common import Event, Fetcher, parse_it_range, rome, run_or_day, tidy_title

SITE = "https://www.ilparioli.it"
API = f"{SITE}/wp-json/wp/v2"
_ROW = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})\D+?(\d{1,2})[:.](\d{2})")


def _season_end(slug: str) -> int | None:
    """'spettacoli-per-famiglie-2025-26' -> 2026; no year -> None."""
    m = re.search(r"(\d{4})(?:-(\d{2,4}))?", slug)
    if not m:
        return None
    if not m.group(2):
        return int(m.group(1))
    y2 = m.group(2)
    return int(y2) if len(y2) == 4 else int(m.group(1)[:2] + y2)


def scrape(f: Fetcher) -> list[Event]:
    today = date.today()
    cats = json.loads(f.get(f"{API}/mec_category?per_page=100&_fields=id,name,slug"))
    ids = [c["id"] for c in cats
           if re.search(r"kids|famiglie|bambini", c["slug"])
           and ((y := _season_end(c["slug"])) is None or y >= today.year)]
    if not ids:
        return []
    shows = json.loads(f.get(f"{API}/mec-events?mec_category={','.join(map(str, ids))}"
                             "&per_page=50&_fields=id,link,title"))
    events: list[Event] = []
    for s in shows[:30]:
        title = tidy_title(html.unescape(s["title"]["rendered"]))
        soup = BeautifulSoup(f.get(s["link"]), "html.parser")
        more = soup.select_one("a.mec-more-info-button[href]")
        kw = dict(venue="Teatro Parioli", organizer="Teatro Parioli", url=s["link"],
                  ticket_url=more["href"].strip() if more else "", source="parioli",
                  tags=["bambini", "famiglie"])
        found = False
        for table in soup.select("table.tablepress"):
            for tr in table.select("tr"):
                m = _ROW.search(tr.get_text(" ", strip=True))
                if not m:
                    continue
                d, mo, y, hh, mm = map(int, m.groups())
                found = True
                if date(y, mo, d) >= today:
                    events.append(Event(title=title, start=rome(y, mo, d, hh, mm), **kw))
            if found:
                break
        if found:
            continue
        # No showtimes table: fall back to the "Data" line of the event box.
        box = soup.select_one(".mec-single-event-date") or soup.select_one(".mec-event-meta")
        rng = parse_it_range(box.get_text(" ", strip=True)) if box else None
        if rng and rng[1] >= today:
            events.append(run_or_day(title, rng[0], rng[1], **kw))
    return events
