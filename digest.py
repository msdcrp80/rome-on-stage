"""Weekly email digest: shows announced in the past week, and what's on in the
next three weeks, one line per show (not per performance).

Run after build.py. Reads site/events.json, keeps site/first_seen.json (the day
each show first appeared, so "new" can be told apart), and writes
site/digest.json: {"subject", "html", "text"} ready to send as an email.
"""
from __future__ import annotations

import html
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

SITE = Path(__file__).parent / "site"
PAGE = "https://msdcrp80.github.io/rome-on-stage/"
WINDOW = 21          # days ahead in "What's on"
NEW_DAYS = 7         # "New this week" = first seen in the last 7 days
ORDER = ["Family & kids", "Opera", "Ballet & dance", "Classical", "Musicals", "Theatre", "Comedy", "Concerts", "Talks", "Exhibitions", "Family", "Other"]
NAMES = {"operaroma": "Opera di Roma", "santacecilia": "Santa Cecilia", "auditorium": "Auditorium Parco della Musica",
         "brancaccio": "Teatro Brancaccio", "salaumberto": "Sala Umberto", "olimpico": "Teatro Olimpico",
         "teatrodiroma": "Teatro di Roma", "vittoria": "Teatro Vittoria", "ghione": "Teatro Ghione",
         "manzoni": "Teatro Manzoni", "comune": "the city listing (060608)",
         "lazzaroni": "Teatro di Villa Lazzaroni", "teatroverde": "Teatro Verde", "lemaschere": "Teatro Le Maschere",
         "sancarlino": "Teatro San Carlino", "marconi": "Teatro Marconi (kids)", "ninomanfredi": "Teatro Nino Manfredi (kids)",
         "teatro7off": "Teatro 7 Off (kids)", "parioli": "Il Parioli Kids", "extrateatro": "ExtraTeatro"}
MON = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def key(e: dict) -> str:
    return re.sub(r"\W+", " ", e["title"].lower()).strip() + " @ " + e["venue"]


def d(s: str) -> date:
    return date.fromisoformat(s[:10])


def fmt(x: date) -> str:
    return f"{x.day} {MON[x.month]}"


def span(a: date, b: date) -> str:
    return fmt(a) if a == b else f"{fmt(a)} – {fmt(b)}"


def when(evs: list[dict], lo: date, hi: date) -> str:
    """Dates of one show inside [lo, hi], compact."""
    runs = [(max(d(e["start"]), lo), min(d(e["end"]), hi)) for e in evs if e.get("end")]
    days = sorted({d(e["start"]) for e in evs if not e.get("end")})
    times = {e["start"][11:16] for e in evs if not e.get("end") and e["start"][11:16] != "00:00"}
    parts = [("until " + fmt(b) if a == lo and lo == date.today() else span(a, b)) for a, b in runs]
    if days:
        if len(days) <= 5:
            parts.append(", ".join(fmt(x) for x in days))
        else:
            parts.append(f"{span(days[0], days[-1])} ({len(days)} performances)")
        if len(times) == 1 and len(days) <= 5:
            parts[-1] += " at " + times.pop()
    return "; ".join(parts)


def shows(events: list[dict], lo: date, hi: date) -> dict[str, list[dict]]:
    out = defaultdict(list)
    for e in events:
        first, last = d(e["start"]), d(e["end"]) if e.get("end") else d(e["start"])
        if first <= hi and last >= lo:
            out[key(e)].append(e)
    return out


def section(title: str, groups: dict[str, list[dict]], lo: date, hi: date, note: str = "") -> tuple[str, str]:
    by_genre = defaultdict(list)
    for evs in groups.values():
        fam = any(e.get("family") or e.get("genre") == "Family" for e in evs)
        by_genre["Family & kids" if fam else evs[0].get("genre", "Other")].append(evs)
    h = [f'<h2 style="font:600 20px Georgia,serif;color:#8e1b17;margin:28px 0 4px">{html.escape(title)}</h2>']
    t = [f"\n{title.upper()}\n"]
    if note:
        h.append(f'<p style="margin:0 0 8px;color:#666;font-size:13px">{html.escape(note)}</p>')
    if not groups:
        h.append('<p style="color:#666">Nothing this time.</p>')
        t.append("Nothing this time.\n")
    for g in ORDER + sorted(set(by_genre) - set(ORDER)):
        items = sorted(by_genre.get(g, []), key=lambda evs: (min(d(e["start"]) for e in evs), evs[0]["title"]))
        if not items:
            continue
        h.append(f'<h3 style="font:600 14px Arial,sans-serif;color:#b07a12;text-transform:uppercase;'
                 f'letter-spacing:.05em;margin:16px 0 4px">{html.escape(g)} ({len(items)})</h3><ul style="margin:0;padding-left:18px">')
        t.append(f"\n{g}\n")
        for evs in items:
            e = evs[0]
            link = e.get("url") or e.get("ticket_url") or PAGE
            dates = when(evs, lo, hi)
            h.append(f'<li style="margin:3px 0"><a href="{html.escape(link)}" style="color:#222;font-weight:600;'
                     f'text-decoration:none">{html.escape(e["title"])}</a> <span style="color:#666">· '
                     f'{html.escape(e["venue"])} · {html.escape(dates)}</span></li>')
            t.append(f"- {e['title']} · {e['venue']} · {dates}\n")
        h.append("</ul>")
    return "".join(h), "".join(t)


def exhibitions(items: list[dict], today: date) -> tuple[str, str]:
    """Exhibitions opening in the next 7 days and closing in the next 14."""
    opening = sorted((e for e in items if today <= d(e["start"]) <= today + timedelta(days=6)),
                     key=lambda e: e["start"])
    closing = sorted((e for e in items if d(e["start"]) < today and d(e["end"]) <= today + timedelta(days=13)
                      and "open-ended" not in e.get("tags", [])), key=lambda e: e["end"])
    h = [f'<h2 style="font:600 20px Georgia,serif;color:#8e1b17;margin:28px 0 4px">Exhibitions</h2>'
         f'<p style="margin:0 0 8px;color:#666;font-size:13px"><a href="{PAGE}#exhibitions" style="color:#8e1b17">'
         f'All {len(items)} exhibitions on now or coming up</a></p>']
    t = ["\nEXHIBITIONS\n"]
    for label, group, dates in (("Opening this week", opening, lambda e: "opens " + fmt(d(e["start"])) + " · until " + fmt(d(e["end"]))),
                                ("Last chance (closing within 2 weeks)", closing, lambda e: "until " + fmt(d(e["end"])))):
        if not group:
            continue
        h.append(f'<h3 style="font:600 14px Arial,sans-serif;color:#b07a12;text-transform:uppercase;letter-spacing:.05em;'
                 f'margin:16px 0 4px">{label} ({len(group)})</h3><ul style="margin:0;padding-left:18px">')
        t.append(f"\n{label}\n")
        for e in group:
            h.append(f'<li style="margin:3px 0"><a href="{html.escape(e.get("url") or PAGE)}" style="color:#222;'
                     f'font-weight:600;text-decoration:none">{html.escape(e["title"])}</a> <span style="color:#666">· '
                     f'{html.escape(e["venue"])} · {html.escape(dates(e))}</span></li>')
            t.append(f"- {e['title']} · {e['venue']} · {dates(e)}\n")
        h.append("</ul>")
    return "".join(h), "".join(t)


def main() -> None:
    data = json.loads((SITE / "events.json").read_text())
    events = data["events"]
    today = date.today()
    seen_file = SITE / "first_seen.json"
    if seen_file.exists():
        seen = json.loads(seen_file.read_text())
    else:  # first run: everything already listed is the baseline, not news
        seen = {"_baseline": today.isoformat()}
    current = {key(e) for e in events}
    for k in current - set(seen):
        seen[k] = today.isoformat()
    seen = {k: v for k, v in seen.items() if k in current or k == "_baseline"}
    seen_file.write_text(json.dumps(seen, ensure_ascii=False, indent=0, sort_keys=True))

    horizon = today + timedelta(days=WINDOW - 1)
    fresh_keys = {k for k, v in seen.items() if k != "_baseline" and v != seen["_baseline"]
                  and d(v) > today - timedelta(days=NEW_DAYS)}
    future = shows(events, today, date.max - timedelta(days=1))
    new = {k: v for k, v in future.items() if k in fresh_keys}
    soon = shows(events, today, horizon)

    h1, t1 = section("New this week", new, today, date.max - timedelta(days=1),
                     "Shows that appeared on a venue's site in the past 7 days.")
    h2, t2 = section(f"What's on: {span(today, horizon)}", soon, today, horizon)
    h3, t3 = exhibitions(data.get("exhibitions", []), today)
    failed = [NAMES.get(n, n) for n, s in data["sources"].items() if not s.get("ok")]
    warn = (f'<p style="color:#8e1b17;font-size:13px">Not refreshed this week: {html.escape(", ".join(failed))} '
            "(their last listings are still included).</p>") if failed else ""
    subject = (f"Rome on stage: {len(new)} new, {len(soon)} shows in the next 3 weeks"
               if new else f"Rome on stage: {len(soon)} shows in the next 3 weeks")
    body = (f'<div style="max-width:680px;margin:auto;font:14px/1.45 Arial,sans-serif;color:#222">'
            f'<h1 style="font:600 26px Georgia,serif;color:#8e1b17;margin:0">Rome on stage</h1>'
            f'<p style="margin:4px 0 0;color:#666">Week of {fmt(today)} {today.year} · '
            f'<a href="{PAGE}" style="color:#8e1b17">full calendar</a></p>{warn}{h1}{h2}{h3}'
            f'<p style="margin-top:28px;color:#999;font-size:12px">Built from the venues\' own sites and '
            f'060608. Check the venue page before buying.</p></div>')
    text = f"Rome on stage, week of {fmt(today)} {today.year}\n{PAGE}\n{t1}{t2}{t3}"
    (SITE / "digest.json").write_text(json.dumps({"subject": subject, "html": body, "text": text,
                                                  "generated": datetime.now().isoformat(timespec="minutes")},
                                                 ensure_ascii=False))
    print(subject)


if __name__ == "__main__":
    main()
