"""Teatro Ghione (teatroghione.it), via its iCal export.

The export is slow (often 1-2 minutes) and lists upcoming shows by date only.
"""
from __future__ import annotations

from datetime import date, timedelta

from .common import Fetcher, run_or_day, tidy_title

URL = "https://www.teatroghione.it/spettacoli/?ical=1"


def _unescape(v: str) -> str:
    return v.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").replace("\\\\", "\\")


def scrape(f: Fetcher) -> list:
    import time
    for attempt in range(3):
        text = f.get(URL, timeout=240)
        if "BEGIN:VCALENDAR" in text:
            break
        time.sleep(30)  # got a bot-check or error page instead of the feed
    else:
        raise RuntimeError("Ghione iCal feed did not return a calendar")
    text = text.replace("\r\n", "\n").replace("\n ", "")
    events = []
    today = date.today()
    for block in text.split("BEGIN:VEVENT")[1:]:
        props = {}
        for line in block.split("\n"):
            if ":" in line:
                k, v = line.split(":", 1)
                props[k.split(";")[0]] = v.strip()
        ds, de = props.get("DTSTART", ""), props.get("DTEND", "")
        if len(ds) < 8:
            continue
        first = date(int(ds[:4]), int(ds[4:6]), int(ds[6:8]))
        last = date(int(de[:4]), int(de[4:6]), int(de[6:8])) - timedelta(days=1) if len(de) >= 8 else first
        last = max(last, first)
        if last < today:
            continue
        cats = [c for c in _unescape(props.get("CATEGORIES", "")).split(",") if c and c != "Eventi in programma"]
        events.append(run_or_day(
            tidy_title(_unescape(props.get("SUMMARY", ""))), first, last, venue="Teatro Ghione",
            organizer="Teatro Ghione", url=props.get("URL", ""), source="ghione",
            category=cats[0] if cats else "", tags=cats[1:],
        ))
    return events
