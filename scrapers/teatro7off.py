"""Teatro 7 Off Kids: the family season of Teatro 7 Off (Wix site).

The kids season page shows each production as a poster image whose dates are
painted into the picture, so it has no machine-readable dates. The home page,
however, announces the next kids show in text, in a box linking to the kids
page: 'sabato 19 dicembre ore 17:30' / 'Teatro Pantegano' / 'MARY CHRISTMAS'.
Both pages are read paragraph by paragraph: a paragraph with a day, a month and
a time starts a show, and the next paragraph in capitals is its title.
So usually only the next upcoming kids show is known.
"""
from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from .common import Event, Fetcher, MONTHS_IT, rome, tidy_title

BASE = "https://www.teatro7off.it"
KIDS = f"{BASE}/teatro-7-off-kids-2026-2027"
VENUE = "Teatro 7 Off"

_MONTH = re.compile(r"\b(" + "|".join(k for k in MONTHS_IT if len(k) > 3) + r")\b(?:\s+(\d{4}))?", re.I)
_TIME = re.compile(r"(?:ore|h\.?)\s*(\d{1,2})(?:[:.](\d{2}))?", re.I)
_SKIP = re.compile(r"laborator|corso|scuol", re.I)


def _dates(text: str) -> list[tuple[date, int, int]]:
    """'sabato 19 dicembre ore 17:30', 'sabato 9 e domenica 10 gennaio 2027 h.17:30'."""
    times = [(int(h), int(m or 0)) for h, m in _TIME.findall(text)]
    rest = _TIME.sub(" ", text)
    today = date.today()
    out, prev = [], 0
    for mm in _MONTH.finditer(rest):
        mon = MONTHS_IT[mm.group(1).lower()]
        if mm.group(2):
            y = int(mm.group(2))
        else:  # season runs Oct-May: a month well before today is next year's
            y = today.year + 1 if mon < today.month - 2 else today.year
        for d in re.findall(r"\b(\d{1,2})\b", rest[prev:mm.start()]):
            try:
                day = date(y, mon, int(d))
            except ValueError:
                continue
            out += [(day, hh, mi) for hh, mi in times or [(0, 0)]]
        prev = mm.end()
    return out


def _is_title(p: str) -> bool:
    letters = [c for c in p if c.isalpha()]
    return len(letters) >= 3 and sum(c.isupper() for c in letters) / len(letters) > 0.8


def _shows(html: str, home: bool) -> list[tuple[str, list[tuple[date, int, int]]]]:
    soup = BeautifulSoup(html, "html.parser")
    root = soup.find(id="PAGES_CONTAINER") or soup
    # On the home page only the box that links to the kids page (the others are
    # adult shows); on the kids page itself, everything.
    boxes = [root]
    if home:
        linked = [s for s in root.find_all("section") if s.find("a", href=KIDS)]
        # innermost ones: a wrapper section would also hold the adult shows
        boxes = [s for s in linked if not any(o is not s and s in o.parents for o in linked)]
    out = []
    for box in boxes:
        paras = [" ".join(p.get_text(" ", strip=True).replace("\u200b", " ").split())
                 for p in box.find_all(["p", "h1", "h2", "h3", "h4", "h5", "h6"])]
        paras = [p for p in paras if p]
        for i, p in enumerate(paras):
            ds = _dates(p)
            if not ds or len(p) > 80:
                continue
            title = next((q for q in paras[i + 1:i + 4] if _is_title(q) and not _dates(q)), "")
            if title:
                out.append((title, ds))
    return out


def scrape(f: Fetcher) -> list[Event]:
    today = date.today()
    seen, events = set(), []
    for url, home in ((BASE + "/", True), (KIDS, False)):
        try:
            shows = _shows(f.get(url), home)
        except Exception:
            continue
        for title, ds in shows:
            if _SKIP.search(title):
                continue
            title = tidy_title(title)
            for day, hh, mi in ds:
                key = (title.lower(), day, hh, mi)
                if day < today or key in seen:
                    continue
                seen.add(key)
                events.append(Event(title=title, start=rome(day.year, day.month, day.day, hh, mi),
                                    venue=VENUE, organizer=VENUE, url=KIDS, source="teatro7off",
                                    tags=["bambini", "famiglie"]))
    return events
