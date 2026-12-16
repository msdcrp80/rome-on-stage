"""Teatro Olimpico (teatroolimpico.it), via The Events Calendar's public API.

Each entry is a show's run (first to last day); the site gives no per-night
times, so these become date-range events.
"""
from __future__ import annotations

import html
import json
from datetime import date, datetime

from .common import Event, Fetcher, ROME, run_or_day, tidy_title

API = "https://www.teatroolimpico.it/wp-json/tribe/events/v1/events?per_page=50&page={p}&start_date={d}"


def scrape(f: Fetcher) -> list[Event]:
    events = []
    today = date.today().isoformat()
    p = 1
    while True:
        data = json.loads(f.get(API.format(p=p, d=today)))
        for e in data.get("events", []):
            title = tidy_title(html.unescape(e["title"]))
            s = datetime.strptime(e["start_date"], "%Y-%m-%d %H:%M:%S")
            t = datetime.strptime(e["end_date"], "%Y-%m-%d %H:%M:%S")
            kw = dict(venue="Teatro Olimpico", organizer="Teatro Olimpico", url=e["url"],
                      ticket_url=e.get("website") or "", source="olimpico",
                      tags=[c["name"] for c in e.get("categories", []) if not c["name"].startswith("Stagione")])
            if e.get("all_day") or s.date() != t.date():
                events.append(run_or_day(title, s.date(), t.date(), **kw))
            else:
                events.append(Event(title=title, start=s.replace(tzinfo=ROME), **kw))
        if p >= data.get("total_pages", 1):
            break
        p += 1
    return events
