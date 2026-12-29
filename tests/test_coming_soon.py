"""Coming soon, genres and IMDb ids on Out Now (1.29.0).

Vlad, 30 Nov 2026: a switch inside Out Now for what is coming, **one year ahead** — "if I ask him to show
me the movies that are anticipated it must show me the best and highly anticipated movies, not just any
movie but the most anticipated" — and Jarvis kept inside the architecture. The same day the Jarvis lead
asked for each title's IMDb id and for asking by genre ("any new horror films this month?").

What this holds:
  1. the fetch (fake TMDB, no network): the coming year is asked for by earliest release from tomorrow
     to a year ahead, most popular first; series by premiere and by an episode due; a series counts
     for a premiere or the first new season inside the year, not for a season under way; each title
     gets its IMDb id once (a film by its external ids, a series in the same call), not every day;
     Out Now's month and the coming year replace only their own rows;
  2. the list: most anticipated first, with a rank per kind that a filter does not change; soonest
     first on request; genres one or more, any letter case; "Coming 14 Mar" under a film;
  3. the running server: when=soon for a person and for a key; rank and when for a watch key, genres
     and imdb_id only for a titles key; an unknown genre is a 400 that lists the known ones; limit and
     count; days on the coming year; capabilities out_now version 2 with the genre names; every key
     answer matches the contract; a device can be sent #/outnow?when=soon and not a made-up list;
  4. the page: the Out now | Coming soon switch, the year in anticipation order with each tile's
     place, the title page's "#1 most anticipated" and its IMDb link, and the month left alone.
Needs /tmp/claude-0/intro/uplive.sh for 3–4. It is an environment dependency, not part of the repo.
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
fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


TODAY = date.today()
ahead = lambda n: (TODAY + timedelta(days=n)).isoformat()      # noqa: E731
ago = lambda n: (TODAY - timedelta(days=n)).isoformat()        # noqa: E731

# ======================================================================== 1–2: in-process, fake TMDB
INPROC = r'''
import json, os, sys, sqlite3
sys.path.insert(0, os.path.join(sys.argv[1], "server"))
out = {}
import datetime
D = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
# an Out Now table as 1.28.1 made it, without the IMDb columns: the upgrade must add them
os.makedirs(os.environ["LENTA_DATA_DIR"], exist_ok=True)
old = sqlite3.connect(os.path.join(os.environ["LENTA_DATA_DIR"], "lenta.db"))
old.execute("CREATE TABLE outnow_titles (kind TEXT NOT NULL, tmdb_id INTEGER NOT NULL, title TEXT NOT NULL DEFAULT '',"
            " original_title TEXT NOT NULL DEFAULT '', year INTEGER, release_date TEXT NOT NULL DEFAULT '',"
            " reason TEXT NOT NULL DEFAULT 'premiere', season INTEGER, poster TEXT NOT NULL DEFAULT '',"
            " backdrop TEXT NOT NULL DEFAULT '', overview TEXT NOT NULL DEFAULT '', rating REAL,"
            " votes INTEGER NOT NULL DEFAULT 0, popularity REAL NOT NULL DEFAULT 0, language TEXT NOT NULL DEFAULT '',"
            " genres TEXT NOT NULL DEFAULT '[]', fetched_at REAL NOT NULL DEFAULT 0, PRIMARY KEY (kind, tmdb_id))")
old.commit(); old.close()
try:
    from lenta import db as dbm, outnow
    from lenta.metadata import TMDBError
    dbm.init_db()
    getattr(outnow, "SOON_DAYS")
    outnow.allowed = (lambda countries: True) if hasattr(outnow, 'allowed') else None   # 1.32.1: these fakes predate the country limit; it has its own test (test_outnow_countries)
except Exception as e:                                          # missing on 1.28.1
    print(json.dumps({"import_error": repr(e)})); sys.exit(0)
with dbm.db() as con:
    out["columns"] = sorted(r[1] for r in con.execute("PRAGMA table_info(outnow_titles)") if r[1].startswith("imdb"))

PAST = [{"id": 101, "title": "Glass Harbour", "release_date": D(-3), "poster_path": "/a.jpg", "popularity": 90, "genre_ids": [28], "original_language": "en"}]
SOON = [
    {"id": 301, "title": "Iron Meridian", "release_date": D(200), "poster_path": "/m1.jpg", "popularity": 50, "genre_ids": [28], "original_language": "en"},
    {"id": 302, "title": "Hollow Pines", "release_date": D(40), "poster_path": "/m2.jpg", "popularity": 300, "genre_ids": [27, 53], "original_language": "en"},
    {"id": 303, "title": "Quiet Orchard", "release_date": D(10), "poster_path": "/m3.jpg", "popularity": 120, "genre_ids": [18], "original_language": "en"},
    {"id": 304, "title": "Paper Comet", "release_date": D(90), "poster_path": None, "popularity": 999, "genre_ids": [18], "original_language": "en"},
    {"id": 305, "title": "Too Far Off", "release_date": D(400), "poster_path": "/m5.jpg", "popularity": 500, "genre_ids": [28], "original_language": "en"},
]
SHOWS = {   # discover row, then the full record
    401: ({"id": 401, "name": "Saltmarsh", "poster_path": "/t1.jpg", "popularity": 80, "original_language": "en", "genre_ids": [18]},
          {"first_air_date": D(30), "number_of_seasons": 1, "seasons": [{"season_number": 1, "air_date": D(30)}], "external_ids": {"imdb_id": "tt0401"}}),
    402: ({"id": 402, "name": "Ember Court", "poster_path": "/t2.jpg", "popularity": 200, "original_language": "en", "genre_ids": [18]},
          {"first_air_date": "2019-01-01", "number_of_seasons": 4, "seasons": [{"season_number": 3, "air_date": "2024-01-01"},
           {"season_number": 4, "air_date": D(60)}, {"season_number": 5, "air_date": D(300)}], "external_ids": {"imdb_id": "tt0402"}}),
    403: ({"id": 403, "name": "Midweek", "poster_path": "/t3.jpg", "popularity": 150, "original_language": "en", "genre_ids": [18]},
          {"first_air_date": "2020-01-01", "number_of_seasons": 6, "seasons": [{"season_number": 6, "air_date": D(-20)}],
           "next_episode_to_air": {"season_number": 6, "episode_number": 5, "air_date": D(3)}, "external_ids": {"imdb_id": None}}),
}


class Fake:
    enabled = True
    def __init__(self):
        self.calls = []
    def _get(self, path, **p):
        self.calls.append((path, p))
        if path.startswith("/genre/"):
            return {"genres": [{"id": 28, "name": "Action"}, {"id": 27, "name": "Horror"}, {"id": 53, "name": "Thriller"}, {"id": 18, "name": "Drama"}]}
        if path == "/discover/movie":
            future = p.get("primary_release_date.gte", "") > D(0)
            return {"results": (SOON if future else PAST) if p.get("page") == 1 else [], "total_pages": 1}
        if path == "/discover/tv":
            future = (p.get("air_date.gte") or p.get("first_air_date.gte") or "") > D(0)
            return {"results": [v[0] for v in SHOWS.values()] if future else [], "total_pages": 1}
        if path.startswith("/tv/"):
            return SHOWS[int(path.split("/")[2])][1]
        if path.startswith("/movie/") and path.endswith("/external_ids"):
            tid = int(path.split("/")[2])
            return {"imdb_id": None if tid == 303 else f"tt0{tid}"}
        if path.startswith("/movie/") and path.count("/") == 2:      # 1.32.0 reads a film's details: country + IMDb id
            tid = int(path.split("/")[2])
            return {"id": tid, "origin_country": ["US"], "external_ids": {"imdb_id": None if tid == 303 else f"tt0{tid}"}}
        raise TMDBError("Not found on TMDB")


f = Fake()
outnow.refresh(force=True, tmdb=f)
soon_movie = [p for path, p in f.calls if path == "/discover/movie" and p.get("primary_release_date.gte", "") > D(0)]
out["movie_params"] = soon_movie[0] if soon_movie else {}
out["tv_fields"] = sorted({k for path, p in f.calls if path == "/discover/tv" for k in p if k.endswith(".gte") and p[k] > D(0)})
out["tv_append"] = sorted({p.get("append_to_response") for path, p in f.calls if path.startswith("/tv/")}, key=str)
with dbm.db() as con:
    out["rows"] = [dict(r) for r in con.execute("SELECT kind, tmdb_id, reason, season, release_date, imdb_id FROM outnow_titles")]
s = outnow.titles("any", when="soon")
out["soon"] = s["titles"]
out["soon_sort"] = s.get("sort")
out["soon_days"] = s.get("days")
out["out"] = [t["tmdb_id"] for t in outnow.titles("any")["titles"]]
out["movie_ranked"] = [(t["tmdb_id"], t["rank"]) for t in outnow.titles("movie", when="soon")["titles"]]
out["horror"] = [(t["tmdb_id"], t["rank"]) for t in outnow.titles("movie", when="soon", genre=["hORROR"])["titles"]]
out["two_genres"] = sorted(t["tmdb_id"] for t in outnow.titles("movie", when="soon", genre=["Horror", "Action"])["titles"])
out["soonest"] = [t["tmdb_id"] for t in outnow.titles("movie", when="soon", sort="release")["titles"]]
out["detail"] = outnow.detail("movie", 302)
out["detail_show"] = outnow.detail("show", 402)
out["known"] = outnow.known_genres()

# the next day: ids already known are not asked for again
f2 = Fake()
outnow.refresh(force=True, tmdb=f2)
out["imdb_again"] = sorted(path for path, p in f2.calls if path.endswith("/external_ids"))
# a failed coming-soon fetch leaves Out Now's month alone, and the other way round
class Half(Fake):
    def __init__(self, fail):
        super().__init__(); self.fail = fail
    def _get(self, path, **p):
        if path == "/discover/movie" and ((p.get("primary_release_date.gte", "") > D(0)) == (self.fail == "soon")):
            raise TMDBError("away")
        return super()._get(path, **p)
SOON[:] = [x for x in SOON if x["id"] != 301]
PAST[:] = []
outnow.refresh(force=True, tmdb=Half("soon"))
with dbm.db() as con:
    out["after_out_only"] = sorted(r[0] for r in con.execute("SELECT tmdb_id FROM outnow_titles WHERE kind = 'movie'"))
outnow.refresh(force=True, tmdb=Half("out"))
with dbm.db() as con:
    out["after_soon_only"] = sorted(r[0] for r in con.execute("SELECT tmdb_id FROM outnow_titles WHERE kind = 'movie'"))
print(json.dumps(out, default=str))
'''

print("1. the fetch: the coming year, most anticipated first")
tmp = tempfile.mkdtemp()
proc = subprocess.run([sys.executable, "-I", "-c", INPROC, str(ROOT)], capture_output=True, text=True,
                      env={**os.environ, "LENTA_DATA_DIR": tmp}, timeout=120)
try:
    R = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:                                               # noqa: BLE001 — shown as a red check
    R = {"import_error": (proc.stderr or proc.stdout)[-600:]}
check(f"Coming soon exists on the server{'' if 'import_error' not in R else ': ' + R['import_error'][:160]}",
      "import_error" not in R)
check(f"an existing Out Now table gains the IMDb columns on upgrade ({R.get('columns')})",
      R.get("columns") == ["imdb_at", "imdb_id"])
mp = R.get("movie_params") or {}
check("films are asked for from tomorrow to a year ahead, by earliest release",
      mp.get("primary_release_date.gte") == ahead(1) and mp.get("primary_release_date.lte") == ahead(365))
check("…most popular first — the anticipation order", mp.get("sort_by") == "popularity.desc")
check(f"series are asked for by premiere and by an episode due ({R.get('tv_fields')})",
      R.get("tv_fields") == ["air_date.gte", "first_air_date.gte"])
check(f"a series' IMDb id comes in the same call as its seasons ({R.get('tv_append')})", R.get("tv_append") == ["external_ids"])
rows = {(r["kind"], r["tmdb_id"]): r for r in R.get("rows") or []}
check("a film beyond the year is not stored even if TMDB returns it", bool(rows) and ("movie", 305) not in rows)
check("a film with no poster is not stored", bool(rows) and ("movie", 304) not in rows)
check("a series premiering inside the year is a premiere, dated by it",
      (rows.get(("show", 401)) or {}).get("reason") == "premiere" and rows[("show", 401)]["release_date"] == ahead(30))
check("a series with two seasons coming counts for the first of them",
      (rows.get(("show", 402)) or {}).get("season") == 4 and rows[("show", 402)]["release_date"] == ahead(60))
check("a series in the middle of a season is not coming soon", bool(rows) and ("show", 403) not in rows)
check("films carry their IMDb id; a film TMDB has none for carries null",
      (rows.get(("movie", 302)) or {}).get("imdb_id") == "tt0302" and (rows.get(("movie", 303)) or {}).get("imdb_id") is None
      and (rows.get(("movie", 101)) or {}).get("imdb_id") == "tt0101")
check("series carry theirs", (rows.get(("show", 402)) or {}).get("imdb_id") == "tt0402")
check(f"the next day an IMDb id already known is not asked for again ({R.get('imdb_again')})",
      "imdb_again" in R and not R["imdb_again"])

print("2. the list")
soon = R.get("soon") or []
check(f"Coming soon defaults to most anticipated first ({R.get('soon_sort')}, {R.get('soon_days')} days)",
      R.get("soon_sort") == "anticipated" and R.get("soon_days") == 365)
pops = [t["tmdb_id"] for t in soon]
check(f"the most anticipated comes first, across films and series ({pops})", pops[:3] == [302, 402, 303])
check(f"films are ranked among films, 1 = most anticipated ({R.get('movie_ranked')})",
      R.get("movie_ranked") == [[302, 1], [303, 2], [301, 3]])
check(f"a genre filter keeps each title's rank ({R.get('horror')})", R.get("horror") == [[302, 1]])
check("…and matches any letter case", bool(R.get("horror")))
check(f"two genres: any of them matches ({R.get('two_genres')})", R.get("two_genres") == [301, 302])
check(f"soonest first on request ({R.get('soonest')})", R.get("soonest") == [303, 302, 301])
check("Coming soon and Out Now do not mix", 101 in (R.get("out") or []) and not {301, 302, 303} & set(R.get("out") or [])
      and 101 not in pops)
c302 = next((t for t in soon if t["tmdb_id"] == 302), {})
check(f"the line under a film says when it is coming ({c302.get('label')})",
      str(c302.get("label", "")).startswith("Coming ") and c302.get("when") == "soon")
check("each title carries its genres and IMDb id", c302.get("genres") == ["Horror", "Thriller"] and c302.get("imdb_id") == "tt0302")
dt = R.get("detail") or {}
check(f"a coming title's own page has its rank and IMDb id ({dt.get('rank')}, {dt.get('imdb_id')})",
      dt.get("rank") == 1 and dt.get("imdb_id") == "tt0302" and dt.get("when") == "soon")
check("…a series' too", (R.get("detail_show") or {}).get("rank") == 1)
check(f"TMDB's genre names are known for filtering ({R.get('known')})", {"Horror", "Thriller", "Drama"} <= set(R.get("known") or []))
check(f"a failed coming-soon fetch leaves the month's films ({R.get('after_out_only')})",
      R.get("after_out_only") == [301, 302, 303])
check(f"a failed month's fetch leaves the coming year ({R.get('after_soon_only')})",
      R.get("after_soon_only") == [302, 303])


# ======================================================================== 3: the running server
def http(method, path, body=None, opener=None, key=None):
    h = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers=h)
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
    subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL,
                   env={k: v for k, v in os.environ.items() if k != "LENTA_DATA_DIR"})
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
signed = http("POST", "/api/auth/login", {"username": "admin", "password": "secret123"}, opener=op)[0] == 200
admin = lambda m, p, b=None: http(m, p, b, opener=op)          # noqa: E731

print("3. the running server")
SEED = [  # kind, id, title, days from today, popularity, genres, imdb
    ("movie", 920001, "Hollow Pines", 40, 300, ["Horror", "Thriller"], "tt9200010"),
    ("movie", 920002, "Quiet Orchard", 10, 120, ["Drama"], None),
    ("movie", 920003, "Iron Meridian", 200, 50, ["Action"], "tt9200030"),
    ("show", 920004, "Ember Court", 60, 200, ["Drama"], "tt9200040"),
    ("movie", 920005, "Last Week Film", -4, 90, ["Horror"], "tt9200050"),
]
IDS = tuple(x[1] for x in SEED)
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cols = {r[1] for r in con.execute("PRAGMA table_info(outnow_titles)")}
has_imdb = "imdb_id" in cols
now = time.time()
con.execute(f"DELETE FROM outnow_titles WHERE tmdb_id IN ({','.join('?' * len(IDS))})", IDS)
for k, i, t, n, pop, g, imdb in SEED:
    when = (TODAY + timedelta(days=n)).isoformat()
    con.execute("INSERT INTO outnow_titles (kind, tmdb_id, title, year, release_date, reason, season, poster, popularity,"
                " genres, fetched_at, overview) VALUES (?, ?, ?, ?, ?, ?, ?, '/p.jpg', ?, ?, ?, 'An overview.')",
                (k, i, t, int(when[:4]), when, "season" if k == "show" else "premiere", 2 if k == "show" else None,
                 pop, json.dumps(g), now))
    if has_imdb:
        con.execute("UPDATE outnow_titles SET imdb_id = ?, imdb_at = ? WHERE kind = ? AND tmdb_id = ?", (imdb, now, k, i))
try:                                                           # 1.32.1: a stored title needs a country now
    con.execute("UPDATE outnow_titles SET countries = '[\"US\"]' WHERE countries IS NULL")
except sqlite3.OperationalError:                                # no such column before 1.32.0
    pass
con.commit()

made = []


def key_for(scopes):
    _, k = admin("POST", "/api/admin/assistant-keys", {"name": "coming soon test", "scopes": scopes})
    if k.get("id"):
        made.append(k["id"])
    return k.get("key")


try:
    c, mine = admin("GET", "/api/outnow?when=soon")
    ours = [t for t in mine.get("titles") or [] if t["tmdb_id"] in IDS]
    check(f"a person gets Coming soon ({c}), most anticipated first",
          c == 200 and [t["tmdb_id"] for t in ours] == [920001, 920004, 920002, 920003])
    check("…and the month's film is not on it", 920005 not in [t["tmdb_id"] for t in mine.get("titles") or []])
    _, month = admin("GET", "/api/outnow")
    check("Out Now's month still shows the month only",
          920005 in [t["tmdb_id"] for t in month.get("titles") or []]
          and not {920001, 920002, 920003, 920004} & {t["tmdb_id"] for t in month.get("titles") or []})
    check("when must be out or soon", admin("GET", "/api/outnow?when=later")[0] == 400)
    check("days on Coming soon goes to 365, not further",
          admin("GET", "/api/outnow?when=soon&days=365")[0] == 200 and admin("GET", "/api/outnow?when=soon&days=366")[0] == 400)

    WATCH, TITLES = (key_for(["watch"]), key_for(["watch", "titles"])) if signed else (None, None)
    check("a watch key and a titles key are made", bool(WATCH and TITLES))
    cw, lw = http("GET", "/api/outnow?when=soon&kind=movie", key=WATCH)
    wl = [t for t in lw.get("titles") or [] if t["tmdb_id"] in IDS]
    check(f"a watch key reads the most anticipated films, with their rank ({cw}, {[(t['tmdb_id'], t.get('rank')) for t in wl]})",
          cw == 200 and [t["tmdb_id"] for t in wl] == [920001, 920002, 920003]
          and [t.get("rank") for t in wl] == sorted(t.get("rank") for t in wl) and all(t.get("when") == "soon" for t in wl))
    check("…but no genre, IMDb id or title — those are TMDB's",
          bool(wl) and not any(k in t for t in wl for k in ("genres", "imdb_id", "title")))
    ct, lt = http("GET", "/api/outnow?when=soon&kind=movie", key=TITLES)
    tl = {t["tmdb_id"]: t for t in lt.get("titles") or []}
    check(f"a titles key gets genres and the IMDb id ({ct})",
          ct == 200 and tl.get(920001, {}).get("genres") == ["Horror", "Thriller"]
          and tl.get(920001, {}).get("imdb_id") == "tt9200010" and tl.get(920002, {}).get("imdb_id") is None)
    cg, lg = http("GET", "/api/outnow?when=soon&genre=horror", key=TITLES)
    check(f"genre=horror (any case) gives the horror film ({[t['tmdb_id'] for t in lg.get('titles') or []]})",
          cg == 200 and [t["tmdb_id"] for t in lg.get("titles") or [] if t["tmdb_id"] in IDS] == [920001])
    _, lm = http("GET", "/api/outnow?genre=Horror", key=TITLES)
    check("…and on the month, \"any new horror films this month?\"",
          [t["tmdb_id"] for t in lm.get("titles") or [] if t["tmdb_id"] in IDS] == [920005])
    _, l2 = http("GET", "/api/outnow?when=soon&genre=Horror,Action", key=TITLES)
    check("two genres: any of them matches",
          sorted(t["tmdb_id"] for t in l2.get("titles") or [] if t["tmdb_id"] in IDS) == [920001, 920003])
    cu, bu = http("GET", "/api/outnow?when=soon&genre=Bananas", key=TITLES)
    det = bu.get("detail") if isinstance(bu.get("detail"), dict) else {}
    check(f"an unknown genre is refused with the known ones ({cu})",
          cu == 400 and "Bananas" in str(det.get("error")) and "Horror" in (det.get("known") or []))
    _, top = http("GET", "/api/outnow?when=soon&kind=movie&limit=1", key=TITLES)
    check(f"limit=1 gives the single most anticipated film, count still the whole list ({top.get('count')})",
          len(top.get("titles") or []) == 1 and (top.get("titles") or [{}])[0].get("rank") == 1
          and (top.get("count") or 0) >= 3)
    _, ss = http("GET", "/api/outnow?when=soon&sort=release", key=WATCH)
    dates = [t["release_date"] for t in ss.get("titles") or []]
    check("sort=release on Coming soon is soonest first", bool(dates) and dates == sorted(dates) and ss.get("sort") == "release")
    cd, dt = http("GET", "/api/outnow/movie/920001", key=TITLES)
    check(f"one coming title's details for a titles key, with rank and IMDb id ({cd})",
          cd == 200 and dt.get("when") == "soon" and dt.get("imdb_id") == "tt9200010" and isinstance(dt.get("rank"), int))
    _, cap = http("GET", "/api/capabilities", key=WATCH)
    on = (cap.get("features") or {}).get("out_now") or {}
    check(f"capabilities: out_now version 2 or later, both lists, and the genre names ({on.get('version')})",
          on.get("version", 0) >= 2 and {"out", "soon"} <= set(on.get("when") or []) and on.get("soon_days_max") == 365
          and "Horror" in (on.get("genres") or []) and "genre" in (on.get("filters") or [])
          and (on.get("default_sort") or {}).get("soon") == "anticipated")
    wlinks = (cap.get("features") or {}).get("web_links") or {}
    check("web_links: the Out Now page reads when, genre and sort", {"kind", "when", "genre", "sort"} <= set(wlinks.get("outnow") or []))
    try:
        import jsonschema
        contract = json.loads((ROOT / "server/lenta/contract/assistant.json").read_text())
        eps = {e["id"]: e for e in contract.get("endpoints", [])}
        bad = []
        for eid, body in (("outnow", lw), ("outnow", lt), ("outnow", lg), ("outnow", top), ("outnow", ss), ("outnow_title", dt)):
            try:
                jsonschema.validate(body, {**eps[eid]["response"], "$defs": contract["$defs"]})
            except Exception as e:                              # noqa: BLE001
                bad.append(f"{eid}: {str(e)[:120]}")
        check(f"every key answer matches the contract{(' — ' + bad[0]) if bad else ''}", not bad)
        check("the contract names the new parameters",
              {"when", "genre", "limit", "sort"} <= set(eps.get("outnow", {}).get("params") or {}))
        check("the contract's version is this release's",
              contract.get("lenta") == next(ln.split('"')[1] for ln in (ROOT / "server/lenta/config.py").read_text().splitlines()
                                            if ln.startswith("VERSION")))
    except ImportError:
        print("  skip  jsonschema is not installed")
    DEV = "comingsooncheck1"
    admin("POST", "/api/players/beat", {"device_id": DEV, "name": "Coming soon check", "state": "idle"})
    for page, want in (("#/outnow?when=soon", 200), ("#/outnow?when=soon&kind=movie&genre=Horror", 200),
                       ("#/outnow/movie/920001", 200), ("#/outnow?when=later", 400), ("#/outnow?sort=best", 400)):
        code, _ = http("POST", f"/api/players/{DEV}/command", {"action": "open", "page": page}, key=WATCH)
        check(f"open {page} → {code} (want {want})", code == want)

    # ==================================================================== 4: the page
    print("4. the page")

    async def run():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            b = await pw.chromium.launch()
            pg = await b.new_page(viewport={"width": 1440, "height": 900})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            await pg.goto(BASE + "/", wait_until="load")
            await pg.wait_for_timeout(500)
            await pg.click('[data-user="admin"]')
            if await pg.query_selector("#lp"):
                await pg.fill("#lp", "secret123")
                await pg.click("#login button.primary")
            await pg.wait_for_selector(".card", timeout=45000)
            await pg.evaluate("location.hash = '#/outnow'")
            await pg.wait_for_selector(".outnow-page", timeout=20000)
            tabs = await pg.eval_on_selector_all(".outnow-when a", "a => a.map(x => [x.textContent.trim(), x.classList.contains('on')])")
            check(f"Out Now has the switch, on Out now ({tabs})", tabs == [["Out now", True], ["Coming soon", False]])
            month = await pg.eval_on_selector_all("#outnow-grid .card", "c => c.map(x => x.dataset.id)")
            check("the month shows the month's film, not the year's", "movie-920005" in month and "movie-920001" not in month)
            await pg.click(".outnow-when a:nth-child(2)")
            await pg.wait_for_function("location.hash.includes('when=soon') && document.querySelector('.outnow-when a.on')?.textContent.includes('Coming')", timeout=20000)
            await pg.wait_for_timeout(800)
            ids = await pg.eval_on_selector_all("#outnow-grid .card", "c => c.map(x => x.dataset.id)")
            ours = [i for i in ids if i.split("-")[1].isdigit() and int(i.split("-")[1]) in IDS]
            check(f"Coming soon lists the year, most anticipated first ({ours})",
                  ours == ["movie-920001", "show-920004", "movie-920002", "movie-920003"])
            sort = await pg.eval_on_selector("#on-sort", "s => s.value")
            check(f"the sort says Most anticipated ({sort})", sort == "anticipated")
            line = await pg.evaluate("document.querySelector('#outnow-grid .card[data-id=\"movie-920001\"] .caption .s')?.textContent || ''")
            check(f"each tile says its place and when it is coming ({line})", line.startswith("#1 · Coming "))
            sub = await pg.evaluate("document.querySelector('.outnow-page .page-sub').textContent")
            check(f"the heading says what this is ({sub})", "coming year" in sub and "most anticipated" in sub)
            await pg.select_option("#on-sort", "release")
            await pg.wait_for_function("location.hash.includes('sort=release')", timeout=10000)
            await pg.wait_for_timeout(800)
            ids2 = [i for i in await pg.eval_on_selector_all("#outnow-grid .card", "c => c.map(x => x.dataset.id)")
                    if i.split("-")[1].isdigit() and int(i.split("-")[1]) in IDS]
            check(f"Soonest puts the nearest first ({ids2})", ids2 == ["movie-920002", "movie-920001", "show-920004", "movie-920003"])
            await pg.evaluate("location.hash = '#/outnow/movie/920001'")
            await pg.wait_for_selector(".outnow-detail .d-title", timeout=20000)
            chips = await pg.eval_on_selector_all(".outnow-detail .chips .chip-g", "c => c.map(x => x.textContent.trim())")
            check(f"the title page says how anticipated it is ({chips})", "#1 most anticipated" in chips)
            imdb = await pg.evaluate("[...document.querySelectorAll('.outnow-detail a')].find(a => a.textContent.includes('IMDb'))?.href || ''")
            check(f"…and links to it on IMDb ({imdb})", imdb == "https://www.imdb.com/title/tt9200010/")
            facts = await pg.eval_on_selector_all(".outnow-facts dt", "d => d.map(x => x.textContent)")
            check(f"…and says Coming, not Released ({facts})", "Coming" in facts and "Released" not in facts)
            await pg.evaluate("location.hash = '#/outnow/movie/920002'")
            await pg.wait_for_selector(".outnow-detail .d-title", timeout=20000)
            await pg.wait_for_timeout(300)
            none = await pg.evaluate("[...document.querySelectorAll('.outnow-detail a')].some(a => a.textContent.includes('IMDb'))")
            check("a title with no IMDb id gets no IMDb button", none is False)
            check(f"no script errors{'' if not errors else ': ' + errors[0][:120]}", not errors)
            await b.close()

    if signed:
        try:
            asyncio.run(run())
        except Exception as e:                                   # noqa: BLE001 — a red check, not a traceback
            check(f"the page walk ran through ({type(e).__name__}: {str(e)[:160]})", False)
finally:
    for k in made:
        admin("DELETE", f"/api/admin/assistant-keys/{k}")
    con.execute(f"DELETE FROM outnow_titles WHERE tmdb_id IN ({','.join('?' * len(IDS))})", IDS)
    con.commit()
    con.close()

print(f"\n{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
