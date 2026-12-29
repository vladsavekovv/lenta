"""Out Now (1.27.0): the month's new films and series that this server does not have.

Vlad, 30 Nov 2026: "this must be for movies I do not have — the movies must be fetched from TMDB …
when I go there I must see newest released movies that I do not have", with "normal thumbnails just
like every other movie / series in Lenta", both films and series. His answers to the open questions:
release = **earliest**, cinema included; a series counts at its **premiere and at a new season**;
**one month** back; named **Out Now**.

What this holds:
  1. the fetch (against a fake TMDB, no network): the month is asked for by popularity with the right
     date window; a title with no poster, or outside the window, is not stored; a series counts only
     for a premiere or a season that starts inside the window, not one merely carrying on;
  2. the page: newest first; everything this server owns left out — films and series numbered apart,
     as TMDB numbers them; a series already here appears only for a season it lacks; a film added
     after the fetch disappears at once; languages ticked off are left out; a row older than the
     month never shows even if refreshes have failed; a failed half of a refresh keeps yesterday's;
  3. one title: only titles on the list; cast, runtime and the official trailer, cached; works with
     TMDB away from what the list stored;
  4. who can read it: signed-in people, not an assistant key, not anyone signed out;
  5. on every client: the menu entry (desktop side menu, the HBO top bar, phone chips, all three
     television builds), the same cards a library uses, All / Movies / Series, the title page, and
     TMDB's notice in their own words.
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get("LENTA_TEST_BASE", "http://127.0.0.1:8597")
DB = Path(os.environ.get("LENTA_TEST_DB", "/tmp/claude-0/intro/data/lenta.db"))
NOTICE = ("This product uses TMDB and the TMDB APIs but is not endorsed, certified, "
          "or otherwise approved by TMDB.")

fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


TODAY = date.today()
ago = lambda n: (TODAY - timedelta(days=n)).isoformat()          # noqa: E731

# ======================================================================== 1–3: in-process, fake TMDB
# The server's own modules against a database of their own, so nothing here touches the shared fixture
# or the network. Run in a child process so LENTA_DATA_DIR is the child's alone.
INPROC = r'''
import json, os, sys, time
sys.path.insert(0, os.path.join(sys.argv[1], "server"))
out = {}
try:
    from lenta import db as dbm, outnow, assistant
    from lenta.metadata import TMDBError
except Exception as e:                                          # the module is missing on 1.26.14
    print(json.dumps({"import_error": repr(e)})); sys.exit(0)
dbm.init_db()
outnow.allowed = (lambda countries: True) if hasattr(outnow, 'allowed') else None   # 1.32.1: these fakes predate the country limit; it has its own test (test_outnow_countries)
A = lambda n: __import__("datetime").date.fromordinal(__import__("datetime").date.today().toordinal() - n).isoformat()

MOVIES = [
    {"id": 101, "title": "Glass Harbour", "release_date": A(3), "poster_path": "/a.jpg", "popularity": 90, "genre_ids": [28], "original_language": "en"},
    {"id": 102, "title": "No Poster Yet", "release_date": A(5), "poster_path": None, "popularity": 80, "original_language": "en"},
    {"id": 103, "title": "Too Old", "release_date": A(45), "poster_path": "/c.jpg", "popularity": 70, "original_language": "en"},
    {"id": 104, "title": "Owned Film", "release_date": A(10), "poster_path": "/d.jpg", "popularity": 60, "original_language": "en"},
    {"id": 105, "title": "Saffron Road", "release_date": A(20), "poster_path": "/e.jpg", "popularity": 50, "original_language": "hi"},
    {"id": 106, "title": "Copper Tide", "release_date": A(1), "poster_path": "/f.jpg", "popularity": 40, "original_language": "en"},
]
SHOWS = {   # discover row, then the full record
    201: ({"id": 201, "name": "Lantern Bay", "poster_path": "/s1.jpg", "popularity": 90, "original_language": "en"},
          {"first_air_date": A(6), "number_of_seasons": 1, "seasons": [{"season_number": 1, "air_date": A(6)}]}),
    202: ({"id": 202, "name": "North Ledger", "poster_path": "/s2.jpg", "popularity": 80, "original_language": "en"},
          {"first_air_date": "2019-01-01", "number_of_seasons": 3, "seasons": [{"season_number": 0, "air_date": A(2)}, {"season_number": 2, "air_date": "2021-01-01"}, {"season_number": 3, "air_date": A(12)}]}),
    203: ({"id": 203, "name": "Long Running", "poster_path": "/s3.jpg", "popularity": 70, "original_language": "en"},
          {"first_air_date": "2020-01-01", "number_of_seasons": 5, "seasons": [{"season_number": 5, "air_date": A(60)}]}),
    204: ({"id": 204, "name": "Owned Show New Season", "poster_path": "/s4.jpg", "popularity": 60, "original_language": "en"},
          {"first_air_date": "2018-01-01", "number_of_seasons": 3, "seasons": [{"season_number": 3, "air_date": A(4)}]}),
    205: ({"id": 205, "name": "Owned Show Has It", "poster_path": "/s5.jpg", "popularity": 50, "original_language": "en"},
          {"first_air_date": "2018-01-01", "number_of_seasons": 3, "seasons": [{"season_number": 3, "air_date": A(8)}]}),
    104: ({"id": 104, "name": "Series Sharing A Film Number", "poster_path": "/s6.jpg", "popularity": 40, "original_language": "en"},
          {"first_air_date": A(9), "number_of_seasons": 1, "seasons": [{"season_number": 1, "air_date": A(9)}]}),
}

from lenta import metadata as _md


class Fake:
    """TMDB's answers, with LENTA's real readers (movie, show, videos) on top, so what is tested is the
    code that reads them and not a copy of it."""
    enabled = True
    language, region = "en-US", "US"
    movie, show, videos = _md.TMDB.movie, _md.TMDB.show, _md.TMDB.videos
    def _image_language(self):
        return "en,null"
    def __init__(self, fail=()):
        self.calls, self.fail = [], fail
    def _get(self, path, **p):
        self.calls.append((path, p))
        if any(path.startswith(f) for f in self.fail):
            raise TMDBError("away")
        if path.startswith("/genre/"):
            return {"genres": [{"id": 28, "name": "Action"}]}
        if path == "/discover/movie":
            return {"results": MOVIES if p.get("page") == 1 else [], "total_pages": 1}
        if path == "/discover/tv":
            return {"results": [v[0] for v in SHOWS.values()], "total_pages": 1}
        # the list's own per-series call (1.29.0 appends the external ids, which TMDB answers in the same call)
        if path.startswith("/tv/") and p.get("append_to_response", "external_ids") == "external_ids":
            return {**SHOWS[int(path.split("/")[2])][1], "external_ids": {"imdb_id": f"tt0{path.split('/')[2]}"}}
        if path == "/movie/101/videos":
            return {"results": [{"site": "YouTube", "type": "Teaser", "key": "teaser1"},
                                {"site": "YouTube", "type": "Trailer", "key": "trailer-unofficial", "official": False},
                                {"site": "YouTube", "type": "Trailer", "key": "trailer-official", "official": True}]}
        if path in ("/movie/101",):
            return {"id": 101, "title": "Glass Harbour", "runtime": 118, "tagline": "Hold fast", "genres": [{"name": "Action"}],
                    "credits": {"cast": [{"name": "Ana Petrova", "character": "Mira"}], "crew": [{"job": "Director", "name": "Ivo Dan"}]},
                    "videos": {"results": [{"site": "YouTube", "type": "Teaser", "key": "teaser1"},
                                           {"site": "YouTube", "type": "Trailer", "key": "trailer-unofficial", "official": False},
                                           {"site": "YouTube", "type": "Trailer", "key": "trailer-official", "official": True}]}}
        raise TMDBError("Not found on TMDB")

with dbm.db() as con:
    con.execute("INSERT INTO libraries (id, name, kind, paths) VALUES (1, 'F', 'movies', '[]'), (2, 'S', 'shows', '[]')")
    con.execute("INSERT INTO items (id, library_id, kind, key, title, tmdb_id) VALUES (1, 1, 'movie', 'm1', 'Owned Film', 104)")
    con.execute("INSERT INTO items (id, library_id, kind, key, title, tmdb_id) VALUES (2, 2, 'show', 's4', 'O4', 204)")
    con.execute("INSERT INTO items (id, library_id, kind, parent_id, key, title, parent_index) VALUES (3, 2, 'season', 2, 's4:1', 'Season 1', 1), (4, 2, 'season', 2, 's4:2', 'Season 2', 2)")
    con.execute("INSERT INTO items (id, library_id, kind, key, title, tmdb_id) VALUES (5, 2, 'show', 's5', 'O5', 205)")
    con.execute("INSERT INTO items (id, library_id, kind, parent_id, key, title, parent_index) VALUES (6, 2, 'season', 5, 's5:3', 'Season 3', 3)")

f = Fake()
out["stored"] = outnow.refresh(force=True, tmdb=f)
out["movie_params"] = next(p for path, p in f.calls if path == "/discover/movie")
out["tv_params"] = next(p for path, p in f.calls if path == "/discover/tv")
with dbm.db() as con:
    out["rows"] = [dict(r) for r in con.execute("SELECT kind, tmdb_id, reason, season, release_date FROM outnow_titles")]
out["all"] = outnow.titles("any")["titles"]
out["movies"] = outnow.titles("movie")["titles"]
out["shows"] = outnow.titles("show")["titles"]

# languages ticked off in Settings › Streaming services
dbm.set_setting("streaming_languages_off", json.dumps(["hi"]))
out["lang_off"] = [t["tmdb_id"] for t in outnow.titles("movie")["titles"]]
dbm.set_setting("streaming_languages_off", "[]")

# a film arrives after the fetch: gone at once
with dbm.db() as con:
    con.execute("INSERT INTO items (id, library_id, kind, key, title, tmdb_id) VALUES (7, 1, 'movie', 'm7', 'Copper Tide', 106)")
out["after_add"] = [t["tmdb_id"] for t in outnow.titles("movie")["titles"]]
out["detail_owned"] = (outnow.detail("movie", 106) or {}).get("owned")

# one title
outnow.TMDB = lambda: f                                         # the detail call builds its own client
n0 = len(f.calls)
d1 = outnow.detail("movie", 101)
n1 = len(f.calls)
d2 = outnow.detail("movie", 101)
out["detail"] = d1
out["detail_calls"] = [n1 - n0, len(f.calls) - n1]
out["detail_unlisted"] = outnow.detail("movie", 999999)
out["detail_unlisted_show"] = outnow.detail("show", 101)
outnow._details.clear()
outnow.TMDB = lambda: Fake(fail=("/movie/",))
out["detail_offline"] = outnow.detail("movie", 101)

# a refresh whose series half fails keeps yesterday's series; the films are replaced. The detail calls'
# stand-in TMDB is taken away first: switched on, the page itself would start a background refresh.
class Off: enabled = False
outnow.TMDB = lambda: Off()
# a refresh whose series half fails keeps yesterday's series; the films are replaced
MOVIES[:] = [{"id": 150, "title": "Fresh One", "release_date": A(0), "poster_path": "/n.jpg", "popularity": 1, "original_language": "en"}]
outnow.refresh(force=True, tmdb=Fake(fail=("/discover/tv",)))
with dbm.db() as con:
    out["after_partial"] = sorted((r[0], r[1]) for r in con.execute("SELECT kind, tmdb_id FROM outnow_titles"))
    # a row older than the month stays out of the page even when nothing has replaced it
    con.execute("UPDATE outnow_titles SET release_date = ? WHERE tmdb_id = 150", (A(31),))
out["stale_row"] = [t["tmdb_id"] for t in outnow.titles("movie")["titles"]]

SC = (["watch"], ["titles"], ["library"], ["admin"])
out["key_allowed"] = [assistant.allowed("GET", "/api/outnow", s, True) for s in SC]
out["key_detail"] = [assistant.allowed("GET", "/api/outnow/movie/101", s, True) for s in SC]
print(json.dumps(out, default=str))
'''

print("1. the fetch: the month by popularity, a real window, no junk")
tmp = tempfile.mkdtemp()
env = {**os.environ, "LENTA_DATA_DIR": tmp}
proc = subprocess.run([sys.executable, "-I", "-c", INPROC, str(ROOT)], capture_output=True, text=True, env=env, timeout=120)
try:
    R = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:                                               # noqa: BLE001 — shown as a red check
    R = {"import_error": (proc.stderr or proc.stdout)[-800:]}
check(f"the Out Now server module exists and runs{'' if 'import_error' not in R else ': ' + R['import_error'][:200]}",
      "import_error" not in R)
mp, tp = R.get("movie_params") or {}, R.get("tv_params") or {}
check("films are asked for from 30 days ago to today, by earliest release",
      mp.get("primary_release_date.gte") == ago(30) and mp.get("primary_release_date.lte") == ago(0))
check("films are asked for most watched first (the junk filter)", mp.get("sort_by") == "popularity.desc")
check("no adult titles are asked for", mp.get("include_adult") == "false" and tp.get("include_adult") == "false")
check("series are asked for by an episode inside the same window",
      tp.get("air_date.gte") == ago(30) and tp.get("air_date.lte") == ago(0) and tp.get("sort_by") == "popularity.desc")
rows = {(r["kind"], r["tmdb_id"]): r for r in R.get("rows") or []}
check("a film with no poster is not stored", bool(rows) and ("movie", 102) not in rows)
check("a film outside the window is not stored even if TMDB returns it", bool(rows) and ("movie", 103) not in rows)
check("a series premiering this month is stored as a premiere",
      (rows.get(("show", 201)) or {}).get("reason") == "premiere" and rows[("show", 201)]["release_date"] == ago(6))
check("a series whose season 3 began this month is stored as season 3, dated by that season",
      (rows.get(("show", 202)) or {}).get("reason") == "season" and rows[("show", 202)]["season"] == 3
      and rows[("show", 202)]["release_date"] == ago(12))
check("specials (season 0) never count as a new season", (rows.get(("show", 202)) or {}).get("season") == 3)
check("a series merely carrying on with a season from two months ago is not stored", bool(rows) and ("show", 203) not in rows)

print("2. the page: newest first, nothing this server has")
alls = R.get("all") or []
dates = [t["release_date"] for t in alls]
check("newest first", bool(dates) and dates == sorted(dates, reverse=True))
ids = {(t["media"], t["tmdb_id"]) for t in alls}
check("a film this server owns is left out", bool(ids) and ("movie", 104) not in ids)
check("a series numbered like an owned film is still shown — TMDB numbers them apart", ("show", 104) in ids)
check("an owned series appears for a new season it does not have", ("show", 204) in ids)
check("an owned series that already has the new season is left out", bool(ids) and ("show", 205) not in ids)
check("films not owned are shown", {("movie", 101), ("movie", 106)} <= ids)
check("Movies shows films only, Series shows series only",
      bool(R.get("movies")) and all(t["media"] == "movie" for t in R["movies"])
      and bool(R.get("shows")) and all(t["media"] == "show" for t in R["shows"]))
lab = {(t["media"], t["tmdb_id"]): t["label"] for t in alls}
check("the line under a card says why it is there",
      lab.get(("show", 201), "").startswith("New series") and lab.get(("show", 204), "").startswith("Season 3")
      and lab.get(("movie", 101), "").startswith("Out "))
card = next((t for t in alls if t["tmdb_id"] == 101), {})
check("a card opens the title's Out Now page and carries TMDB's poster through LENTA's image store",
      card.get("href") == "#/outnow/movie/101" and str(card.get("poster") or "").startswith("/api/img"))
check("a card carries ids, dates and pictures only — no overview on the list",
      card and "overview" not in card)
check("a language ticked off in Streaming services is left out", 101 in R.get("lang_off", []) and 105 not in R["lang_off"])
check("a film that lands in a library after the fetch disappears at once", 101 in R.get("after_add", []) and 106 not in R["after_add"])
check("…and its own page then says it is on the server", R.get("detail_owned") is True)
check("a row older than the month is never shown, even with no refresh to replace it",
      "stale_row" in R and 150 not in R["stale_row"])
check("a refresh whose series half fails keeps yesterday's series, and replaces the films",
      ("show", 201) in (tuple(x) for x in R.get("after_partial") or [])
      and ("movie", 150) in (tuple(x) for x in R.get("after_partial") or [])
      and ("movie", 101) not in (tuple(x) for x in R.get("after_partial") or []))

print("3. one title")
d = R.get("detail") or {}
check("the official trailer is chosen over an unofficial one and a teaser", d.get("trailer") == "trailer-official")
check("cast, director and runtime come with it",
      (d.get("cast") or [{}])[0].get("name") == "Ana Petrova" and d.get("directors") == ["Ivo Dan"] and d.get("runtime") == 118)
check("it links to the title on TMDB", d.get("tmdb_url") == "https://www.themoviedb.org/movie/101")
check(f"asked twice, TMDB is asked only the first time (kept for six hours: {R.get('detail_calls')})",
      (R.get("detail_calls") or [0])[0] >= 1 and (R.get("detail_calls") or [0, 1])[1] == 0)
check("a title not on the list is not looked up", "detail_unlisted" in R and R["detail_unlisted"] is None and R.get("detail_unlisted_show") is None)
off = R.get("detail_offline") or {}
check("with TMDB away the page still has what the list stored", off.get("title") == "Glass Harbour" and off.get("details") is False)
check("an assistant key reads the list with the watch scope, and only with it (1.27.1)",
      R.get("key_allowed") == [True, False, False, False])
check("one title's details only with the titles scope", R.get("key_detail") == [False, True, False, False])


# ======================================================================== 7 (1.28.0): what a library tile has
# Vlad, 30 Nov 2026: hover preview with the trailer, edit metadata, "same options all other tiles have …
# no difference", and "add genre, years and all the filter possibilities". His choices: the same
# components, My list and Watched that carry over, edits that survive and carry over.
INPROC2 = r'''
import json, os, sys, time
sys.path.insert(0, os.path.join(sys.argv[1], "server"))
out = {}
try:
    from lenta import db as dbm, outnow, metadata
    from lenta.metadata import TMDBError
    getattr(outnow, "carry_over")
    getattr(outnow, "set_mark")
except Exception as e:                                          # missing on 1.27.1
    print(json.dumps({"import_error": repr(e)})); sys.exit(0)
outnow.allowed = (lambda countries: True) if hasattr(outnow, 'allowed') else None   # 1.32.1: these fakes predate the country limit; it has its own test (test_outnow_countries)
dbm.init_db()
import datetime
A = lambda n: (datetime.date.today() - datetime.timedelta(days=n)).isoformat()

MOVIES = [
    {"id": 101, "title": "Glass Harbour", "release_date": A(3), "poster_path": "/a.jpg", "popularity": 90, "genre_ids": [28], "original_language": "en"},
    {"id": 106, "title": "Copper Tide", "release_date": A(1), "poster_path": "/f.jpg", "popularity": 40, "genre_ids": [18], "original_language": "en"},
    {"id": 107, "title": "Amber Field", "release_date": A(8), "poster_path": "/g.jpg", "popularity": 70, "genre_ids": [18, 28], "original_language": "en"},
]
SHOWS = {201: ({"id": 201, "name": "Lantern Bay", "poster_path": "/s1.jpg", "popularity": 90, "original_language": "en",
                "first_air_date": "2019-03-01", "genre_ids": [18]},
               {"first_air_date": "2019-03-01", "number_of_seasons": 3, "seasons": [{"season_number": 3, "air_date": A(6)}]})}


class Fake:
    enabled = True

    def _get(self, path, **p):
        if path.startswith("/genre/"):
            return {"genres": [{"id": 28, "name": "Action"}, {"id": 18, "name": "Drama"}]}
        if path == "/discover/movie":
            return {"results": MOVIES if p.get("page") == 1 else [], "total_pages": 1}
        if path == "/discover/tv":
            return {"results": [v[0] for v in SHOWS.values()], "total_pages": 1}
        if path.startswith("/tv/"):
            return SHOWS[int(path.split("/")[2])][1]
        if path.startswith("/movie/"):
            tid = int(path.split("/")[2])
            m = next((m for m in MOVIES if m["id"] == tid), {"id": tid, "title": "Kept Title", "release_date": A(3)})
            return {**m, "genres": [{"name": "Action"}], "vote_average": 7.0}
        raise TMDBError("Not found on TMDB")


with dbm.db() as con:
    con.execute("INSERT INTO libraries (id, name, kind, paths) VALUES (1, 'F', 'movies', '[]')")
    con.execute("INSERT INTO users (id, username, password_hash, is_admin) VALUES (10, 'a', 'x', 1), (11, 'b', 'x', 0)")
outnow.refresh(force=True, tmdb=Fake())
out["series_year"] = next((t["year"] for t in outnow.titles("show")["titles"] if t["tmdb_id"] == 201), None)

# filters and the menus' choices
g = outnow.titles("any", 10, genre="Action")
out["genre_action"] = sorted(t["tmdb_id"] for t in g["titles"])
out["genres_menu"] = [x["name"] for x in g["genres"]]
out["years_menu"] = g["years"]
out["year_2019"] = [t["tmdb_id"] for t in outnow.titles("any", 10, year=2019)["titles"]]
out["sort_title"] = [t["title"] for t in outnow.titles("movie", 10, sort="title")["titles"]]
out["sort_pop"] = [t["tmdb_id"] for t in outnow.titles("movie", 10, sort="popularity")["titles"]]

# My list and Watched are per person
outnow.set_mark(10, "movie", 101, "watchlist", True)
outnow.set_mark(10, "movie", 101, "watched", True)
t10 = {t["tmdb_id"]: t for t in outnow.titles("movie", 10)["titles"]}
t11 = {t["tmdb_id"]: t for t in outnow.titles("movie", 11)["titles"]}
out["marks_mine"] = [t10[101]["in_watchlist"], t10[101]["watched"]]
out["marks_other"] = [t11[101]["in_watchlist"], t11[101]["watched"]]
out["status_mylist"] = [t["tmdb_id"] for t in outnow.titles("movie", 10, status="mylist")["titles"]]
out["status_watched"] = [t["tmdb_id"] for t in outnow.titles("movie", 10, status="watched")["titles"]]
out["status_unwatched"] = sorted(t["tmdb_id"] for t in outnow.titles("movie", 10, status="unwatched")["titles"])

# an edit: only locked fields are kept, and they survive the daily refresh
e = outnow.edit_of("movie", 107)
e["vals"], e["locked"] = {"title": "My Own Name"}, ["title"]
e["art"] = {"poster": "local:mine.jpg"}
e["locked"].append("poster")
outnow.save_edit("movie", 107, e)
out["edited_title"] = next(t["title"] for t in outnow.titles("movie", 10)["titles"] if t["tmdb_id"] == 107)
out["edited_poster"] = next(t["poster"] for t in outnow.titles("movie", 10)["titles"] if t["tmdb_id"] == 107)

# tomorrow's list no longer carries 101 or 107: kept, because one is wished for and one edited
MOVIES[:] = [m for m in MOVIES if m["id"] == 106]
outnow.refresh(force=True, tmdb=Fake())
with dbm.db() as con:
    out["kept_rows"] = sorted(r[0] for r in con.execute("SELECT tmdb_id FROM outnow_titles WHERE kind = 'movie'"))
out["edited_after_refresh"] = (outnow.detail("movie", 107, 10, any_age=True) or {}).get("title")
# a month later: off the page, still on My list
with dbm.db() as con:
    con.execute("UPDATE outnow_titles SET release_date = ? WHERE tmdb_id = 101", (A(45),))
out["off_page"] = 101 not in [t["tmdb_id"] for t in outnow.titles("movie", 10)["titles"]]
out["wishes"] = [w["tmdb_id"] for w in outnow.wishes(10)]
out["wishes_other"] = [w["tmdb_id"] for w in outnow.wishes(11)]

# the day it arrives: a library film matched to TMDB 101 takes My list, Watched — and 107's edit
with dbm.db() as con:
    con.execute("INSERT INTO items (id, library_id, kind, key, title, tmdb_id, extra) VALUES (50, 1, 'movie', 'm50', 'glass harbour', 101, '{}')")
    con.execute("INSERT INTO items (id, library_id, kind, key, title, extra) VALUES (51, 1, 'movie', 'm51', 'amber field', '{}')")


class Match:
    enabled = True

    def movie(self, tid):
        return {"tmdb_id": tid, "title": "Amber Field", "original_title": "Amber Field", "year": 2026,
                "release_date": A(8), "overview": "TMDB text", "tagline": "", "genres": ["Drama"], "rating": 6.5,
                "certification": "", "runtime": 100, "poster": "tmdb:/g.jpg", "backdrop": None, "logo": None,
                "extra": {"cast": [], "directors": [], "writers": [], "studios": [], "trailer": None}}


out["carried_101"] = outnow.carry_over(50)
ok = metadata.match_item(51, tmdb=Match(), tmdb_id=107)     # the real match path calls carry_over itself
with dbm.db() as con:
    out["watchlist_50"] = con.execute("SELECT COUNT(*) FROM watchlist WHERE user_id = 10 AND item_id = 50").fetchone()[0]
    out["watched_50"] = con.execute("SELECT completed FROM watch_state WHERE user_id = 10 AND item_id = 50").fetchone()
    out["watched_50"] = out["watched_50"][0] if out["watched_50"] else None
    it = con.execute("SELECT title, poster, extra FROM items WHERE id = 51").fetchone()
    out["match_ok"] = ok
    out["item51"] = [it["title"], it["poster"], sorted(json.loads(it["extra"] or "{}").get("locked_fields") or [])]
    out["left_marks"] = con.execute("SELECT COUNT(*) FROM outnow_marks WHERE tmdb_id IN (101, 107)").fetchone()[0]
    out["left_edits"] = con.execute("SELECT COUNT(*) FROM outnow_edits WHERE tmdb_id IN (101, 107)").fetchone()[0]
out["wishes_after"] = [w["tmdb_id"] for w in outnow.wishes(10)]
print(json.dumps(out, default=str))
'''

print("7. edits, My list, Watched, filters and arrival (1.28.0)")
proc2 = subprocess.run([sys.executable, "-I", "-c", INPROC2, str(ROOT)], capture_output=True, text=True,
                       env={**os.environ, "LENTA_DATA_DIR": tempfile.mkdtemp()}, timeout=120)
try:
    Q = json.loads(proc2.stdout.strip().splitlines()[-1])
except Exception:                                               # noqa: BLE001
    Q = {"import_error": (proc2.stderr or proc2.stdout)[-600:]}
check(f"the 1.28.0 machinery exists{'' if 'import_error' not in Q else ': ' + Q['import_error'][:160]}",
      "import_error" not in Q)
check("a series carries its own first year, as a library series does", Q.get("series_year") == 2019)
check("genre narrows the list, and the menu offers every genre of the month",
      Q.get("genre_action") == [101, 107] and set(Q.get("genres_menu") or []) == {"Action", "Drama"})
check("year narrows the list, and the menu offers every year of the month",
      Q.get("year_2019") == [201] and Q.get("years_menu") == [2026, 2019])
check("sort by title and by most watched", Q.get("sort_title") == ["Amber Field", "Copper Tide", "Glass Harbour"]
      and Q.get("sort_pop") == [101, 107, 106])
check("My list and Watched are this person's, not the house's",
      Q.get("marks_mine") == [True, True] and Q.get("marks_other") == [False, False])
check("watch status narrows: On My list, Watched, Unwatched", Q.get("status_mylist") == [101]
      and Q.get("status_watched") == [101] and Q.get("status_unwatched") == [106, 107])
check("an edited title and a chosen poster show on the card", Q.get("edited_title") == "My Own Name"
      and Q.get("edited_poster") == "/api/img/local/mine.jpg")
check("titles on someone's My list, or edited, are kept when the daily list drops them",
      Q.get("kept_rows") == [101, 106, 107])
check("an edit survives the daily refresh", Q.get("edited_after_refresh") == "My Own Name")
check("a month on, a wished-for title leaves the page and stays on My list — that person's only",
      Q.get("off_page") is True and Q.get("wishes") == [101] and Q.get("wishes_other") == [])
check("on arrival, My list and Watched become the library title's",
      Q.get("watchlist_50") == 1 and Q.get("watched_50") == 1)
check("on arrival through the real match, the edits become the library title's, locked",
      Q.get("match_ok") is True and Q.get("item51") == ["My Own Name", "local:mine.jpg", ["poster", "title"]])
check("…and the Out Now records are gone, and My list no longer lists it twice",
      Q.get("left_marks") == 0 and Q.get("left_edits") == 0 and Q.get("wishes_after") == [])


# ======================================================================== 4–5: the running server
def http(method, path, body=None, opener=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"Content-Type": "application/json"})
    try:
        with (opener or urllib.request.build_opener()).open(req, timeout=30) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except ValueError:
            return e.code, {}
    except Exception:                                           # noqa: BLE001
        return 0, {}


if BASE.endswith(":8597"):
    run_env = {k: v for k, v in os.environ.items() if k != "LENTA_DATA_DIR"}
    subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL, env=run_env)

op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
signed = http("POST", "/api/auth/login", {"username": "admin", "password": "secret123"}, opener=op)[0] == 200
admin = lambda m, p, b=None: http(m, p, b, opener=op)          # noqa: E731

print("4. who can read it")
check("signed out: refused", http("GET", "/api/outnow")[0] == 401)
check("signed in: answered", signed and admin("GET", "/api/outnow")[0] == 200)
check("a kind it does not know is refused", admin("GET", "/api/outnow?kind=photos")[0] == 400)
check("a title not on the list answers 404", admin("GET", "/api/outnow/movie/987654321")[0] == 404)

# Seed the shared fixture with a month of releases, and make one of them owned by giving a fixture film
# its TMDB number for the duration. Both are put back at the end.
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
have_table = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name = 'outnow_titles'").fetchone())
SEED = [("movie", 910001, "Glass Harbour", 2, "premiere", None), ("movie", 910002, "Copper Tide", 5, "premiere", None),
        ("show", 910003, "Lantern Bay", 7, "premiere", 1), ("show", 910004, "North Ledger", 11, "season", 3),
        ("movie", 910005, "Owned Here", 9, "premiere", None)]
con.execute("UPDATE items SET tmdb_id = NULL WHERE tmdb_id = 910005")       # left by an interrupted run
con.commit()
owned_item = con.execute("SELECT id, tmdb_id FROM items WHERE kind = 'movie' ORDER BY id LIMIT 1").fetchone()
if have_table:
    now = time.time()
    con.executemany("INSERT OR REPLACE INTO outnow_titles (kind, tmdb_id, title, original_title, year, release_date,"
                    " reason, season, poster, backdrop, overview, rating, votes, popularity, language, genres, fetched_at)"
                    " VALUES (?, ?, ?, '', ?, ?, ?, ?, '/p.jpg', '/b.jpg', 'An overview.', 7.1, 10, 1, 'en', ?, ?)",
                    [(k, i, t, int(ago(n)[:4]), ago(n), why, s, '["Action"]' if i == 910001 else '["Drama"]', now)
                     for k, i, t, n, why, s in SEED])
    con.execute("UPDATE items SET tmdb_id = 910005 WHERE id = ?", (owned_item["id"],))
    try:                                                           # 1.32.1: a stored title needs a country now
        con.execute("UPDATE outnow_titles SET countries = '[\"US\"]' WHERE countries IS NULL")
    except sqlite3.OperationalError:                                # no such column before 1.32.0
        pass
    con.commit()
code, page = admin("GET", "/api/outnow")
got = [t["tmdb_id"] for t in page.get("titles") or []]
check("the running server lists the month, newest first, without the owned film",
      code == 200 and got[:4] == [910001, 910002, 910003, 910004] and 910005 not in got)

print("5. on every client")
FORMS = [
    ("desktop browser", "", {"viewport": {"width": 1440, "height": 900}}, None),
    ("desktop, HBO top bar", "", {"viewport": {"width": 1440, "height": 900}}, "hbo"),
    ("phone, phone layout", "", {"viewport": {"width": 412, "height": 915}, "is_mobile": True, "has_touch": True}, "netflix"),
    ("television, 2023+", "?tv=1", {"viewport": {"width": 1920, "height": 1080}}, None),
    ("television, 2019–2022 build", "?tv=1&legacy=2", {"viewport": {"width": 1920, "height": 1080}}, None),
    ("television, 2017–2018 build", "?tv=1&legacy=1", {"viewport": {"width": 1920, "height": 1080}}, None),
]


async def client(pw, label, query, opts, theme):
    b = await pw.chromium.launch()
    ctx = await b.new_context(**opts)
    pg = await ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    was = None
    try:
        await pg.goto(BASE + "/" + query, wait_until="load")
        await pg.wait_for_timeout(500)
        await pg.click('[data-user="admin"]')
        if await pg.query_selector("#lp"):
            await pg.fill("#lp", "secret123")
            await pg.click("#login button.primary")
        await pg.wait_for_selector(".card", timeout=45000)
        if theme:
            was = await pg.evaluate("async () => (await (await fetch('/api/me/prefs')).json()).theme || ''")
            await pg.evaluate("""async (t) => { await fetch('/api/me/prefs', { method: 'PUT',
                headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ theme: t }) }); }""", theme)
            await pg.reload(wait_until="load")
            await pg.wait_for_selector(".card", timeout=45000)
        # the way in: a visible link or chip that says Out Now
        if label.startswith("phone"):
            way = await pg.query_selector('.mh-chips a[href="#/outnow"]')
        else:
            way = await pg.query_selector('#rail a[href="#/outnow"]')
        seen = bool(way) and await way.is_visible()
        check(f"{label}: Out Now is in the menu and visible", seen)
        if label == "desktop, HBO top bar" and way:
            box = await way.bounding_box()
            mine = await (await pg.query_selector('#rail a[href="#/mylist"]')).bounding_box()
            check(f"{label}: it sits in the bar, right after My list",
                  bool(box and mine) and abs(box["y"] - mine["y"]) < 4 and box["x"] > mine["x"])
        if seen:
            await way.click()
        else:
            await pg.evaluate("location.hash = '#/outnow'")
        await pg.wait_for_selector(".outnow-page", timeout=15000)
        await pg.wait_for_timeout(700)
        cards = await pg.query_selector_all("#outnow-grid .card")
        sizes = [await c.bounding_box() for c in cards]
        check(f"{label}: the page shows the month's titles ({len(cards)} cards)", len(cards) == 4)
        check(f"{label}: every card has a size (nothing collapsed)",
              bool(sizes) and all(s and s["width"] > 40 and s["height"] > 40 for s in sizes))
        cls = await pg.evaluate("document.querySelector('#outnow-grid .card')?.className || ''")
        # 1.31.1 (Vlad, 2 Dec: "only for out now … poster style instead of background style"): Out Now draws
        # poster tiles even with the artwork setting on wide, while a library page with that setting stays wide.
        PUT = """async (v) => { await fetch('/api/me/prefs', { method: 'PUT', headers: { 'Content-Type': 'application/json' },
                 body: JSON.stringify({ card_style: v }) }); }"""
        before = await pg.evaluate("fetch('/api/me/prefs').then(r => r.json()).then(p => p.prefs.card_style)")
        try:
            await pg.evaluate(PUT, "wide")
            await pg.reload(wait_until="load")
            await pg.wait_for_selector("#outnow-grid .card", timeout=20000)
            await pg.wait_for_timeout(500)
            cls = await pg.evaluate("document.querySelector('#outnow-grid .card')?.className || ''")
            check(f"{label}: with artwork set to wide, Out Now still shows poster cards ({cls.split(' outnow')[0]})",
                  cls.startswith("card poster") and await pg.evaluate("document.querySelector('#outnow-grid').classList.contains('poster')"))
            ratio = await pg.evaluate("(() => { const f = document.querySelector('#outnow-grid .card .frame').getBoundingClientRect(); return f.height / f.width; })()")
            check(f"{label}: …standing upright, as a poster is (height/width {ratio:.2f})", ratio > 1.3)
            if "phone" not in label:                         # the phone layout is posters everywhere anyway
                await pg.evaluate("location.hash = '#/library/1'")
                await pg.wait_for_selector(".card", timeout=15000)
                await pg.wait_for_timeout(600)
                check(f"{label}: a library page keeps the wide pictures the setting asks for",
                      await pg.evaluate("!!document.querySelector('.grid.landscape .card.landscape')"))
        finally:
            await pg.evaluate(PUT, before or "poster")
            await pg.reload(wait_until="load")
            await pg.evaluate("location.hash = '#/outnow'")
            await pg.wait_for_selector(".outnow-page", timeout=20000)
        check(f"{label}: TMDB's notice, in their words", NOTICE in (await pg.inner_text(".outnow-page")))
        # Series only
        await pg.evaluate("location.hash = '#/outnow?kind=show'")
        await pg.wait_for_function("document.querySelectorAll('#outnow-grid .card').length === 2", timeout=10000)
        check(f"{label}: Series shows the two series", True)
        # a title's page
        await pg.evaluate("location.hash = '#/outnow/movie/910001'")
        await pg.wait_for_selector(".outnow-detail .d-title", timeout=15000)
        title = (await pg.text_content(".outnow-detail .d-title") or "").strip()
        tm = await pg.get_attribute('.outnow-detail a[href^="https://www.themoviedb.org/"]', "href")
        check(f"{label}: a title opens its own page with a link to TMDB",
              title == "Glass Harbour" and tm == "https://www.themoviedb.org/movie/910001")
        check(f"{label}: no script errors{'' if not errors else ': ' + errors[0][:120]}", not errors)
    except Exception as e:                                      # noqa: BLE001 — a red check, not a traceback
        check(f"{label}: ran through ({type(e).__name__}: {str(e)[:120]})", False)
    finally:
        if was is not None:
            await pg.evaluate("""async (t) => { await fetch('/api/me/prefs', { method: 'PUT',
                headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ theme: t }) }); }""", was)
        await b.close()


async def run():
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        for f in FORMS:
            await client(pw, *f)

# ---- 8 (1.28.0): the editor's endpoints, and the page as a person uses it
def section8_http():
    print("8. the editor, My list and the toolbar, on the running server")
    B = "/api/admin/outnow/movie/910001"
    cm, md = admin("GET", f"{B}/metadata")
    check(f"the editor reads an Out Now title in the editor's own shape ({cm})",
          cm == 200 and md.get("values", {}).get("title") == "Glass Harbour" and "overview" in (md.get("fields") or [])
          and md.get("id") == "movie-910001" and md.get("outnow") is True)
    cp, _ = admin("PUT", f"{B}/metadata", {"values": {**md.get("values", {}), "title": "Edited Harbour"}, "locked": ["title"]})
    _, pg1 = admin("GET", "/api/outnow")
    check(f"saving it changes the title on the list ({cp})", cp == 200 and any(
        t.get("title") == "Edited Harbour" for t in pg1.get("titles") or []))
    ca, _ = admin("POST", f"{B}/artwork", {"type": "poster", "ref": "tmdb:/chosen.jpg"})
    _, md2 = admin("GET", f"{B}/metadata")
    check(f"choosing a poster locks it, as for a library title ({ca})", ca == 200 and "poster" in (md2.get("locked") or []))
    cr, _ = admin("POST", f"{B}/refresh-metadata")
    check(f"Refresh Metadata answers (no TMDB key here, so it says so: {cr})", cr == 400)
    check("an unknown title is 404 to the editor", admin("GET", "/api/admin/outnow/movie/987654321/metadata")[0] == 404)
    gop = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    http("POST", "/api/auth/login", {"username": "guest", "password": "secret123"}, opener=gop)
    check("a viewer cannot reach the editor", http("GET", f"{B}/metadata", opener=gop)[0] == 403)
    cw, _ = admin("POST", "/api/outnow/movie/910002/watchlist", {"on": True})
    _, wl = admin("GET", "/api/outnow/wishes")
    check(f"My list from Out Now ({cw})", cw == 200 and [t["tmdb_id"] for t in wl.get("titles") or []] == [910002])
    check("…and it is this person's: the viewer's list is empty",
          [t["tmdb_id"] for t in http("GET", "/api/outnow/wishes", opener=gop)[1].get("titles") or []] == [])
    _, pv = admin("GET", "/api/outnow/movie/910002/preview")
    check("the preview says it is on My list, and has nothing to play",
          pv.get("in_watchlist") is True and pv.get("play") is None and pv.get("outnow", {}).get("tmdb_id") == 910002)


async def as_person(pw):
    b = await pw.chromium.launch()
    ctx = await b.new_context(viewport={"width": 1440, "height": 900})
    pg = await ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        await pg.goto(BASE + "/", wait_until="load")
        await pg.wait_for_timeout(500)
        await pg.click('[data-user="admin"]')
        if await pg.query_selector("#lp"):
            await pg.fill("#lp", "secret123")
            await pg.click("#login button.primary")
        await pg.wait_for_selector(".card", timeout=45000)
        await pg.evaluate("""async () => { await fetch('/api/me/prefs', { method: 'PUT', headers: { 'Content-Type':
            'application/json' }, body: JSON.stringify({ theme: '', hover_trailer: 'muted' }) }); }""")
        await pg.goto(BASE + "/#/outnow", wait_until="load")
        await pg.wait_for_selector("#outnow-grid .card", timeout=20000)
        tools = await pg.evaluate("['#on-genre', '#on-year', '#on-status', '#on-sort', '#zoom'].map(s => !!document.querySelector(s))")
        check(f"the toolbar has genre, year, watch status, sort and the size slider ({tools})", all(tools))
        await pg.select_option("#on-genre", "Action")
        await pg.wait_for_function("location.hash.includes('genre=Action')", timeout=8000)
        await pg.wait_for_timeout(700)
        n = await pg.evaluate("document.querySelectorAll('#outnow-grid .card').length")
        check(f"choosing a genre narrows the grid ({n} card)", n == 1)
        await pg.goto(BASE + "/#/outnow?status=mylist", wait_until="load")
        await pg.wait_for_timeout(1200)
        ids = await pg.evaluate("[...document.querySelectorAll('#outnow-grid .card')].map(c => c.dataset.id)")
        check(f"On My list shows what is on it ({ids})", ids == ["movie-910002"])
        await pg.goto(BASE + "/#/outnow", wait_until="load")
        await pg.wait_for_selector("#outnow-grid .card", timeout=20000)
        await pg.wait_for_timeout(800)
        first = await pg.query_selector('#outnow-grid .card[data-id="movie-910001"]')
        await first.hover()
        await pg.mouse.move(*(lambda bb: (bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2))(await first.bounding_box()))
        try:
            await pg.wait_for_selector(".hovercard.in", timeout=6000)
            name = (await pg.text_content(".hovercard .hc-name") or "").strip()
            has_list = bool(await pg.query_selector('.hovercard [data-hc="list"]'))
            has_play = bool(await pg.query_selector(".hovercard .hc-btn.play"))
            check(f"pointing at a tile opens LENTA's preview, with My list and Watched and no Play ({name})",
                  name == "Edited Harbour" and has_list and not has_play)
            await pg.click('.hovercard [data-hc="list"]')
            await pg.wait_for_timeout(600)
            check("its My list button puts the title on My list",
                  910001 in [t["tmdb_id"] for t in admin("GET", "/api/outnow/wishes")[1].get("titles") or []])
            await pg.click('.hovercard [data-hc="more"]')
            opts = await pg.evaluate("[...document.querySelectorAll('.hovercard .hc-options button')].map(b => b.textContent.trim())")
            check(f"its ⌄ menu is a library tile's: More info, watched, Edit, Refresh, Fix match ({opts})",
                  any("More info" in o for o in opts) and any("Edit metadata" in o for o in opts)
                  and any("Fix match" in o for o in opts) and any("Refresh" in o for o in opts))
        except Exception as e:                                  # noqa: BLE001
            check(f"pointing at a tile opens LENTA's preview ({type(e).__name__})", False)
        await pg.mouse.move(5, 5)
        await pg.wait_for_timeout(500)
        await pg.goto(BASE + "/#/outnow", wait_until="load")
        await pg.wait_for_selector("#outnow-grid .card", timeout=20000)
        pencil = await pg.query_selector('#outnow-grid .card[data-id="movie-910003"] [data-card-edit]')
        check("an administrator sees the same pencil and ⋮ on the tile", bool(pencil)
              and bool(await pg.query_selector('#outnow-grid .card[data-id="movie-910003"] [data-card-menu]'))
              or bool(await pg.query_selector('#outnow-grid .card [data-card-edit="show-910003"]')))
        p2 = await pg.query_selector('#outnow-grid [data-card-edit="movie-910001"]')
        if p2:
            await pg.evaluate("document.querySelector('#outnow-grid [data-card-edit=\"movie-910001\"]').click()")
            try:
                await pg.wait_for_selector(".editor", timeout=8000)
                val = await pg.evaluate("(document.querySelector('.editor [data-f=\"title\"]') || {}).value")
                check(f"the pencil opens LENTA's metadata editor on it ({val})", val == "Edited Harbour")
            except Exception as e:                              # noqa: BLE001
                check(f"the pencil opens LENTA's metadata editor ({type(e).__name__})", False)
            await pg.keyboard.press("Escape")
        else:
            check("the pencil opens LENTA's metadata editor (no pencil)", False)
        await pg.goto(BASE + "/#/outnow/movie/910001", wait_until="load")
        await pg.wait_for_selector(".outnow-detail .d-title", timeout=15000)
        btns = await pg.evaluate("['#list-btn', '#watched-btn', '#more-btn'].map(s => !!document.querySelector(s))")
        check(f"the title page has My list, Watched and ⋮ ({btns})", all(btns))
        await pg.click("#more-btn")
        await pg.wait_for_timeout(300)
        menu = await pg.evaluate("[...document.querySelectorAll('.menu button, .menu [role=menuitem], .menu a')].map(b => b.textContent.trim())")
        check(f"…whose ⋮ offers the editor, Refresh Metadata and Fix match ({menu})",
              any("Edit metadata" in m for m in menu) and any("Fix match" in m for m in menu))
        await pg.keyboard.press("Escape")
        await pg.goto(BASE + "/#/mylist", wait_until="load")
        await pg.wait_for_timeout(1500)
        wish = await pg.evaluate("[...document.querySelectorAll('#ml-grid .card[data-kind=outnow]')].map(c => c.textContent)")
        check(f"My list shows the Out Now titles, marked not on the server yet ({len(wish)})",
              len(wish) == 2 and all("Not on the server yet" in w for w in wish))
        check(f"no script errors{'' if not errors else ': ' + errors[0][:120]}", not errors)
    except Exception as e:                                      # noqa: BLE001
        check(f"the person's walk ran through ({type(e).__name__}: {str(e)[:120]})", False)
    finally:
        await b.close()


# ---- 6. Jarvis (1.27.1): a key reads it by its scopes, and a device can be told to open it
print("6. an assistant key")
made = []


def key_for(scopes):
    code, k = admin("POST", "/api/admin/assistant-keys", {"name": "out now test", "scopes": scopes})
    if k.get("id"):
        made.append(k["id"])
    return k.get("key")


def as_key(key, method, path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"Content-Type": "application/json",
                                                         "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except ValueError:
            return e.code, {}
    except Exception:                                           # noqa: BLE001
        return 0, {}


WATCH, TITLES = (key_for(["watch"]), key_for(["watch", "titles"])) if signed else (None, None)
check("a watch key and a titles key are made", bool(WATCH and TITLES))
TITLE_WORDS = {"title", "year", "label", "rating", "poster", "backdrop", "page", "overview"}
cw, lw = as_key(WATCH, "GET", "/api/outnow")
ct, lt = as_key(TITLES, "GET", "/api/outnow")
wl, tl = lw.get("titles") or [], lt.get("titles") or []
check(f"a watch key reads the list ({cw}, {len(wl)} titles, count {lw.get('count')})",
      cw == 200 and len(wl) == 4 and lw.get("count") == 4)
check("…as ids, dates and reasons — no title, year, rating or picture",
      bool(wl) and all(set(t) == {"media", "tmdb_id", "release_date", "reason", "season", "when", "rank"} for t in wl))
check("…and no title of the list appears anywhere in that answer",
      not any(n in json.dumps(lw) for n in ("Glass Harbour", "Copper Tide", "Lantern Bay", "North Ledger")))
check(f"a titles key gets the titles and the page to open ({ct})",
      ct == 200 and [t.get("title") for t in tl[:2]] == ["Glass Harbour", "Copper Tide"]
      and tl[0].get("page") == "#/outnow/movie/910001")
check("the owned film is left out for a key too", 910005 not in [t["tmdb_id"] for t in tl])
_, lsh = as_key(WATCH, "GET", "/api/outnow?kind=show")
check("kind=show gives the two series", sorted(t["tmdb_id"] for t in lsh.get("titles") or []) == [910003, 910004])
_, l3 = as_key(WATCH, "GET", "/api/outnow?days=3")
check(f"days=3 gives only what came out in the last three days ({[t['tmdb_id'] for t in l3.get('titles') or []]})",
      [t["tmdb_id"] for t in l3.get("titles") or []] == [910001] and l3.get("days") == 3)
check("days outside 1–30 is refused", as_key(WATCH, "GET", "/api/outnow?days=31")[0] == 400
      and as_key(WATCH, "GET", "/api/outnow?days=0")[0] == 400)
cd_w, _ = as_key(WATCH, "GET", "/api/outnow/movie/910001")
cd_t, dt = as_key(TITLES, "GET", "/api/outnow/movie/910001")
check(f"one title's details: refused to a watch key ({cd_w}), given to a titles key ({cd_t})",
      cd_w == 403 and cd_t == 200 and dt.get("title") == "Glass Harbour" and dt.get("overview") == "An overview.")
check("…without the page's own plumbing (href, the card kind)", "href" not in dt and dt.get("media") == "movie"
      and "kind" not in dt)
check("a title not on the list is 404 to a key too", as_key(TITLES, "GET", "/api/outnow/movie/987654321")[0] == 404)
_, cap_w = as_key(WATCH, "GET", "/api/capabilities")
_, cap_t = as_key(TITLES, "GET", "/api/capabilities")
fw, ft = (cap_w or {}).get("features", {}), (cap_t or {}).get("features", {})
check(f"capabilities say out_now, and whether titles come with it ({fw.get('out_now')})",
      (fw.get("out_now") or {}).get("version", 0) >= 1 and fw["out_now"]["titles"] is False
      and (ft.get("out_now") or {}).get("titles") is True and fw["out_now"]["days_max"] == 30)
check(f"web_links lists the two Out Now pages ({fw.get('web_links', {}).get('version')})",
      "kind" in (fw.get("web_links", {}).get("outnow") or []) and fw.get("web_links", {}).get("outnow_title") == []
      and fw["web_links"]["version"] >= 3)
try:
    import jsonschema
    contract = json.loads((ROOT / "server/lenta/contract/assistant.json").read_text())
    eps = {e["id"]: e for e in contract.get("endpoints", [])}
    bad = []
    for eid, body in (("outnow", lw), ("outnow", lt), ("outnow", lsh), ("outnow_title", dt)):
        try:
            jsonschema.validate(body, {**eps[eid]["response"], "$defs": contract["$defs"]})
        except Exception as e:                                  # noqa: BLE001
            bad.append(f"{eid}: {str(e)[:100]}")
    check(f"every answer matches the contract{(' — ' + bad[0]) if bad else ''}", not bad)
    check("the contract describes both pages", {"outnow", "outnow_title"} <= set(contract.get("web_links", {})))
except ImportError:
    print("  skip  jsonschema is not installed")

# opening it on a device: the server checks the link before queuing it
DEV = "outnowcheck01"
admin("POST", "/api/players/beat", {"device_id": DEV, "name": "Out Now check", "state": "idle"})
for page, want in (("#/outnow", 200), ("#/outnow?kind=show", 200), ("#/outnow/movie/910001", 200),
                   ("#/outnow?kind=photos", 400), ("#/outnow?days=3", 400), ("#/outnow/movie/987654321", 404),
                   ("#/outnow/book/910001", 400)):
    code, _ = as_key(WATCH, "POST", f"/api/players/{DEV}/command", {"action": "open", "page": page})
    check(f"open {page} → {code} (want {want})", code == want)


async def on_device(pw, label, query, opts):
    b = await pw.chromium.launch()
    ctx = await b.new_context(**opts)
    pg = await ctx.new_page()
    try:
        await pg.goto(BASE + "/" + query, wait_until="load")
        await pg.wait_for_timeout(500)
        await pg.click('[data-user="admin"]')
        if await pg.query_selector("#lp"):
            await pg.fill("#lp", "secret123")
            await pg.click("#login button.primary")
        await pg.wait_for_selector(".card", timeout=45000)
        await pg.wait_for_function("!!localStorage.getItem('lenta.device')", timeout=20000)
        did = await pg.evaluate("localStorage.getItem('lenta.device')")
        for _ in range(20):
            if any(p.get("device_id") == did for p in as_key(WATCH, "GET", "/api/now-playing")[1].get("players") or []):
                break
            await asyncio.sleep(0.5)
        for page, sel in (("#/outnow?kind=show", "#outnow-grid .card"), ("#/outnow/show/910004", ".outnow-detail .d-title")):
            code, _ = as_key(WATCH, "POST", f"/api/players/{did}/command", {"action": "open", "page": page})
            try:
                await pg.wait_for_function(f"location.hash === {json.dumps(page)}", timeout=15000)
                await pg.wait_for_selector(sel, timeout=15000)
                n = await pg.evaluate("document.querySelectorAll('#outnow-grid .card').length")
                ok = code == 200 and (n == 2 if "kind" in page else True)
            except Exception:                                   # noqa: BLE001
                ok = False
            check(f"{label}: Jarvis opens {page} on it and it shows", ok)
    except Exception as e:                                      # noqa: BLE001
        check(f"{label}: ran through ({type(e).__name__}: {str(e)[:100]})", False)
    finally:
        await b.close()


async def run_devices():
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        await on_device(pw, "desktop browser", "", {"viewport": {"width": 1440, "height": 900}})
        await on_device(pw, "television, 2017–2018 build", "?tv=1&legacy=1", {"viewport": {"width": 1920, "height": 1080}})

try:
    if signed and WATCH:
        asyncio.run(run_devices())
    if signed:
        asyncio.run(run())
    # last, because it edits and marks the seeded titles that the sections above read as they are
    if signed:
        section8_http()

        async def _person():
            from playwright.async_api import async_playwright
            async with async_playwright() as pw:
                await as_person(pw)
        asyncio.run(_person())
    else:
        check("the browser section ran (admin could not sign in)", False)
finally:
    for kid in made:
        admin("DELETE", f"/api/admin/assistant-keys/{kid}")
    if have_table:
        con.execute("DELETE FROM outnow_titles WHERE tmdb_id IN (910001, 910002, 910003, 910004, 910005)")
        for t in ("outnow_edits", "outnow_marks"):
            try:
                con.execute(f"DELETE FROM {t} WHERE tmdb_id IN (910001, 910002, 910003, 910004, 910005)")
            except sqlite3.OperationalError:                    # 1.27.x has neither table
                pass
    if owned_item:
        # an interrupted earlier run may have left our own number behind; that is never the original
        back = owned_item["tmdb_id"] if owned_item["tmdb_id"] not in (910005,) else None
        con.execute("UPDATE items SET tmdb_id = ? WHERE id = ?", (back, owned_item["id"]))
    con.commit()

print(f"\n{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
