"""Run every scraper, merge, and write data/events.json + site/calendar.ics.

    python build.py            # all venues
    python build.py opera      # only scrapers whose name contains "opera"
"""
from __future__ import annotations

import json
from collections import defaultdict
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

import re
from datetime import date

from scrapers import (auditorium, comune, extrateatro, ghione, lazzaroni, lemaschere, manzoni, marconi, mostre, olimpico,
                      operaroma, parioli, sancarlino, santacecilia, teatro7off, teatro256, teatrodiroma, teatroverde,
                      vittoria)
from scrapers.common import Event, Fetcher, ROME

SCRAPERS = {
    "operaroma": operaroma.scrape,
    "santacecilia": santacecilia.scrape,
    "auditorium": auditorium.scrape,
    "brancaccio": teatro256.brancaccio,
    "salaumberto": teatro256.salaumberto,
    "olimpico": olimpico.scrape,
    "teatrodiroma": teatrodiroma.scrape,
    "vittoria": vittoria.scrape,
    "ghione": ghione.scrape,
    "manzoni": manzoni.scrape,
    # family and children's theatres
    "lazzaroni": lazzaroni.scrape,
    "teatroverde": teatroverde.scrape,
    "lemaschere": lemaschere.scrape,
    "sancarlino": sancarlino.scrape,
    "marconi": marconi.marconi,
    "ninomanfredi": marconi.ninomanfredi,
    "teatro7off": teatro7off.scrape,
    "parioli": parioli.scrape,
    "extrateatro": extrateatro.scrape,
    # exhibitions and talks (060608)
    "mostre": mostre.mostre,
    "incontri": mostre.incontri,
    "comune": comune.scrape,   # last: fills in the theatres not read directly
}

# One genre list for every venue. Keys are lower-case labels the sites use.
GENRES = {
    "Opera": ["opera", "opere", "opera e operette", "operetta", "opere in concerto"],
    "Ballet & dance": ["ballet", "balletti", "balletto", "danza", "dance"],
    "Classical": ["classical", "contemporanea", "classica", "concerti sinfonici"],
    "Concerts": ["pop/rock", "jazz", "d'autore", "world", "gospel", "elettronica", "colonne sonore",
                 "concerti", "concerto", "music", "musica", "tributo"],
    "Musicals": ["musical", "commedia musicale"],
    "Comedy": ["comedy", "commedia", "comico", "cabaret", "stand up", "stand-up", "comici"],
    "Talks": ["incontro", "incontri", "lezioni", "lezione", "divulgazione"],
    "Exhibitions": ["mostra", "mostre"],
    "Theatre": ["prosa", "teatro", "theatre", "drammaturgia", "fuori abbonamento", "abbonamento"],
}
# "Family & kids" is a flag next to the genre, not a genre of its own, so a family
# musical stays a musical and still shows under the family filter.
FAMILY_LABELS = {"family", "famiglie", "famiglia", "bambini", "ragazzi", "teatro ragazzi", "abracadabra",
                 "kids", "per famiglie", "per bambini", "manzoni da favola"}
FAMILY_VENUES = {"Teatro Verde", "Teatro Le Maschere", "Teatro San Carlino", "Teatro Mongiovino",
                 "Teatro San Carlino - Teatro dei burattini"}
FAMILY_SOURCES = {"extrateatro", "teatroverde", "lemaschere", "sancarlino"}
FAMILY_TITLE = re.compile(
    r"per (?:i )?bambin|bambin[ie]\b|per ragazzi|famigli|\bfiab|burattin|marionett|\bkids\b|junior|"
    r"piccolo principe|cappuccetto|pinocchio|biancaneve|sirenetta|peter pan|bella e la bestia|"
    r"belle e la bestia|babbo natale|\bgnom|\bfate?\b|mago di oz|alice nel paese|hansel|tre porcellini|"
    r"gatto con gli stivali|bella addormentata|spada nella roccia|re art[uù]\b|"
    r"racconto dei ghiacci|snowshow|\bmagic", re.I)
TITLE_HINTS = [  # when a site gives no genre, the title often does
    ("Musicals", r"\bmusical\b"), ("Ballet & dance", r"ballett|\bdanza\b|schiaccianoci|lago dei cigni"),
    ("Concerts", r"tribute|\bin concerto\b|\blive\b|orchestra|\bband\b|sinfoni"),
    ("Comedy", r"stand.?up|comedy|\bshow\b"), ("Opera", r"\boperett|\bopera\b"),
]
# Theatres whose shows are plays unless the site says otherwise
THEATRE_DEFAULT = {"comune", "brancaccio", "salaumberto", "olimpico", "teatrodiroma", "vittoria", "ghione", "manzoni",
                   "lazzaroni", "teatroverde", "lemaschere", "sancarlino", "marconi", "ninomanfredi",
                   "teatro7off", "parioli", "extrateatro"}


# When a show carries several labels, the first genre in this list wins
PRIORITY = ["Exhibitions", "Musicals", "Opera", "Ballet & dance", "Comedy", "Classical", "Concerts", "Talks"]
EXHIBITION_SOURCES = {"mostre"}
VENUE_ALIASES = {"Teatro Valle Franca Valeri": "Teatro Valle"}


def labels_of(e: dict) -> list[str]:
    return [x.lower().strip().replace("-", " ") for x in [e.get("category", "")] + list(e.get("tags", [])) if x]


def is_family(e: dict) -> bool:
    return (any(lab in FAMILY_LABELS for lab in labels_of(e)) or e["venue"] in FAMILY_VENUES
            or e["source"] in FAMILY_SOURCES or bool(FAMILY_TITLE.search(e["title"])))


def genre_of(e: dict) -> str:
    labels = labels_of(e)
    for g in PRIORITY:
        if any(lab in GENRES[g] for lab in labels):
            return g
    for g, rx in TITLE_HINTS:
        if re.search(rx, e["title"], re.I):
            return g
    if any(lab in GENRES["Theatre"] for lab in labels) or e["source"] in THEATRE_DEFAULT:
        return "Theatre"
    return "Family" if is_family(e) else "Other"

ROOT = Path(__file__).parent
DATA = ROOT / "site" / "events.json"
ICS = ROOT / "site" / "calendar.ics"


def ics_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> str:
    out, b = [], line.encode()
    while len(b) > 75:
        cut = 75
        while (b[cut] & 0xC0) == 0x80:  # don't split a UTF-8 character
            cut -= 1
        out.append(b[:cut].decode()); b = b" " + b[cut:]
    out.append(b.decode())
    return "\r\n".join(out)


def write_ics(events: list[dict]) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//rome-on-stage//IT",
             "CALSCALE:GREGORIAN", "X-WR-CALNAME:Rome on stage", "X-WR-TIMEZONE:Europe/Rome"]
    for e in events:
        start = datetime.fromisoformat(e["start"])
        utc = start.astimezone(timezone.utc)
        all_day = start.hour == 0 and start.minute == 0
        lines += ["BEGIN:VEVENT", f"UID:{e['id']}@rome-on-stage", f"DTSTAMP:{stamp}"]
        if all_day:
            last = date.fromisoformat(e["end"]) if e.get("end") else start.date()
            lines.append(f"DTSTART;VALUE=DATE:{start:%Y%m%d}")
            lines.append(f"DTEND;VALUE=DATE:{last + timedelta(days=1):%Y%m%d}")
        else:
            lines.append(f"DTSTART:{utc:%Y%m%dT%H%M%SZ}")
            lines.append(f"DTEND:{(utc + timedelta(hours=2)):%Y%m%dT%H%M%SZ}")
        where = ", ".join(x for x in (e["hall"], e["venue"]) if x)
        desc = " · ".join(x for x in (e["genre"], e["organizer"], e["url"]) if x)
        lines += [f"SUMMARY:{ics_escape(e['title'])}", f"LOCATION:{ics_escape(where)}",
                  f"DESCRIPTION:{ics_escape(desc)}"]
        if e["url"]:
            lines.append(f"URL:{e['url']}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    ICS.write_text("\r\n".join(fold(l) for l in lines) + "\r\n", encoding="utf-8")


def main(only: list[str]) -> int:
    previous = {}
    if DATA.exists():
        previous = json.loads(DATA.read_text())
    previous["events"] = previous.get("events", []) + previous.get("exhibitions", [])
    f = Fetcher()
    all_events: list[Event] = []
    status = {}
    failed = False
    for name, fn in SCRAPERS.items():
        if only and not any(o in name for o in only):
            # not re-scraped this run: carry its events over unchanged
            all_events += [_from_dict(e) for e in previous.get("events", []) if e["source"] == name]
            if name in previous.get("sources", {}):
                status[name] = previous["sources"][name]
            continue
        try:
            evs = fn(f)
            status[name] = {"ok": True, "count": len(evs)}
            print(f"{name:14} {len(evs):4} events")
            if not evs:
                failed = True
                print(f"  WARNING: {name} returned nothing; its site may have changed")
            all_events += evs
        except Exception as ex:
            failed = True
            status[name] = {"ok": False, "error": str(ex)[:300]}
            traceback.print_exc()
            # keep yesterday's data for a broken venue rather than dropping it
            kept = [e for e in previous.get("events", []) if e["source"] == name]
            print(f"  ERROR in {name}; keeping {len(kept)} events from the last good run")
            all_events += [_from_dict(e) for e in kept]

    cutoff = datetime.now(ROME) - timedelta(hours=6)
    today = datetime.now(ROME).date()
    # The city listing repeats some shows a venue's own scraper already has, with
    # other title formatting ("ALICE E IL SUO MONDO – musical" / "Alice e il suo mondo").
    norm = lambda t: re.sub(r"\W+", " ", t.lower()).strip()[:18]
    direct = defaultdict(set)
    for e in all_events:
        if e.source != "comune":
            direct[e.venue].add(norm(e.title))
    seen, events, exhibitions = set(), [], []
    for e in sorted(all_events, key=lambda e: (e.start, e.title)):
        if e.source == "comune" and norm(e.title) in direct.get(e.venue, ()):
            continue
        key = (e.start, e.end, e.title.lower(), e.venue)
        over = e.end < today if e.end else e.start < cutoff and not (e.start.hour == 0 and e.start.date() == today)
        if over or key in seen:
            continue
        seen.add(key)
        d = e.to_dict()
        d["venue"] = VENUE_ALIASES.get(d["venue"], d["venue"])
        d["genre"] = genre_of(d)
        d["family"] = is_family(d)
        # exhibitions running several days get their own view, not a line on every day
        if e.source in EXHIBITION_SOURCES and e.end and (e.end - e.start.date()).days >= 2:
            exhibitions.append(d)
        else:
            events.append(d)

    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps({
        "generated": datetime.now(ROME).isoformat(timespec="seconds"),
        "sources": status, "events": events,
        "exhibitions": sorted(exhibitions, key=lambda d: (d["end"], d["title"])),
    }, ensure_ascii=False, indent=1))
    write_ics(events)
    print(f"wrote {len(events)} events, {len(exhibitions)} exhibitions -> {DATA.relative_to(ROOT)}, {ICS.relative_to(ROOT)}")
    return 1 if failed else 0


def _from_dict(d: dict) -> Event:
    d = {k: v for k, v in d.items() if k not in ("id", "genre", "family")}
    d["start"] = datetime.fromisoformat(d["start"])
    d["end"] = date.fromisoformat(d["end"]) if d.get("end") else None
    return Event(**d)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
