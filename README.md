# Rome on stage

One calendar of what's on at Rome's theatres and concert halls (plays, musicals,
comedy, opera, ballet, concerts), refreshed daily from the venues' own websites.
Stadium and arena concerts are deliberately out of scope.

| Source | Venues | How it's read | Times? |
|---|---|---|---|
| `operaroma.py` | Teatro Costanzi, Teatro Nazionale, Caracalla (Opera di Roma) | Season list endpoint, then each show's page | Every performance |
| `santacecilia.py` | Santa Cecilia concerts at the Auditorium | Concert calendar (`?pg=N`); tour dates abroad skipped | Every concert |
| `auditorium.py` | Auditorium Parco della Musica (pop, jazz, festivals, talks) | `/it/eventi/page/N/` cards; Santa Cecilia duplicates skipped | Every event |
| `teatro256.py` | Teatro Brancaccio, Sala Umberto | `/wp-json/teatro256/v1/spettacoli-futuri` (same theme on both sites) | Every performance |
| `vittoria.py` | Teatro Vittoria | WordPress API for the season, then each show's "Calendario delle repliche" table | Every performance |
| `olimpico.py` | Teatro Olimpico | The Events Calendar API (`/wp-json/tribe/events/v1/events`) | Date range only |
| `teatrodiroma.py` | Teatro Argentina, India, Valle, Torlonia | `/wp-json/tdr/v2/plays/calendar` (POST); tours skipped | Date range only |
| `manzoni.py` | Teatro Manzoni | `/programma/` page, then each show's "Dettaglio orari" lines (the site's events API needs a login); year-long series pages skipped | Every performance for short engagements; date range for long runs |
| `ghione.py` | Teatro Ghione | iCal export (`/spettacoli/?ical=1`, slow: 1–2 min) | Date range only |
| `comune.py` | Every other theatre and concert hall in Rome's official listing: Sistina, Quirino, Ambra Jovinelli, Parioli, Vascello, de' Servi, Belli, Off/Off, Casa del Jazz, Aula Magna (IUC) and ~40 more | 060608's public API (`ws.comune.roma.it/060608/api/public/entita/ricerca`), categories Teatro, Musica, Danza. Kept only when the host is a theatre, concert hall, Casa della cultura or conservatory; stadiums, arenas, clubs, bars, hotels and months-long "season" placeholders are dropped, and so are venues already read directly | Date range only |

Where a site gives only a run ("17 Dec – 6 Jan"), the event has an `end` date and
no time; the page lists it in full on its opening day and as "Also on stage" on the
following days. Some runs are series of separate evenings (e.g. a concert season),
so check the theatre's page for the exact nights.

Genres are unified in `build.py` (`GENRES`, `PRIORITY`, `TITLE_HINTS`) into: Opera,
Ballet & dance, Classical, Concerts, Theatre, Musicals, Comedy, Family, Other.

### Coverage notes

Venues that come only from the city listing (060608) depend on each theatre
submitting its programme there, so some show fewer listings than their own site
(e.g. Sistina, Quirino). Their own sites refused connections from the build
environment; a direct scraper is worth trying where they turn out reachable.

## Output

- `site/events.json`: every upcoming performance (title, start time in Europe/Rome, venue, hall, genre, links)
- `site/calendar.ics`: the same as a calendar feed. Subscribe to its URL in Google Calendar ("Other calendars → From URL") or Apple Calendar
- `site/index.html`: the web page. It has a day-by-day activity strip, filters by venue and genre, and search

## Run it yourself

```bash
pip install -r requirements.txt
python build.py              # all venues, takes about 6-7 minutes (polite 1.5 s between requests)
python build.py operaroma    # just one venue; the others keep their last data
cd site && python -m http.server 8000   # then open http://localhost:8000
```

`build.py` exits with code 1 if any venue fails or returns nothing. A venue that fails
keeps its events from the last good run, so one broken site doesn't blank the calendar.

## Daily updates on GitHub (free)

1. Push this folder to a GitHub repository.
2. Settings → Pages → Build and deployment → Source: **GitHub Actions**.
3. Actions → *Update listings* → **Run workflow** once. After that it runs every morning.

The site is then at `https://<your-user>.github.io/<repo>/` and the feed at
`https://<your-user>.github.io/<repo>/calendar.ics`.

Note that GitHub Pages sites are public, even when the repository is private, unless
you are on a paid plan that offers private Pages. The data is all public listings anyway.

## Adding a venue

Write `scrapers/<venue>.py` with a `scrape(fetcher) -> list[Event]` function and add it to
`SCRAPERS` in `build.py`. Before writing HTML parsing, look for these, in order:
`<script type="application/ld+json">` with `"@type": "Event"`, an `.ics` or RSS feed,
a WordPress REST/AJAX endpoint, and "add to calendar" links.

Good next candidates: the ones under "Not covered yet", IUC at the Aula Magna of
Sapienza, Teatro Palladium, Teatro Belli, Teatro della Cometa, Off/Off Theatre.

## Being polite

One run a day, one request at a time with a pause between them, an honest User-Agent,
and every event links back to the venue's own page for details and tickets.

## Weekly email

`digest.py` runs after each daily build and writes `site/digest.json`: shows that
first appeared in the past 7 days ("New this week", tracked in
`site/first_seen.json`) and everything on in the next 3 weeks, one line per show,
grouped by genre. A weekly scheduled task in Claude fetches that file and emails it
from the owner's Gmail.
