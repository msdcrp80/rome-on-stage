"""Teatro dell'Opera di Roma (operaroma.it): Costanzi, Teatro Nazionale, Caracalla.

The season page loads its shows from admin-ajax.php?action=stagione. Each show
page then lists every performance ("Le date") with day, month and time, but no
year, so the year comes from the date range given in the season list.
"""
from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, rome

AJAX = "https://www.operaroma.it/wp-admin/admin-ajax.php?action=stagione&lang=it"
SEASON_PAGE = "https://www.operaroma.it/stagione/"

CATEGORY = {"Opere": "Opera", "Balletti": "Ballet", "Concerti": "Classical",
            "Opere in Concerto": "Opera", "Eventi Speciali": "Special event",
            "Caracalla": "Opera"}

RANGE_RE = re.compile(r"(\d{1,2})\s+([A-Za-z]+)(?:\s+(\d{4}))?(?:\s*-\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4}))?")


def _seasons(f: Fetcher) -> list[str]:
    """Current and future seasons, e.g. ['2026-2027', '2027-2028']."""
    html = f.get(SEASON_PAGE)
    found = sorted(set(re.findall(r'#stagione-(\d{4}-\d{4})', html)))
    this_year = date.today().year
    return [s for s in found if int(s[5:]) >= this_year] or found[-1:]


def _year_for(month: int, rng: tuple[date, date] | None, season: str) -> int:
    """Pick the year that puts `month` inside the show's date range."""
    if rng:
        lo = (rng[0].year, rng[0].month)
        hi = (rng[1].year, rng[1].month)
        for y in range(rng[0].year, rng[1].year + 1):
            if lo <= (y, month) <= hi:
                return y
        return rng[1].year
    first = int(season[:4])  # seasons run roughly autumn to summer
    return first if month >= 8 else first + 1


def _range(txt: str, season: str) -> tuple[date, date] | None:
    m = RANGE_RE.search(txt)
    if not m:
        return None
    d1, m1, y1, d2, m2, y2 = m.groups()
    mo1 = MONTHS_IT.get(m1.lower())
    if not mo1:
        return None
    if d2:
        mo2 = MONTHS_IT.get(m2.lower())
        y2i = int(y2)
        y1i = int(y1) if y1 else (y2i if mo1 <= mo2 else y2i - 1)
        return date(y1i, mo1, int(d1)), date(y2i, mo2, int(d2))
    y = int(y1) if y1 else _year_for(mo1, None, season)
    d = date(y, mo1, int(d1))
    return d, d


def _shows(f: Fetcher, season: str) -> list[dict]:
    html = f.post(AJAX, {"genre": "tutti", "location": "tutti", "mesi": "tutti", "season": season})
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for li in soup.select("li.spettacolo"):
        a = li.select_one("a.title")
        if not a:
            continue
        terms = [t.get_text(" ", strip=True) for t in li.select(".terms a")]
        d = li.select_one(".date")
        loc = li.select_one(".location")
        composer = li.select_one(".musica-di")
        out.append({
            "title": a.get_text(" ", strip=True),
            "url": a["href"],
            "terms": terms,
            "range": _range(d.get_text(" ", strip=True), season) if d else None,
            "location": loc.get_text(" ", strip=True) if loc else "",
            "composer": composer.get_text(" ", strip=True).replace("\xa0", " ").strip() if composer else "",
        })
    return out


def _performances(f: Fetcher, show: dict, season: str) -> list[Event]:
    soup = BeautifulSoup(f.get(show["url"]), "html.parser")
    where = ""
    h = soup.select_one(".widget_dove .widget-inner h3")
    if h:
        where = h.get_text(" ", strip=True)
    where = where or show["location"] or "Teatro Costanzi"
    category = next((CATEGORY[t] for t in show["terms"] if t in CATEGORY), show["terms"][0] if show["terms"] else "")
    title = show["title"]
    if show["composer"]:
        title = f"{title} ({show['composer']})"
    events = []
    for li in soup.select("ul.datelist > li"):
        day = li.select_one(".giorno")
        mon = li.select_one(".mese")
        turno = li.select_one(".turno")
        if not (day and mon):
            continue
        month = MONTHS_IT.get(mon.get_text(strip=True).lower()[:3])
        if not month:
            continue
        tm = re.search(r"(\d{1,2})[:.](\d{2})", turno.get_text(" ", strip=True) if turno else "")
        hh, mm = (int(tm.group(1)), int(tm.group(2))) if tm else (0, 0)
        year = _year_for(month, show["range"], season)
        buy = li.select_one("a.buy")
        events.append(Event(
            title=title, start=rome(year, month, int(day.get_text(strip=True)), hh, mm),
            venue=where, category=category, organizer="Teatro dell'Opera di Roma",
            url=show["url"], ticket_url=buy["href"] if buy else "", source="operaroma",
            tags=[t for t in show["terms"] if t not in CATEGORY],
        ))
    # Shows with no per-performance list (one-off events): use the season-list date.
    if not events and show["range"]:
        s = show["range"][0]
        events.append(Event(title=title, start=rome(s.year, s.month, s.day), venue=where,
                            category=category, organizer="Teatro dell'Opera di Roma",
                            url=show["url"], source="operaroma"))
    return events


def scrape(f: Fetcher) -> list[Event]:
    events: dict[str, Event] = {}
    today = date.today()
    for season in _seasons(f):
        for show in _shows(f, season):
            if show["range"] and show["range"][1] < today:
                continue  # finished: don't fetch its page
            for ev in _performances(f, show, season):
                events[ev.id] = ev
    return list(events.values())
