"""Rome's official events listing (060608, Roma Capitale).

Fills in the theatres and concert halls we don't read directly (Sistina,
Quirino, Ambra Jovinelli, Parioli, Vascello, de' Servi, Belli, ...).
The same public API powers 060608.comune.roma.it/eventi. Listings give dates
but no showtimes. Only events hosted in theatres, concert halls and similar
are kept: stadiums, arenas, clubs, bars and hotels are left out on purpose.
"""
from __future__ import annotations

from datetime import date, datetime

from .common import Fetcher, run_or_day, tidy_title

API = "https://ws.comune.roma.it/060608/api/public/entita/ricerca"
CATEGORIES = {"teatro": "Teatro", "musica": "Musica", "danza": "Danza"}

# Kinds of place (060608's own location categories) that count as a stage.
STAGE_KINDS = {"teatri", "sale-da-concerto", "case-della-cultura", "accademie-e-istituti"}
# Listed as concert halls but really rock/pop clubs.
SKIP_VENUES = {"Atlantico", "Orion Live Club", "Piazza Navona"}
# Already read straight from the venue's own site, with more detail.
COVERED = ("Auditorium Parco della Musica", "Teatro Olimpico", "Teatro Brancaccio", "Teatro di Roma",
           "Teatro Vittoria", "Teatro Costanzi", "Teatro Nazionale", "Sala Umberto", "Teatro Ghione",
           "Teatro Manzoni", "Teatro di Villa Lazzaroni", "Teatro Verde", "Teatro Le Maschere",
           "Teatro San Carlino")
RENAME = {"Teatro Sistina - Il Sistina": "Teatro Sistina",
          "Teatro Quirino Vittorio Gassman": "Teatro Quirino",
          "Teatro Parioli Costanzo": "Teatro Parioli",
          "Università La Sapienza - Aula Magna Rettorato": "Aula Magna, Sapienza"}
CLASSICAL_VENUES = {"Aula Magna, Sapienza", "Conservatorio di Musica di Santa Cecilia", "Sala Casella",
                    "Auditorium Conciliazione", "Auditorium Ennio Morricone - Università Tor Vergata"}


def _body(cat: str) -> dict:
    return {"archivio": False, "aggregatore": None, "voci": [{
        "id": 4176, "codice": "categoria", "descrizione": "Categoria", "idDizionario": None,
        "regex": "", "idSezione": 104, "idTipoDato": 2, "dati": [cat], "intervallo": False}]}


def _page(f: Fetcher, cat: str, page: int) -> dict:
    f._wait()
    r = f._retry(lambda: f.s.post(API, params={"page": page, "size": 200, "codLingua": "it"},
                                  json=_body(cat), timeout=120))
    r.raise_for_status()
    return r.json()["page"]


def _dates(text: str) -> tuple[date, date] | None:
    parts = [p for p in text.replace("da ", "").split(" a ") if p.strip()]
    try:
        ds = [datetime.strptime(p.strip(), "%d/%m/%Y").date() for p in parts]
    except ValueError:
        return None
    return (ds[0], ds[-1]) if ds else None


def _url(site: str) -> str:
    links = [u.strip() for u in site.split("§§") if u.strip().startswith("http")]
    own = [u for u in links if "culture.roma.it" not in u]
    return (own or links or [""])[0]


def scrape(f: Fetcher) -> list:
    today = date.today()
    seen, events = set(), []
    for cat, label in CATEGORIES.items():
        first = _page(f, cat, 0)
        items = list(first["content"])
        for p in range(1, first.get("totalPages", 1)):
            items += _page(f, cat, p)["content"]
        for it in items:
            if it["idEntita"] in seen:
                continue
            seen.add(it["idEntita"])
            v = {x["chiave"]: x for x in it.get("voci", [])}
            host = v.get("Ospitato in")
            if not host:
                continue
            kinds = {n["categoria"]["codice"] for n in host.get("navigazione", [])}
            venue = host["valore"].split("~")[-1].strip()
            if not kinds & STAGE_KINDS or venue in SKIP_VENUES or any(c in venue for c in COVERED):
                continue
            venue = RENAME.get(venue, venue)
            rng = _dates(v.get("Data", {}).get("valore", ""))
            if not rng or rng[1] < today:
                continue
            # "Stagione Teatrale 2026-2027" and other months-long placeholders aren't shows
            if (rng[1] - rng[0]).days > 60:
                continue
            category = "Classical" if label == "Musica" and venue in CLASSICAL_VENUES else label
            events.append(run_or_day(
                tidy_title(it["nome"]), rng[0], rng[1], venue=venue, organizer="060608 (Roma Capitale)",
                url=_url(v.get("Sito web", {}).get("valore", "")),
                ticket_url=v.get("Acquisto online", {}).get("valore", "").split("§§")[0],
                category=category, source="comune",
            ))
    return events
