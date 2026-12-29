"""Out Now: films and series that have just come out, and that this server does not have.

Asked for by name on 30 Nov 2026: "when I go there I must see newest released movies that I do not
have". His three choices shape it — a film counts from its **earliest** release, cinema included
("release = earliest as possible, even cinema does it no worries"); a series counts when it premieres
**and** when a new season starts; and the window is **one month**.

It is built the way the streaming rows are (streaming.py), for the same reasons:

  The page never waits on a network.  A thread asks TMDB once a day and the answer goes into SQLite;
  the page reads SQLite. A slow or absent TMDB shows yesterday's list, or an empty page on a first
  run, never a spinner.

  TMDB's six-month limit on keeping their content (API Terms 1.C) is met by construction: each
  refresh replaces the whole list of its kind, and a title older than the window is never shown even
  if a refresh has failed for weeks. Nothing here is kept longer than a month and a day.

  What you own is left out at the moment the page is read, not when the list is fetched — so a film
  disappears from Out Now the day it lands in a library, without waiting for tomorrow's refresh.

"Earliest release" is TMDB's `primary_release_date`, which is the first date the film was shown
anywhere — a festival or a cinema somewhere — and is the date on its TMDB page.

1.29.0 — Coming soon (Vlad, 30 Nov 2026: a switch inside Out Now, **one year ahead**, and "if I ask him
to show me the movies that are anticipated it must show me the best and highly anticipated movies, not
just any movie but the most anticipated"). The same table holds both lists; a row's date says which it
is on — today or before is out, after today is coming. TMDB has no "most anticipated" list; what it
has is popularity, which for a film nobody has seen yet is made of people looking it up, adding it to
watchlists and voting on it — anticipation, in other words. So the year is asked for by popularity,
the most anticipated first, a few pages deep, and each title carries its `rank` in that order. A
series counts when it premieres or starts a new season inside the year, exactly as for Out Now.

1.29.0 also keeps each title's IMDb id (TMDB's external ids), asked for by Jarvis so a link to IMDb is
never a guess by title and year. It is asked for once per title and again after IMDB_AGE.

The newest list on TMDB is mostly titles nobody has seen: a short film with no poster and no votes is
as new as the biggest release of the month. So the month is asked for **by popularity**, the most
watched first, a few pages deep, and only then put in date order. A title without a poster is left
out; so are languages ticked off in Settings › Streaming services, which is the same list of "not for
this house" the streaming rows already obey.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import date, timedelta

from . import images, logs
from .db import db
from .metadata import TMDB, TMDBError

log = logs.get("outnow")

MOVIE, SHOW = "movie", "show"
KINDS = (MOVIE, SHOW)
WINDOW_DAYS = 30                  # his answer: "1 month is enough"
SOON_DAYS = 365                   # 1.29.0, his answer: "1 year"
OUT, SOON, ANY = "out", "soon", "any"
WHEN = (OUT, SOON)
SOON_MOVIE_PAGES = 5              # the hundred most anticipated films of the coming year
SOON_SHOW_PAGES = (3, 2)          # premieres, then shows with any episode due (for new seasons)
IMDB_AGE = 30 * 86400             # an IMDb id changes about never; asked for again monthly all the same
MAX_AGE = 20 * 3600               # once a day, with slack so it does not drift later every day
MOVIE_PAGES = 5                   # 20 a page: the hundred most watched films of the month
SHOW_PAGES = 4                    # the eighty most watched series with an episode out this month
# 1.32.0 (Vlad, 4 Dec: "the limit must be USA / American / European - the rest should be completely
# ignored from the whole fetch"; asked which borderline countries count, he kept Canada only). A title
# is fetched when its country of origin (TMDB's origin_country) includes one of these; a co-production
# counts if any of its countries does. Russia, Belarus, Turkey, Ukraine, Moldova and the Caucasus are out.
AMERICA = ("US", "CA")
EUROPE = ("AD", "AL", "AT", "BA", "BE", "BG", "CH", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GB",
          "GR", "HR", "HU", "IE", "IS", "IT", "LI", "LT", "LU", "LV", "MC", "ME", "MK", "MT", "NL", "NO",
          "PL", "PT", "RO", "RS", "SE", "SI", "SK", "SM", "VA", "XK")
COUNTRIES = frozenset(AMERICA + EUROPE)
ORIGIN = "|".join(sorted(COUNTRIES))   # TMDB's "any of these" for with_origin_country
GROUPS = {"europe": EUROPE, "america": AMERICA}
DETAIL_AGE = 6 * 3600             # how long the cast and trailer of one title are kept in memory
PREMIERE, SEASON = "premiere", "season"

state = {"running": False, "updated": None, "titles": 0, "error": None}
_lock = threading.Lock()
_details: dict[tuple[str, int], tuple[float, dict]] = {}
_fetched: dict[tuple[str, str], float] = {}       # (kind, when) -> last successful fetch, even an empty one


def today() -> date:
    return date.today()


def window(now: date | None = None, when: str = OUT) -> tuple[str, str]:
    now = now or today()
    if when == SOON:
        return (now + timedelta(days=1)).isoformat(), (now + timedelta(days=SOON_DAYS)).isoformat()
    return (now - timedelta(days=WINDOW_DAYS)).isoformat(), now.isoformat()


def enabled() -> bool:
    return TMDB().enabled


# ---- fetching ------------------------------------------------------------------------------------
def _genre_names(tmdb: TMDB) -> dict[str, dict[int, str]]:
    from . import streaming
    got = streaming._tmdb_genres(tmdb)
    return {k: {i: n for n, i in got.get(k, {}).items()} for k in KINDS}


_origin_refused = False        # TMDB answered nothing at all when asked by country (1.32.1)


def _discover(tmdb: TMDB, path: str, **params) -> dict:
    """A discover page asked for the USA, Canada and Europe only. TMDB documents with_origin_country as one
    country and does not say that "a|b" means either, so if a first page asked that way comes back with
    nothing at all, it is asked again without the country — and the countries are then left to the check
    every title passes anyway (`_fill_imdb` reads each film's own, a series brings its own), so nothing
    from elsewhere is kept either way. Logged once, so it can be seen which of the two TMDB does."""
    global _origin_refused
    if not _origin_refused:
        d = tmdb._get(path, with_origin_country=ORIGIN, **params)
        if d.get("results") or params.get("page", 1) != 1 or int(d.get("total_results") or 0):
            return d
        plain = tmdb._get(path, **params)
        if plain.get("results"):
            _origin_refused = True
            log.info("Out Now: TMDB answers nothing for several countries at once; filtering titles by their"
                     " own countries instead")
        return plain
    return tmdb._get(path, **params)


def _movies(tmdb: TMDB, start: str, end: str, pages: int = MOVIE_PAGES) -> list[dict]:
    out, seen = [], set()
    for page in range(1, pages + 1):
        d = _discover(tmdb, "/discover/movie", sort_by="popularity.desc", include_adult="false",
                      include_video="false", page=page,
                      **{"primary_release_date.gte": start, "primary_release_date.lte": end})
        for r in d.get("results", []):
            when = r.get("release_date") or ""
            if r.get("id") and r["id"] not in seen and start <= when <= end:
                seen.add(r["id"])
                out.append({**r, "_date": when, "_reason": PREMIERE, "_season": None})
        if page >= int(d.get("total_pages") or 1):
            break
    return out


def _new_season(show: dict, start: str, end: str) -> tuple[str, int | None, str] | None:
    """Why a series with an episode out this month counts as new, or None when it does not.

    A premiere inside the window counts. So does a season whose first episode is inside it. A series
    simply carrying on with a season that began two months ago is not new — it is on, which is
    different, and a page of everything currently airing would bury the things that just started.
    """
    first = show.get("first_air_date") or ""
    if start <= first <= end:
        return PREMIERE, 1, first
    best = None
    for s in show.get("seasons") or []:
        n, when = s.get("season_number"), s.get("air_date") or ""
        if n and n > 0 and start <= when <= end and (best is None or when > best[1]):
            best = (n, when)
    return (SEASON, best[0], best[1]) if best else None


def _next_season(show: dict, start: str, end: str) -> tuple[str, int | None, str] | None:
    """The coming-soon twin of _new_season: the *first* new start inside the year — a premiere, or the
    earliest season whose first episode is still to come. A season already under way is not coming."""
    first = show.get("first_air_date") or ""
    if start <= first <= end:
        return PREMIERE, 1, first
    best = None
    nxt = show.get("next_episode_to_air") or {}
    if nxt.get("episode_number") == 1 and nxt.get("season_number") and start <= (nxt.get("air_date") or "") <= end:
        best = (nxt["season_number"], nxt["air_date"])
    for s in show.get("seasons") or []:
        n, when = s.get("season_number"), s.get("air_date") or ""
        if n and n > 0 and start <= when <= end and (best is None or when < best[1]):
            best = (n, when)
    return (SEASON, best[0], best[1]) if best else None


def _shows(tmdb: TMDB, start: str, end: str, when: str = OUT) -> list[dict]:
    out, seen = [], set()
    # Out Now: anything with an episode out this month, then decided per series. Coming soon: the
    # year's premieres first (most anticipated first), then series with an episode due, for new seasons.
    queries = ([("air_date", SHOW_PAGES)] if when == OUT
               else [("first_air_date", SOON_SHOW_PAGES[0]), ("air_date", SOON_SHOW_PAGES[1])])
    decide = _new_season if when == OUT else _next_season
    for field, pages in queries:
        for page in range(1, pages + 1):
            d = _discover(tmdb, "/discover/tv", sort_by="popularity.desc", include_adult="false", page=page,
                          **{f"{field}.gte": start, f"{field}.lte": end})
            for r in d.get("results", []):
                tid = r.get("id")
                if not tid or tid in seen:
                    continue
                seen.add(tid)
                # One call per series to read its seasons: discover says an episode aired, not which.
                # The IMDb id comes in the same answer (1.29.0).
                try:
                    full = tmdb._get(f"/tv/{tid}", append_to_response="external_ids")
                except TMDBError:
                    continue
                why = decide(full, start, end)
                if why:
                    first = full.get("first_air_date") or r.get("first_air_date") or ""
                    out.append({**r, "_reason": why[0], "_season": why[1], "_date": why[2],
                                "_year": int(first[:4]) if first[:4].isdigit() else None,
                                "_seasons": int(full.get("number_of_seasons") or 0),
                                "_countries": _origin(full) or _origin(r),
                                "_imdb": ((full.get("external_ids") or {}).get("imdb_id") or None)})
            if page >= int(d.get("total_pages") or 1):
                break
    return out


def _origin(d: dict) -> list[str]:
    return sorted({str(c).upper() for c in d.get("origin_country") or [] if c})


def allowed(countries: list[str] | None) -> bool:
    """A title from the USA, Canada or Europe (any of its countries). 1.32.1: a title whose country is not
    known is left out too — Vlad: "the rest should be completely ignored" — so a film TMDB could not be
    asked about is kept out until a later refresh learns where it is from."""
    return bool(COUNTRIES & set(countries or ()))


_elsewhere: dict[int, float] = {}       # films read and found to be from elsewhere (1.32.0): not read daily


def _fill_imdb(tmdb: TMDB, kind: str, results: list[dict]) -> None:
    """The IMDb id and the countries of every film on the list (a series brings both with it, above).
    Discover answers a film without its country, so each film is read once — its details with the IMDb
    id appended, one call instead of the one before — and kept from the stored row while younger than
    IMDB_AGE, so a day's refresh asks only for the titles new to it."""
    with db() as con:
        known = {r["tmdb_id"]: (r["imdb_id"], r["imdb_at"], r["countries"]) for r in con.execute(
            "SELECT tmdb_id, imdb_id, imdb_at, countries FROM outnow_titles WHERE kind = ?", (kind,))}
    for r in results:
        if r.get("_imdb") is not None and r.get("_countries") is not None or not r.get("poster_path"):
            continue
        have = known.get(int(r["id"]))
        if have and have[1] and have[2] is not None and time.time() - have[1] < IMDB_AGE:
            r["_imdb"], r["_imdb_at"] = have[0], have[1]
            r.setdefault("_countries", json.loads(have[2]))
            continue
        if kind != MOVIE:
            continue
        if time.time() - _elsewhere.get(int(r["id"]), 0) < IMDB_AGE:
            r["_countries"] = ["ZZ"]          # known to be from elsewhere: dropped again without asking
            continue
        try:
            d = tmdb._get(f"/movie/{r['id']}", append_to_response="external_ids")
        except TMDBError:
            try:                       # the details refused: at least the IMDb id, as before 1.32.0
                r["_imdb"] = (tmdb._get(f"/movie/{r['id']}/external_ids").get("imdb_id") or None)
            except TMDBError:
                pass
            continue
        r["_imdb"] = ((d.get("external_ids") or {}).get("imdb_id") or d.get("imdb_id") or None)
        r["_countries"] = _origin(d) or sorted({str(c.get("iso_3166_1") or "").upper()
                                                for c in d.get("production_countries") or [] if c.get("iso_3166_1")}) or None
        if not allowed(r["_countries"]):
            _elsewhere[int(r["id"])] = time.time()


def _store(kind: str, results: list[dict], genres: dict[int, str], which: str = OUT) -> int:
    now = time.time()
    rows = []
    elsewhere = 0
    end = today().isoformat()
    with db() as con:              # a series new this month and again next year stays on Out Now
        out_now = {r[0] for r in con.execute(
            "SELECT tmdb_id FROM outnow_titles WHERE kind = ? AND release_date <= ?", (kind, end))}
    for r in results:
        if not r.get("poster_path"):              # no poster is the surest sign nobody is watching it
            continue
        if which == SOON and int(r["id"]) in out_now:
            continue
        if not allowed(r.get("_countries")):     # from elsewhere: not kept at all (1.32.0)
            elsewhere += 1
            continue
        when = r["_date"]
        rows.append((kind, int(r["id"]), r.get("title") or r.get("name") or "",
                     r.get("original_title") or r.get("original_name") or "",
                     r.get("_year") or (int(when[:4]) if when[:4].isdigit() else None), when, r["_reason"], r["_season"],
                     r.get("poster_path") or "", r.get("backdrop_path") or "", r.get("overview") or "",
                     float(r.get("vote_average") or 0) or None, int(r.get("vote_count") or 0),
                     float(r.get("popularity") or 0), (r.get("original_language") or "").lower(),
                     json.dumps([genres[g] for g in r.get("genre_ids") or [] if g in genres]), now,
                     r.get("_imdb"), r.get("_imdb_at") or (now if "_imdb" in r else None),
                     json.dumps(r["_countries"]) if r.get("_countries") else None))
    keep = kept(kind)
    # Each list replaces only its own rows: Out Now today and before, Coming soon after today.
    side = "release_date <= ?" if which == OUT else "release_date > ?"
    with db() as con:
        if keep:
            con.execute(f"DELETE FROM outnow_titles WHERE kind = ? AND {side}"
                        f" AND tmdb_id NOT IN ({','.join('?' * len(keep))})", (kind, end, *keep))
        else:
            con.execute(f"DELETE FROM outnow_titles WHERE kind = ? AND {side}", (kind, end))
        con.executemany(
            "INSERT OR REPLACE INTO outnow_titles (kind, tmdb_id, title, original_title, year, release_date,"
            " reason, season, poster, backdrop, overview, rating, votes, popularity, language, genres,"
            " fetched_at, imdb_id, imdb_at, countries)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    # 1.32.1: in the journal, so what the country limit did can be read on the server
    log.info("Out Now %s %s: kept %d, left out %d from other or unknown countries", kind, which, len(rows), elsewhere)
    return len(rows)


def refresh(force: bool = False, tmdb: TMDB | None = None) -> int:
    """Fetch the month. Each kind is replaced only when its own fetch succeeded, so a failure on
    series leaves yesterday's series in place rather than an empty half of the page."""
    tmdb = tmdb or TMDB()
    if not tmdb.enabled:
        raise TMDBError("No TMDB key: add one in Settings › Metadata.")
    names = _genre_names(tmdb)
    total = 0
    fresh: dict[str, set[int]] = {}
    for which in WHEN:
        start, end = window(when=which)
        for kind in KINDS:
            if not force and not _stale(kind, which):
                continue
            try:
                if kind == MOVIE:
                    got = _movies(tmdb, start, end, MOVIE_PAGES if which == OUT else SOON_MOVIE_PAGES)
                else:
                    got = _shows(tmdb, start, end, which)
                _fill_imdb(tmdb, kind, got)
            except TMDBError as exc:
                log.warning("Out Now could not fetch %s %ss: %s", "new" if which == OUT else "coming", kind, exc)
                continue
            total += _store(kind, got, names.get(kind, {}), which)
            _fetched[(kind, which)] = time.time()
            fresh.setdefault(kind, set()).update(int(r["id"]) for r in got if r.get("id"))
    # after both lists, so a kept title either list brought back today is not fetched a second time
    for kind, ids in fresh.items():
        _refresh_kept(tmdb, kind, ids)
    return total


def kept(kind: str) -> list[int]:
    """Titles that stay stored after they leave the month: one somebody put on My list, marked
    watched, or edited (1.28.0). Each is fetched again every day below, so nothing of TMDB's is kept
    stale — the six-month limit is met by refreshing, not by forgetting what a person asked for."""
    with db() as con:
        return sorted({r[0] for r in con.execute(
            "SELECT tmdb_id FROM outnow_marks WHERE kind = ? AND (watchlist = 1 OR watched = 1)"
            " UNION SELECT tmdb_id FROM outnow_edits WHERE kind = ?", (kind, kind))})


def _refresh_kept(tmdb: TMDB, kind: str, fresh: set[int]) -> None:
    """Fetch again the kept titles today's list did not bring back, so their stored copy is current."""
    with db() as con:
        old = [dict(r) for r in con.execute(
            "SELECT tmdb_id, fetched_at FROM outnow_titles WHERE kind = ?", (kind,))]
    for r in old:
        if r["tmdb_id"] in fresh or time.time() - (r["fetched_at"] or 0) < MAX_AGE:
            continue
        refresh_row(kind, r["tmdb_id"], tmdb)


def refresh_row(kind: str, tmdb_id: int, tmdb: TMDB | None = None) -> bool:
    """Fetch one stored title again from TMDB (its own details call) and update what the list keeps."""
    tmdb = tmdb or TMDB()
    if not tmdb.enabled:
        return False
    try:
        d = tmdb._get(f"/{'movie' if kind == MOVIE else 'tv'}/{tmdb_id}")
    except TMDBError as exc:
        log.info("Out Now could not refresh %s %s: %s", kind, tmdb_id, exc)
        return False
    first = d.get("release_date") if kind == MOVIE else d.get("first_air_date")
    with db() as con:
        row = con.execute("SELECT reason, season FROM outnow_titles WHERE kind = ? AND tmdb_id = ?",
                          (kind, tmdb_id)).fetchone()
    # 1.30.0: the date moves too. Until then a kept title (on My list, watched, edited) was fetched
    # every day and kept the date it had the day it was first stored — a release moved by TMDB never
    # showed. A film's date is its primary release; a series' is the date it is on the list for: its
    # premiere, or the first episode of the season it is listed with.
    when = None
    if kind == MOVIE:
        when = d.get("release_date") or None
    elif row and row["reason"] == PREMIERE:
        when = d.get("first_air_date") or None
    elif row and row["season"]:
        when = next((x.get("air_date") for x in d.get("seasons") or []
                     if x.get("season_number") == row["season"] and x.get("air_date")), None)
    with db() as con:
        if when:
            con.execute("UPDATE outnow_titles SET release_date = ? WHERE kind = ? AND tmdb_id = ?",
                        (when, kind, tmdb_id))
        con.execute("UPDATE outnow_titles SET title = ?, original_title = ?, year = COALESCE(?, year),"
                    " poster = COALESCE(NULLIF(?, ''), poster), backdrop = COALESCE(NULLIF(?, ''), backdrop),"
                    " overview = ?, rating = ?, votes = ?, popularity = ?, genres = ?, fetched_at = ?"
                    " WHERE kind = ? AND tmdb_id = ?",
                    (d.get("title") or d.get("name") or "", d.get("original_title") or d.get("original_name") or "",
                     int(first[:4]) if first and first[:4].isdigit() else None,
                     d.get("poster_path") or "", d.get("backdrop_path") or "", d.get("overview") or "",
                     float(d.get("vote_average") or 0) or None, int(d.get("vote_count") or 0),
                     float(d.get("popularity") or 0),
                     json.dumps([g["name"] for g in d.get("genres") or [] if g.get("name")]), time.time(),
                     kind, tmdb_id))
        if _origin(d):
            con.execute("UPDATE outnow_titles SET countries = ? WHERE kind = ? AND tmdb_id = ?",
                        (json.dumps(_origin(d)), kind, tmdb_id))
    _details.pop((kind, tmdb_id), None)
    return True


def _stale(kind: str, which: str = OUT) -> bool:
    if time.time() - _fetched.get((kind, which), 0) <= MAX_AGE:
        return False
    side = "release_date <= ?" if which == OUT else "release_date > ?"
    with db() as con:
        row = con.execute(f"SELECT MAX(fetched_at) AS at, SUM(countries IS NULL) AS unknown FROM outnow_titles"
                          f" WHERE kind = ? AND {side}", (kind, today().isoformat())).fetchone()
    # 1.32.0: a list stored before the country limit (no countries on its rows) is fetched again at once
    return not row or not row["at"] or time.time() - row["at"] > MAX_AGE or bool(row["unknown"])


def _run(force: bool) -> None:
    try:
        state["titles"] = refresh(force)
        state["updated"] = time.time()
        state["error"] = None
        log.info("Out Now refreshed: %d titles", state["titles"])
    except Exception as exc:                                  # noqa: BLE001 - a background thread
        state["error"] = str(exc)
        log.warning("Out Now could not be refreshed: %s", exc)
    finally:
        state["running"] = False


def request_refresh(force: bool = False) -> None:
    """Refresh in the background; nothing when one is running or there is no TMDB key."""
    if not enabled():
        return
    with _lock:
        if state["running"]:
            return
        state["running"] = True
    threading.Thread(target=_run, args=(force,), name="outnow-refresh", daemon=True).start()




# ---- what this server already has ----------------------------------------------------------------
def _owned() -> tuple[set[int], dict[int, set[int]]]:
    """Films owned, by TMDB id; series owned, by TMDB id, with the season numbers on disk.

    Films and series are numbered separately on TMDB — film 1399 and series 1399 are different
    things — so the two are never mixed. Every library counts, not only the ones the viewer can open:
    "do not have" means this house does not have it.
    """
    with db() as con:
        films = {r[0] for r in con.execute(
            "SELECT DISTINCT tmdb_id FROM items WHERE kind = 'movie' AND tmdb_id IS NOT NULL")}
        shows: dict[int, set[int]] = {}
        for r in con.execute(
                "SELECT s.tmdb_id, se.parent_index FROM items s"
                " LEFT JOIN items se ON se.parent_id = s.id AND se.kind = 'season'"
                " WHERE s.kind = 'show' AND s.tmdb_id IS NOT NULL"):
            shows.setdefault(r[0], set())
            if r[1] is not None:
                shows[r[0]].add(r[1])
    return films, shows


def _wanted(r: dict, films: set[int], shows: dict[int, set[int]], e: dict | None = None) -> bool:
    """Not on this server. A title matched by hand to another TMDB entry is checked under both."""
    ids = {r["tmdb_id"]} | ({e["match"]["tmdb_id"]} if e and e.get("match") else set())
    if r["kind"] == MOVIE:
        return not ids & films
    for i in ids:
        have = shows.get(i)
        if have is not None and not (r["reason"] == SEASON and r["season"] is not None and r["season"] not in have):
            return False          # a series already here appears only for a season it has not got
    return True


# ---- edits and marks (1.28.0) --------------------------------------------------------------------
# An Out Now title gets what a library title has — the hover preview, the pencil, the ⋮ menu, My list
# and Watched (Vlad, 30 Nov 2026: "same options all other tiles have … no difference"). It is not an
# item, so none of it can live in `items`, `watchlist` or `watch_state`: an unowned film there would
# turn up in search, on Home and in Jarvis's "play X". It lives here, and `carry_over()` hands all of
# it to the real item on the day the title lands in a library — his choice, "carry over".
#
# An edit stores only the fields that were locked in the editor (changing a field locks it, as for a
# library title), so an unlocked field keeps following TMDB. Artwork chosen by hand is locked too.
EDITABLE = {MOVIE: ("title", "sort_title", "original_title", "edition", "release_date", "year", "certification",
                    "rating", "runtime", "studios", "tagline", "overview", "genres", "directors", "writers"),
            SHOW: ("title", "sort_title", "original_title", "release_date", "year", "certification", "rating",
                   "studios", "tagline", "overview", "genres", "creators")}
ART = ("poster", "backdrop", "logo")


def _edit_row(r) -> dict:
    return {"vals": json.loads(r["vals"] or "{}"), "locked": json.loads(r["locked"] or "[]"),
            "art": json.loads(r["art"] or "{}"), "extra": json.loads(r["extra"] or "{}"),
            "match": json.loads(r["match"]) if r["match"] else None}


def edit_of(kind: str, tmdb_id: int) -> dict:
    with db() as con:
        r = con.execute("SELECT * FROM outnow_edits WHERE kind = ? AND tmdb_id = ?", (kind, tmdb_id)).fetchone()
    return _edit_row(r) if r else {"vals": {}, "locked": [], "art": {}, "extra": {}, "match": None}


def _edits() -> dict[tuple[str, int], dict]:
    with db() as con:
        return {(r["kind"], r["tmdb_id"]): _edit_row(r) for r in con.execute("SELECT * FROM outnow_edits")}


def save_edit(kind: str, tmdb_id: int, e: dict) -> None:
    empty = not (e["vals"] or e["art"] or e["extra"] or e["match"])
    with db() as con:
        if empty:
            con.execute("DELETE FROM outnow_edits WHERE kind = ? AND tmdb_id = ?", (kind, tmdb_id))
            return
        con.execute("INSERT INTO outnow_edits (kind, tmdb_id, vals, locked, art, extra, match, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(kind, tmdb_id) DO UPDATE SET vals = excluded.vals,"
                    " locked = excluded.locked, art = excluded.art, extra = excluded.extra, match = excluded.match,"
                    " updated_at = excluded.updated_at",
                    (kind, tmdb_id, json.dumps(e["vals"]), json.dumps(sorted(set(e["locked"]))), json.dumps(e["art"]),
                     json.dumps(e["extra"]), json.dumps(e["match"]) if e["match"] else None, time.time()))
    _details.pop((kind, tmdb_id), None)


def marks_for(uid: int) -> dict[tuple[str, int], dict]:
    with db() as con:
        return {(r["kind"], r["tmdb_id"]): {"watchlist": bool(r["watchlist"]), "watched": bool(r["watched"])}
                for r in con.execute("SELECT * FROM outnow_marks WHERE user_id = ?", (uid,))}


def set_mark(uid: int, kind: str, tmdb_id: int, field: str, on: bool) -> None:
    assert field in ("watchlist", "watched")
    with db() as con:
        con.execute(f"INSERT INTO outnow_marks (user_id, kind, tmdb_id, {field}, at) VALUES (?, ?, ?, ?, ?)"
                    f" ON CONFLICT(user_id, kind, tmdb_id) DO UPDATE SET {field} = excluded.{field}, at = excluded.at",
                    (uid, kind, tmdb_id, 1 if on else 0, time.time()))
        con.execute("DELETE FROM outnow_marks WHERE watchlist = 0 AND watched = 0")


# ---- what a title looks like: TMDB, then a hand match, then the edits -----------------------------
def _ref(path: str | None) -> str | None:
    return f"tmdb:{path}" if path else None


def _stored(r: dict) -> dict:
    return {"title": r["title"], "original_title": r["original_title"] or None, "year": r["year"],
            "release_date": r["release_date"], "overview": r["overview"] or None,
            "genres": json.loads(r["genres"] or "[]"), "rating": r["rating"],
            "poster": _ref(r["poster"]), "backdrop": _ref(r["backdrop"]), "logo": None}


def _live(kind: str, tmdb_id: int) -> dict:
    """The full TMDB record (metadata.TMDB.movie/show, the same reader a library title uses), asked for
    when a title is opened or previewed and kept in memory for six hours. {} when TMDB is away."""
    hit = _details.get((kind, tmdb_id))
    if hit and time.time() - hit[0] < DETAIL_AGE:
        return hit[1]
    tmdb = TMDB()
    if not tmdb.enabled:
        return {}
    try:
        d = tmdb.movie(tmdb_id) if kind == MOVIE else tmdb.show(tmdb_id)
    except (TMDBError, KeyError, TypeError, ValueError) as exc:      # an odd answer must not break the page
        log.info("Out Now details for %s %s could not be fetched: %s", kind, tmdb_id, exc)
        return {}
    # The trailer by LENTA's own ranking (official, your language, HD), as the editor offers them —
    # the reader above takes the first trailer it meets, which is often an unofficial upload.
    try:
        vids = tmdb.videos(kind, tmdb_id)
    except TMDBError:
        vids = []
    if vids:
        d.setdefault("extra", {})["trailer"] = vids[0]["key"]
    if len(_details) > 300:
        _details.clear()
    _details[(kind, tmdb_id)] = (time.time(), d)
    return d


def effective(r: dict, e: dict | None = None, live: bool = False) -> dict:
    """The title as LENTA shows it. `release_date` stays the list's own date (why it is on Out Now);
    the edited one is `premiere` — the editor's "Originally available"."""
    e = e or {"vals": {}, "art": {}, "extra": {}, "match": None, "locked": []}
    v = _stored(r)
    v.update({"tagline": None, "certification": None, "runtime": None, "studios": [], "directors": [],
              "writers": [], "creators": [], "cast": [], "trailer": None, "edition": None, "sort_title": None,
              "seasons": None, "premiere": None})
    kind, tid = r["kind"], r["tmdb_id"]
    if e.get("match"):
        m = e["match"]
        kind, tid = m.get("kind") or kind, m["tmdb_id"]
        v.update({k: m["data"].get(k) for k in ("title", "original_title", "year", "overview", "genres",
                                                 "rating", "poster", "backdrop") if m.get("data", {}).get(k)})
    if live:
        d = _live(kind, tid)
        if d:
            ex = d.get("extra") or {}
            for k in ("title", "original_title", "overview", "tagline", "genres", "rating", "certification",
                      "runtime", "poster", "backdrop", "logo"):
                if d.get(k):
                    v[k] = d[k]
            v["premiere"] = d.get("release_date")
            for k in ("studios", "directors", "writers", "creators"):
                v[k] = ex.get(k) or []
            v["cast"] = [{"name": c["name"], "character": c.get("character") or ""}
                         for c in (ex.get("cast") or [])[:12] if c.get("name")]
            v["trailer"] = ex.get("trailer")
            if kind == SHOW:
                v["seasons"] = len([n for n in (d.get("seasons") or {}) if n]) or None
    for k, val in e.get("vals", {}).items():
        if k == "release_date":
            v["premiere"] = val
        else:
            v[k] = val
    for k in ART:
        if e.get("art", {}).get(k):
            v[k] = e["art"][k]
    if e.get("extra", {}).get("trailer") is not None:
        v["trailer"] = e["extra"]["trailer"] or None          # "" = No trailer, chosen in the editor
    return v


def _when(r: dict) -> str:
    return SOON if (r["release_date"] or "") > today().isoformat() else OUT


def _label(r: dict) -> str:
    d = r["release_date"]
    try:
        when = date.fromisoformat(d)
        nice = f"{when.day} {when.strftime('%b')}"
        if when.year != today().year:
            nice += f" {when.year}"
    except ValueError:
        nice = d
    if r["kind"] == SHOW:
        return f"New series · {nice}" if r["reason"] == PREMIERE else f"Season {r['season']} · {nice}"
    return f"Coming {nice}" if _when(r) == SOON else f"Out {nice}"


def _countries(r: dict) -> list[str] | None:
    try:
        return json.loads(r["countries"]) if r.get("countries") else None
    except ValueError:
        return None


def _card(r: dict, e: dict | None = None, mark: dict | None = None, v: dict | None = None) -> dict:
    v = v or effective(r, e)
    return {
        "kind": "outnow", "media": r["kind"], "tmdb_id": r["tmdb_id"], "id": f"{r['kind']}-{r['tmdb_id']}",
        "title": v["title"], "year": v["year"], "release_date": r["release_date"],
        "reason": r["reason"], "season": r["season"], "label": _label(r),
        "poster": images.url(v["poster"]), "backdrop": images.url(v["backdrop"]),
        "rating": v["rating"], "genres": v["genres"], "href": f"#/outnow/{r['kind']}/{r['tmdb_id']}",
        "when": _when(r), "rank": r.get("_rank"), "imdb_id": r.get("imdb_id") or None,
        "countries": _countries(r) or [],
        "in_watchlist": bool((mark or {}).get("watchlist")), "watched": bool((mark or {}).get("watched")),
    }


def _rows(kind: str = "any", when: str = OUT) -> list[dict]:
    from . import streaming
    start, end = window(when=when)
    where = "release_date >= ? AND release_date <= ?"
    params: list = [start, end]
    if kind in KINDS:
        where += " AND kind = ?"
        params.append(kind)
    with db() as con:
        rows = [dict(r) for r in con.execute(
            f"SELECT * FROM outnow_titles WHERE {where} ORDER BY release_date DESC, popularity DESC", params)]
    films, shows = _owned()
    edits = _edits()
    off = streaming.languages_off()
    rows = [r for r in rows if _wanted(r, films, shows, edits.get((r["kind"], r["tmdb_id"])))
            and (r["language"] or "") not in off and allowed(_countries(r))]
    if True:
        # How popular, 1 = most: TMDB popularity among the list's films (or series) you have not got,
        # before any filter, so "the third most anticipated" means the same in every view. On Coming
        # soon that is anticipation; on Out Now (1.30.0, asked for by Jarvis for "what are the most
        # watched movies?") it is how popular the month's releases are. TMDB's score is built from
        # daily votes, page views, favourites and watchlist additions, the release (or episode) date
        # and the previous day's score — interest on TMDB, not tickets sold or hours watched.
        for k in KINDS:
            for i, r in enumerate(sorted((r for r in rows if r["kind"] == k),
                                         key=lambda r: (-(r["popularity"] or 0), r["tmdb_id"])), 1):
                r["_rank"] = i
    return rows


SORTS = {"release": "Newest released", "title": "Title", "rating": "Rating", "popularity": "Most popular",
         "year": "Year", "anticipated": "Most anticipated"}
DEFAULT_SORT = {OUT: "release", SOON: "anticipated"}


def known_genres() -> list[str]:
    """Every genre name a title here can carry: TMDB's own lists (kept by streaming.py, read without a
    network call) and whatever the stored titles say. A filter asking for anything else is a mistake."""
    with db() as con:
        names = {r[0] for r in con.execute("SELECT DISTINCT name FROM stream_genres WHERE name != ''")}
        for r in con.execute("SELECT genres FROM outnow_titles"):
            names.update(json.loads(r[0] or "[]"))
    return sorted(names, key=str.casefold)
STATUS = ("", "unwatched", "watched", "mylist")


def name_score(q: str, r: dict) -> float:
    """1.30.0: how well spoken words fit a title on the lists — LENTA's own name matching (find.py):
    "Dune 3" is "Dune: Part Three", Roman numerals and number words count as digits, and Cyrillic said
    the way an English title sounds matches by sound when nothing matches by letters."""
    from . import find
    said = find.tokens(q)
    names = [find.tokens(n) for n in (r.get("title"), r.get("original_title")) if n]
    best = max((find.score_name(said, n) for n in names), default=0)
    if not best and said and any(all(any(find._same_word(w, x) for x in n) for w in said) for n in names):
        # Every word said is in the name but the name has a number that was not said: "Dune" for "Dune:
        # Part Three". For playing, that is a different film (find.py); for looking a title up it is a
        # fit, ranked below one that is said in full.
        best = 30
    if not best and find.CYRILLIC.search(q.casefold()):
        spoken = find.sound_tokens(q, spoken=True)
        best = max((find.score_sound(spoken, find.sound_tokens(n)) for n in
                    (r.get("title"), r.get("original_title")) if n), default=0)
    return best


def countries_of(asked: list[str]) -> set[str]:
    """`country=US,GB` or a group (`europe`, `america`) → the codes it means."""
    out: set[str] = set()
    for a in asked:
        out.update(GROUPS.get(a.lower()) or (a.upper(),))
    return out


def titles(kind: str = "any", uid: int | None = None, genre: str | list[str] = "", year: int | None = None,
           sort: str = "", status: str = "", when: str = OUT, q: str = "", country: list[str] | None = None) -> dict:
    """The page: newest first, nothing this server has. Starts a refresh when the list is a day old.

    `genres` and `years` describe the whole month of this kind, before genre/year/status narrow it, so
    the menus always offer every choice there is (as a library's genre menu does)."""
    if any(_stale(k) for k in KINDS):
        request_refresh()
    with db() as con:
        at = con.execute("SELECT MAX(fetched_at) AS at FROM outnow_titles").fetchone()["at"]
    edits = _edits()
    marks = marks_for(uid) if uid else {}
    cards = []
    sort = sort or DEFAULT_SORT.get(when, "release")
    # 1.30.0: when="any" is both lists at once — what a search by name looks through.
    for r in (_rows(kind, OUT) + _rows(kind, SOON) if when == ANY else _rows(kind, when)):
        key = (r["kind"], r["tmdb_id"])
        e = edits.get(key)
        v = effective(r, e)
        c = _card(r, e, marks.get(key), v)
        c["_pop"], c["_sort"] = r["popularity"], (v.get("sort_title") or v["title"] or "").lower()
        if q:
            c["_score"] = name_score(q, {"title": v["title"], "original_title": r["original_title"]})
            if not c["_score"]:
                continue
        cards.append(c)
    genres: dict[str, int] = {}
    for c in cards:
        for g in c["genres"]:
            genres[g] = genres.get(g, 0) + 1
    years = sorted({c["year"] for c in cards if c["year"]}, reverse=True)
    lands: dict[str, int] = {}
    for c in cards:
        for k in set(c["countries"]) & COUNTRIES:
            lands[k] = lands.get(k, 0) + 1
    if country:                        # 1.32.0: any of them matches; a group stands for its countries
        want = countries_of(country)
        cards = [c for c in cards if want & set(c["countries"])]
    wanted = {g.casefold() for g in ([genre] if isinstance(genre, str) else genre) if g}
    if wanted:                         # 1.29.0: one or more, any of them matches, any letter case
        cards = [c for c in cards if wanted & {g.casefold() for g in c["genres"]}]
    if year:
        cards = [c for c in cards if c["year"] == year]
    if status == "unwatched":
        cards = [c for c in cards if not c["watched"]]
    elif status == "watched":
        cards = [c for c in cards if c["watched"]]
    elif status == "mylist":
        cards = [c for c in cards if c["in_watchlist"]]
    if when == SOON and sort == "release":
        cards.sort(key=lambda c: (c["release_date"], -(c["_pop"] or 0)))      # soonest first
    elif sort == "title":
        cards.sort(key=lambda c: c["_sort"])
    elif sort == "rating":
        cards.sort(key=lambda c: -(c["rating"] or 0))
    elif sort in ("popularity", "anticipated"):
        cards.sort(key=lambda c: -(c["_pop"] or 0))
    elif sort == "year":
        cards.sort(key=lambda c: -(c["year"] or 0))          # stable: newest released first within a year
    if q:                              # the best fit first; the order chosen above breaks a tie
        cards.sort(key=lambda c: -c["_score"])
    for c in cards:
        c.pop("_pop", None)
        c.pop("_sort", None)
        c.pop("_score", None)
    return {"titles": cards, "enabled": enabled(), "updated": at, "running": state["running"],
            "error": state["error"], "days": {OUT: WINDOW_DAYS, SOON: SOON_DAYS}.get(when), "when": when,
            "sort": sort,
            "genres": [{"name": g, "count": n} for g, n in sorted(genres.items(), key=lambda x: (-x[1], x[0]))],
            "years": years,
            "countries": [{"code": k, "count": n} for k, n in sorted(lands.items(), key=lambda x: (-x[1], x[0]))]}


def wishes(uid: int) -> list[dict]:
    """This person's My list entries from Out Now — kept after the title leaves the month, and dropped
    the moment it is on the server (where the library entry has taken its place)."""
    films, shows = _owned()
    edits = _edits()
    out = []
    with db() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT t.*, m.at AS marked FROM outnow_marks m JOIN outnow_titles t"
            " ON t.kind = m.kind AND t.tmdb_id = m.tmdb_id WHERE m.user_id = ? AND m.watchlist = 1"
            " ORDER BY m.at DESC", (uid,))]
    for r in rows:
        e = edits.get((r["kind"], r["tmdb_id"]))
        if _wanted(r, films, shows, e):
            out.append(_card(r, e, {"watchlist": True}))
    return out


# ---- one title -----------------------------------------------------------------------------------
def detail_row(kind: str, tmdb_id: int, any_age: bool = False) -> dict | None:
    """The stored row for a title on the list now — inside the month — or None. With any_age, a title
    kept after the month (on someone's My list, marked watched or edited) is found too."""
    start, end = window()[0], window(when=SOON)[1]          # Out Now's month and Coming soon's year
    q, p = "SELECT * FROM outnow_titles WHERE kind = ? AND tmdb_id = ?", [kind, tmdb_id]
    if not any_age:
        q += " AND release_date >= ? AND release_date <= ?"
        p += [start, end]
    with db() as con:
        row = con.execute(q, p).fetchone()
    return dict(row) if row else None


# ---- any title by id, read only (1.30.0) -----------------------------------------------------------
# Jarvis keeps reminders on its own side, by (media, tmdb_id), and asks about each once a day. Vlad, 1
# Dec 2026: Jarvis must only read — "he only must read but he must be having this information". So a
# title off both lists is fetched from TMDB on request, kept in memory for LOOKUP_AGE and never stored:
# asking changes nothing on the server. A stored title older than LOOKUP_AGE is fetched again first, so
# the date given is never more than a day old; `date_checked_at` says when it was asked.
LOOKUP_AGE = 20 * 3600
_lookups: dict[tuple[str, int], tuple[float, dict | None, dict | None]] = {}
# TMDB's release types (https://developer.themoviedb.org/reference/movie-release-dates): 1 premiere,
# 2 limited cinema, 3 cinema, 4 digital, 5 physical, 6 TV.
CINEMA_TYPES, DIGITAL_TYPES = (3, 2), (4,)


def _fetch_title(kind: str, tmdb_id: int, tmdb: TMDB | None = None) -> tuple[dict | None, dict | None]:
    """(a row shaped like a stored one, the region's own dates) — from TMDB, cached for LOOKUP_AGE."""
    hit = _lookups.get((kind, tmdb_id))
    if hit and time.time() - hit[0] < LOOKUP_AGE:
        return hit[1], hit[2]
    tmdb = tmdb or TMDB()
    if not tmdb.enabled:
        return None, None
    try:
        d = tmdb._get(f"/{'movie' if kind == MOVIE else 'tv'}/{tmdb_id}",
                      append_to_response="external_ids,release_dates" if kind == MOVIE else "external_ids")
    except TMDBError:
        _lookups[(kind, tmdb_id)] = (time.time(), None, None)
        return None, None
    now = time.time()
    if kind == MOVIE:
        when, reason, season = d.get("release_date") or "", PREMIERE, None
    else:
        today_ = today()
        why = (_next_season(d, (today_ + timedelta(days=1)).isoformat(), "9999-12-31")
               or _latest_start(d))
        reason, season, when = why if why else (PREMIERE, 1, d.get("first_air_date") or "")
    first = d.get("release_date") if kind == MOVIE else d.get("first_air_date")
    row = {"kind": kind, "tmdb_id": tmdb_id, "title": d.get("title") or d.get("name") or "",
           "original_title": d.get("original_title") or d.get("original_name") or "",
           "year": int(first[:4]) if first and first[:4].isdigit() else None, "release_date": when or "",
           "reason": reason, "season": season, "poster": d.get("poster_path") or "",
           "backdrop": d.get("backdrop_path") or "", "overview": d.get("overview") or "",
           "rating": float(d.get("vote_average") or 0) or None, "votes": int(d.get("vote_count") or 0),
           "popularity": float(d.get("popularity") or 0), "language": d.get("original_language") or "",
           "genres": json.dumps([g["name"] for g in d.get("genres") or [] if g.get("name")]),
           "fetched_at": now, "imdb_id": (d.get("external_ids") or {}).get("imdb_id") or d.get("imdb_id") or None,
           "imdb_at": now, "countries": json.dumps(_origin(d)) if _origin(d) else None}
    local = _local_dates(d) if kind == MOVIE else None
    _lookups[(kind, tmdb_id)] = (now, row, local)
    return row, local


def _latest_start(show: dict) -> tuple[str, int, str] | None:
    """A series with nothing coming: the start of its latest season, or its premiere."""
    seasons = [s for s in show.get("seasons") or [] if (s.get("season_number") or 0) > 0 and s.get("air_date")]
    if seasons:
        s = max(seasons, key=lambda s: s["air_date"])
        return (PREMIERE, 1, s["air_date"]) if s["season_number"] == 1 else (SEASON, s["season_number"], s["air_date"])
    return None


def _local_dates(d: dict) -> dict:
    """The film's own dates in this server's region (Settings › Metadata region): first in cinemas and
    first digitally. TMDB's release_date is the first showing anywhere, which is often a premiere abroad."""
    from . import streaming
    reg = streaming.region()
    found = next((c for c in (d.get("release_dates") or {}).get("results") or [] if c.get("iso_3166_1") == reg), {})
    def first(types):
        got = sorted((r.get("release_date") or "")[:10] for r in found.get("release_dates") or []
                     if r.get("type") in types and r.get("release_date"))
        return got[0] if got else None
    return {"country": reg, "cinema": first(CINEMA_TYPES), "digital": first(DIGITAL_TYPES)}


def lookup_row(kind: str, tmdb_id: int) -> dict | None:
    """The title as it is now: the stored row (fetched again first if it is a day old), else TMDB's."""
    r = detail_row(kind, tmdb_id, any_age=True)
    if r and time.time() - (r["fetched_at"] or 0) > LOOKUP_AGE and refresh_row(kind, tmdb_id):
        r = detail_row(kind, tmdb_id, any_age=True)
    if r:
        return r
    return _fetch_title(kind, tmdb_id)[0]


def on_server(kind: str, tmdb_id: int, user: dict | None) -> int | None:
    """The library item this title already is, in a library this account may see — or None."""
    from . import auth
    if not user:
        return None
    where, params = auth.library_filter(user, "library_id")
    with db() as con:
        row = con.execute(f"SELECT id FROM items WHERE kind = :kind AND tmdb_id = :tid AND {where}"
                          " ORDER BY id LIMIT 1", {"kind": kind, "tid": tmdb_id, **params}).fetchone()
    return row["id"] if row else None


def detail(kind: str, tmdb_id: int, uid: int | None = None, any_age: bool = False,
           user: dict | None = None, lookup: bool = False) -> dict | None:
    r = lookup_row(kind, tmdb_id) if lookup else detail_row(kind, tmdb_id, any_age)
    if r is None:
        return None
    stored = detail_row(kind, tmdb_id) is not None
    r["_rank"] = next((x["_rank"] for x in _rows(kind, _when(r)) if x["tmdb_id"] == tmdb_id), None)
    e = edit_of(kind, tmdb_id)
    v = effective(r, e, live=True)
    films, shows = _owned()
    mark = marks_for(uid).get((kind, tmdb_id)) if uid else None
    out = {**_card(r, e, mark, v),
           "original_title": v["original_title"], "overview": v["overview"], "votes": r["votes"],
           "tagline": v["tagline"], "runtime": v["runtime"], "seasons": v["seasons"], "cast": v["cast"],
           "directors": v["directors"], "creators": v["creators"], "writers": v["writers"],
           "studios": v["studios"], "networks": v["studios"] if kind == SHOW else [],
           "certification": v["certification"], "logo": images.url(v["logo"]), "premiere": v["premiere"],
           "trailer": v["trailer"], "owned": not _wanted(r, films, shows, e),
           "matched_to": e["match"]["tmdb_id"] if e.get("match") else None,
           "tmdb_url": f"https://www.themoviedb.org/{'movie' if kind == MOVIE else 'tv'}/"
                       f"{e['match']['tmdb_id'] if e.get('match') else tmdb_id}"}
    out["details"] = bool(_details.get(((e.get("match") or {}).get("kind") or kind,
                                        (e.get("match") or {}).get("tmdb_id") or tmdb_id)))
    if lookup:
        out["listed"] = stored                     # on Out Now's month or Coming soon's year right now
        out["date_checked_at"] = _iso(r["fetched_at"])
        out["local_release"] = _fetch_title(kind, tmdb_id)[1] if kind == MOVIE else None
        item = on_server(kind, tmdb_id, user)
        out["on_server"], out["item_id"] = item is not None, item
    return out


def _iso(ts: float | None) -> str | None:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds") if ts else None


# ---- the day it arrives --------------------------------------------------------------------------
def carry_over(item_id: int) -> int:
    """Hand an Out Now title's edits, My list and Watched to the library item it has just become.

    Called once the scanner's match has written the item's TMDB id (metadata.match_item). Edits go in
    as locked fields and locked artwork, exactly as if they had been made in the editor on the item, so
    the next refresh keeps them. My list and Watched become the real ones. Then the Out Now records go:
    the item is the title now. Returns how many records were carried."""
    with db() as con:
        it = con.execute("SELECT id, kind, tmdb_id, extra FROM items WHERE id = ?", (item_id,)).fetchone()
    if not it or it["kind"] not in KINDS or not it["tmdb_id"]:
        return 0
    kind, tid = it["kind"], it["tmdb_id"]
    keys = {tid}
    with db() as con:
        for r in con.execute("SELECT tmdb_id, match FROM outnow_edits WHERE kind = ?", (kind,)):
            if r["match"] and json.loads(r["match"]).get("tmdb_id") == tid:
                keys.add(r["tmdb_id"])
        marks = [dict(r) for r in con.execute(
            f"SELECT * FROM outnow_marks WHERE kind = ? AND tmdb_id IN ({','.join('?' * len(keys))})", (kind, *keys))]
        edits = [(r["tmdb_id"], _edit_row(r)) for r in con.execute(
            f"SELECT * FROM outnow_edits WHERE kind = ? AND tmdb_id IN ({','.join('?' * len(keys))})", (kind, *keys))]
    if not marks and not edits:
        return 0
    from . import api_editor
    for _, e in edits:
        values = dict(e["vals"])
        for k in ("trailer", "trailer_name", "trailer_source", "trailer_links"):
            if k in e["extra"]:
                values[k] = e["extra"][k]
        current = set(json.loads(it["extra"] or "{}").get("locked_fields") or [])
        locked = sorted(current | set(e["locked"]) | {k for k in ART if e["art"].get(k)}
                        | ({"trailer"} if "trailer" in e["extra"] else set()))
        try:
            if values or locked:
                api_editor.save_metadata(item_id, api_editor.MetadataBody(values=values, locked=locked))
            for k in ART:
                if e["art"].get(k):
                    api_editor._set_art(item_id, k, e["art"][k])
        except Exception as exc:                          # noqa: BLE001 — a bad edit must not stop a scan
            log.warning("Out Now edits for item %s could not be carried over: %s", item_id, exc)
    with db() as con:
        for m in marks:
            if m["watchlist"]:
                con.execute("INSERT OR IGNORE INTO watchlist(user_id, item_id, added_at) VALUES(?, ?, ?)",
                            (m["user_id"], item_id, m["at"] or time.time()))
            if m["watched"]:
                ids = [item_id] if kind == MOVIE else [r[0] for r in con.execute(
                    "SELECT e.id FROM items e JOIN items se ON se.id = e.parent_id WHERE se.parent_id = ?",
                    (item_id,))]
                for i in ids:
                    con.execute("INSERT INTO watch_state(user_id, item_id, position, completed, play_count, updated_at)"
                                " VALUES(?, ?, 0, 1, 1, ?) ON CONFLICT(user_id, item_id) DO UPDATE SET completed = 1,"
                                " updated_at = excluded.updated_at", (m["user_id"], i, time.time()))
        con.execute(f"DELETE FROM outnow_marks WHERE kind = ? AND tmdb_id IN ({','.join('?' * len(keys))})",
                    (kind, *keys))
        con.execute(f"DELETE FROM outnow_edits WHERE kind = ? AND tmdb_id IN ({','.join('?' * len(keys))})",
                    (kind, *keys))
    log.info("Out Now: carried %d marks and %d edits over to item %s", len(marks), len(edits), item_id)
    return len(marks) + len(edits)
