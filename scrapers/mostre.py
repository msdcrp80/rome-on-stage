"""Exhibitions and talks from Rome's official listing (060608, Roma Capitale).

Same public API as comune.py, categories "mostre" and "incontri".
- Exhibitions running several days go to the site's Exhibitions view (build.py
  splits them off by source and length); one-day ones (openings, special
  evenings) stay in the calendar.
- Talks are kept when they last a few days at most; series spanning months are
  placeholders. Venues read directly (the Auditorium) are skipped.
- Entries that say only "a partire da 05/12/2026" (no end) are kept as
  open-ended for a year after they start, tagged "open-ended"; older ones and
  runs over 400 days are permanent collections, not exhibitions.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .comune import _page, _url
from .common import Fetcher, run_or_day, tidy_title

NOT_A_VENUE = {"ristoranti", "alberghi", "locali", "shopping_musica", "con-la-metropolitana", "libri"}
COVERED_TALKS = ("Auditorium Parco della Musica",)
RENAME = {"MAXXI - Museo Nazionale delle Arti del XXI secolo": "MAXXI",
          "Palazzo Esposizioni Roma": "Palazzo delle Esposizioni"}


def _items(f: Fetcher, cat: str) -> list[dict]:
    first = _page(f, cat, 0)
    items = list(first["content"])
    for p in range(1, first.get("totalPages", 1)):
        items += _page(f, cat, p)["content"]
    return items


def _range(text: str) -> tuple[date, date | None] | None:
    text = text.strip()
    try:
        if text.startswith("a partire da"):
            return datetime.strptime(text.split()[-1], "%d/%m/%Y").date(), None
        parts = [p.strip() for p in text.replace("da ", "").split(" a ") if p.strip()]
        ds = [datetime.strptime(p, "%d/%m/%Y").date() for p in parts]
        return (ds[0], ds[-1]) if ds else None
    except ValueError:
        return None


def _events(f: Fetcher, cat: str, source: str, category: str, longest: int) -> list:
    today, seen, out = date.today(), set(), []
    for it in _items(f, cat):
        if it["idEntita"] in seen:
            continue
        seen.add(it["idEntita"])
        v = {x["chiave"]: x for x in it.get("voci", [])}
        host = v.get("Ospitato in")
        kinds = {n["categoria"]["codice"] for n in host.get("navigazione", [])} if host else set()
        if kinds & NOT_A_VENUE:
            continue
        venue = host["valore"].split("~")[-1].strip() if host else v.get("Indirizzo", {}).get("valore", "Roma")
        venue = RENAME.get(venue, venue)
        if source == "incontri" and any(c in venue for c in COVERED_TALKS):
            continue
        rng = _range(v.get("Data", {}).get("valore", ""))
        if not rng:
            continue
        first, last = rng
        tags = []
        if last is None:  # open-ended
            if first < today - timedelta(days=365):
                continue
            last, tags = first + timedelta(days=365), ["open-ended"]
        if last < today or (last - first).days > longest or first > today + timedelta(days=730):
            continue
        out.append(run_or_day(
            tidy_title(it["nome"]), first, last, venue=venue, organizer="060608 (Roma Capitale)",
            url=_url(v.get("Sito web", {}).get("valore", "")),
            ticket_url=v.get("Acquisto online", {}).get("valore", "").split("§§")[0],
            category=category, source=source, tags=tags))
    return out


def mostre(f: Fetcher) -> list:
    return _events(f, "mostre", "mostre", "Mostra", longest=400)


def incontri(f: Fetcher) -> list:
    return _events(f, "incontri", "incontri", "Incontro", longest=3)
