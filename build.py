"""Run every scraper, merge, and write data/events.json + site/calendar.ics.

    python build.py            # all venues
    python build.py opera      # only scrapers whose name contains "opera"
"""
from __future__ import annotations

import json
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scrapers import auditorium, operaroma, santacecilia
from scrapers.common import Event, Fetcher, ROME

SCRAPERS = {
    "operaroma": operaroma.scrape,
    "santacecilia": santacecilia.scrape,
    "auditorium": auditorium.scrape,
}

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
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//roma-musica//IT",
             "CALSCALE:GREGORIAN", "X-WR-CALNAME:Musica a Roma", "X-WR-TIMEZONE:Europe/Rome"]
    for e in events:
        start = datetime.fromisoformat(e["start"])
        utc = start.astimezone(timezone.utc)
        all_day = start.hour == 0 and start.minute == 0
        lines += ["BEGIN:VEVENT", f"UID:{e['id']}@roma-musica", f"DTSTAMP:{stamp}"]
        if all_day:
            lines.append(f"DTSTART;VALUE=DATE:{start:%Y%m%d}")
        else:
            lines.append(f"DTSTART:{utc:%Y%m%dT%H%M%SZ}")
            lines.append(f"DTEND:{(utc + timedelta(hours=2)):%Y%m%dT%H%M%SZ}")
        where = ", ".join(x for x in (e["hall"], e["venue"]) if x)
        desc = " · ".join(x for x in (e["category"], e["organizer"], e["url"]) if x)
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
    seen, events = set(), []
    for e in sorted(all_events, key=lambda e: (e.start, e.title)):
        key = (e.start, e.title.lower(), e.venue)
        if e.start < cutoff or key in seen:
            continue
        seen.add(key)
        events.append(e.to_dict())

    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps({
        "generated": datetime.now(ROME).isoformat(timespec="seconds"),
        "sources": status, "events": events,
    }, ensure_ascii=False, indent=1))
    write_ics(events)
    print(f"wrote {len(events)} events -> {DATA.relative_to(ROOT)}, {ICS.relative_to(ROOT)}")
    return 1 if failed else 0


def _from_dict(d: dict) -> Event:
    d = {k: v for k, v in d.items() if k != "id"}
    d["start"] = datetime.fromisoformat(d["start"])
    return Event(**d)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
