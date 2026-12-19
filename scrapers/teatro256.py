"""Teatro Brancaccio and Sala Umberto.

Both sites run the same ticketing theme, which publishes every upcoming
performance with its date and time at /wp-json/teatro256/v1/spettacoli-futuri.
Genres come from each production's "genere" terms.
"""
from __future__ import annotations

import json
from datetime import datetime

from .common import Event, Fetcher, ROME, tidy_title

SITES = [
    ("https://teatrobrancaccio.it", "Teatro Brancaccio", "brancaccio"),
    ("https://salaumberto.com", "Sala Umberto", "salaumberto"),
]


def _genres(f: Fetcher, base: str, ids: list[int]) -> dict[int, list[str]]:
    """Genre slugs per production. Long ?include= lists get blocked by the
    site's firewall, so page through the newest productions instead."""
    want, out = set(ids), {}
    for page in range(1, 8):
        try:
            rows = json.loads(f.get(f"{base}/wp-json/wp/v2/produzione?per_page=100&page={page}"
                                    "&orderby=date&order=desc&_fields=id,class_list"))
        except Exception:
            break
        for r in rows:
            out[r["id"]] = [c[len("genere-"):] for c in r.get("class_list", []) if c.startswith("genere-")]
        if want <= out.keys() or len(rows) < 100:
            break
    return out


def scrape_site(f: Fetcher, base: str, venue: str, source: str) -> list[Event]:
    shows = json.loads(f.get(f"{base}/wp-json/teatro256/v1/spettacoli-futuri"))
    genres = _genres(f, base, [s["id"] for s in shows])
    events = []
    for s in shows:
        if "matinee" in s["url"] or "teatro-ragazzi" in s["url"]:  # school performances
            continue
        g = genres.get(s["id"], [])
        for d in s.get("date", []):
            v = d["value"].strip()
            fmt = "%Y-%m-%d %H:%M" if len(v) > 10 else "%Y-%m-%d"
            start = datetime.strptime(v, fmt).replace(tzinfo=ROME)
            events.append(Event(
                title=tidy_title(s["titolo"]), start=start, venue=venue,
                category=g[0] if g else "", tags=g[1:], organizer=venue,
                url=s["url"], source=source,
            ))
    return events


def brancaccio(f: Fetcher) -> list[Event]:
    return scrape_site(f, *SITES[0])


def salaumberto(f: Fetcher) -> list[Event]:
    return scrape_site(f, *SITES[1])
