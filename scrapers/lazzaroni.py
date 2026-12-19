"""Teatro di Villa Lazzaroni (teatrovillalazzaroni.com).

Each season is one WordPress page under "In scena" (/in-scena/stagione-2026-2027/),
found through the pages API (children of the "In scena" page). On it every show
is a "team member" card (`.team-member`: company in h5, title in h3, text in
`.nectar_team_bio`) preceded by a red heading with its dates ("18 e 19 dicembre",
"dal 22 al 24 gennaio", "13 novembre ANNULLATO"). No years and no showtimes are
given: the year comes from the season slug, and shows become date-only entries.
The theatre mixes adult and children's shows without a label, so kids' shows are
recognised from the card text ("a misura di bambino", "per bambini", "dai 4 anni",
a Disney/animation classic...).
"""
from __future__ import annotations

import json
import re
from datetime import date

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, run_or_day, tidy_title

SITE = "https://teatrovillalazzaroni.com"
VENUE = "Teatro di Villa Lazzaroni"
_SEASON = re.compile(r"stagione-(\d{4})-(\d{4})")
_TOKEN = re.compile(r"\d{1,2}|[a-zà-ù]+", re.I)
_KIDS = re.compile(
    r"misura di bambin|per (?:i |tutti i )?bambin|bambini e (?:le )?famiglie|per (?:le |tutta la )?famigli"
    r"|teatro (?:per )?ragazzi|(?:dai|dagli|per bambini di)\s+\d{1,2}\s+(?:ai\s+\d{1,2}\s+)?anni"
    r"|classico disney|animazione della disney|fiaba musicale|spettacolo per l'infanzia",
    re.I)
_DANCE = re.compile(r"danza|dance|flamenco|balletto", re.I)


def _dates(heading: str, y1: int, y2: int) -> tuple[list[date], bool] | None:
    """'18 e 19 dicembre' -> ([18 dic, 19 dic], False); 'dal 22 al 24 gennaio' -> ([22, 24 gen], True)."""
    days, out = [], []
    for tok in _TOKEN.findall(heading):
        if tok.isdigit():
            days.append(int(tok))
        elif (mon := MONTHS_IT.get(tok.lower())) and days:
            year = y1 if mon >= 8 else y2
            for d in days:
                try:
                    out.append(date(year, mon, d))
                except ValueError:
                    pass
            days = []
    if not out:
        return None
    return out, bool(re.search(r"\bdal\b", heading, re.I)) and len(out) >= 2


def scrape(f: Fetcher) -> list[Event]:
    today = date.today()
    parent = json.loads(f.get(f"{SITE}/wp-json/wp/v2/pages?slug=in-scena&_fields=id"))
    pages = json.loads(f.get(f"{SITE}/wp-json/wp/v2/pages?parent={parent[0]['id']}&per_page=100&_fields=slug,link"))
    seasons = sorted((int(m.group(1)), int(m.group(2)), p["link"]) for p in pages
                     if (m := _SEASON.search(p["slug"])) and int(m.group(2)) >= today.year)
    events: list[Event] = []
    for y1, y2, link in seasons:
        soup = BeautifulSoup(f.get(link), "html.parser")
        for card in soup.select(".team-member"):
            head = card.find_previous("h3", class_="vc_custom_heading")
            name = card.select_one(".team-meta h3")
            if not (head and name):
                continue
            heading = head.get_text(" ", strip=True)
            if "annullat" in heading.lower() or "rinviat" in heading.lower():
                continue
            parsed = _dates(heading, y1, y2)
            if not parsed:
                continue
            days, is_run = parsed
            company = card.select_one(".team-meta h5")
            company = company.get_text(" ", strip=True) if company else ""
            bio = card.select_one(".nectar_team_bio")
            text = " ".join([name.get_text(" ", strip=True), company, bio.get_text(" ", strip=True) if bio else ""])
            if re.search(r"\blaborator", name.get_text(" ", strip=True), re.I):
                continue
            title = tidy_title(name.get_text(" ", strip=True))
            tags = []
            if _KIDS.search(text):
                tags.append("bambini")
            if _DANCE.search(company) or _DANCE.search(title):
                tags.append("danza")
            ticket = next((a["href"] for a in card.select("a[href]") if "ticket" in a["href"]), "")
            kw = dict(venue=VENUE, organizer=VENUE, url=link, ticket_url=ticket, source="lazzaroni", tags=tags)
            if is_run:
                if days[-1] >= today:
                    events.append(run_or_day(title, days[0], days[-1], **kw))
            else:
                events += [run_or_day(title, d, d, **kw) for d in days if d >= today]
    return events
