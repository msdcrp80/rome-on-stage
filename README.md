# Music in Rome

One calendar of every announced music performance at Rome's main venues,
refreshed daily from the venues' own websites.

| Source | What it covers | How it's read |
|---|---|---|
| `scrapers/operaroma.py` | Teatro dell'Opera di Roma: Teatro Costanzi, Teatro Nazionale, Caracalla, other spaces | The season list (`admin-ajax.php?action=stagione`), then each show's page for every performance date and time |
| `scrapers/santacecilia.py` | Accademia di Santa Cecilia concerts at the Auditorium | The concert calendar (`?pg=N` returns everything at once); exact times from each concert's add-to-calendar link. Concerts on tour abroad are skipped |
| `scrapers/auditorium.py` | Fondazione Musica per Roma at the Auditorium Parco della Musica: pop, jazz, songwriters, festivals, talks | The `/it/eventi/page/N/` listing cards. Santa Cecilia concerts listed there are skipped as duplicates |

## Output

- `site/events.json`: every upcoming performance (title, start time in Europe/Rome, venue, hall, genre, links)
- `site/calendar.ics`: the same as a calendar feed. Subscribe to its URL in Google Calendar ("Other calendars → From URL") or Apple Calendar
- `site/index.html`: the web page. It has a day-by-day activity strip, filters by venue and genre, and search

## Run it yourself

```bash
pip install -r requirements.txt
python build.py              # all venues, takes about 2 minutes (polite 1.5 s between requests)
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

Good next candidates: Teatro Olimpico (Accademia Filarmonica Romana), IUC at the Aula
Magna of Sapienza, Teatro Sistina and Teatro Brancaccio (musicals), Teatro Palladium.

## Being polite

One run a day, one request at a time with a pause between them, an honest User-Agent,
and every event links back to the venue's own page for details and tickets.
