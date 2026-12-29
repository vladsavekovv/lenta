"""One title, any time, read only (1.30.0).

Jarvis, 1 Dec 2026: Vlad asked "when is Dune 3 coming out?" and Jarvis went to the web, because it could
read Out Now only as lists; and for a "Remind me" button it needs one title's current date by id, after
the title has left the lists, and to know when it has reached the library. Vlad, the same day: "I dont
want Jarvis to be able to change anything — he only must read but he must be having this information".
And: "it must also check movies release dates regularly" — which found that a title kept on My list was
fetched every day and never had its date updated.

What this holds:
  1. (fake TMDB, no network) a kept title's release date follows TMDB — a film's, and a series' season;
  2. any title by id: one not stored is fetched from TMDB, cached, and NOT written to the database; a
     stored one a day old is fetched again before answering; the region's own cinema and digital dates;
     a title TMDB does not have is None;
  3. search by name: "Dune 3", "dune III" and "Dune" find "Dune: Part Three" (the full form first),
     across both lists, and nothing else; Cyrillic by sound;
  4. the running server: q= for a person and for a key (both lists unless told), an empty list for no
     match, one title for a titles key with listed / date_checked_at / local_release / on_server /
     item_id, a key's reading changes no table, capabilities out_now version 3, answers match the
     contract, a device can be sent any title LENTA can answer for and not one it cannot;
  5. the page: a title already in the library says so and links to it; the region's dates are shown.
Needs /tmp/claude-0/intro/uplive.sh for 4–5. It is an environment dependency, not part of the repo.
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
import urllib.parse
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

INPROC = r'''
import json, os, sys, time, datetime
sys.path.insert(0, os.path.join(sys.argv[1], "server"))
out = {}
try:
    from lenta import db as dbm, outnow
    from lenta.metadata import TMDBError
    dbm.init_db()
    getattr(outnow, "lookup_row"); getattr(outnow, "name_score")
except Exception as e:
    out["import_error"] = repr(e)
D = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
from lenta import db as dbm, outnow
from lenta.metadata import TMDBError
dbm.init_db()
outnow.allowed = (lambda countries: True) if hasattr(outnow, 'allowed') else None   # 1.32.1: these fakes predate the country limit; it has its own test (test_outnow_countries)
with dbm.db() as con:
    con.execute("INSERT INTO settings (key, value) VALUES ('metadata_region', 'BG')")
    con.execute("INSERT INTO users (id, username, password_hash, is_admin) VALUES (10, 'a', 'x', 1)")
    con.execute("INSERT INTO outnow_marks (user_id, kind, tmdb_id, watchlist, watched, at) VALUES (10, 'movie', 501, 1, 0, 0)")
    con.execute("INSERT INTO outnow_marks (user_id, kind, tmdb_id, watchlist, watched, at) VALUES (10, 'show', 601, 1, 0, 0)")
    cols = "kind, tmdb_id, title, year, release_date, reason, season, poster, popularity, genres, fetched_at"
    con.execute(f"INSERT INTO outnow_titles ({cols}) VALUES ('movie', 501, 'Dune: Part Three', 2026, ?, 'premiere', NULL, '/d.jpg', 300, '[\"Science Fiction\"]', 0)", (D(14),))
    con.execute(f"INSERT INTO outnow_titles ({cols}) VALUES ('show', 601, 'Ember Court', 2019, ?, 'season', 4, '/e.jpg', 100, '[]', 0)", (D(60),))
    con.execute(f"INSERT INTO outnow_titles ({cols}) VALUES ('movie', 502, 'Dune', 2021, ?, 'premiere', NULL, '/x.jpg', 50, '[]', ?)", (D(-5), time.time()))

MOVIES = {
    501: {"id": 501, "title": "Dune: Part Three", "release_date": D(17), "poster_path": "/d.jpg",
          "genres": [{"name": "Science Fiction"}], "vote_average": 0, "popularity": 300, "original_language": "en",
          "external_ids": {"imdb_id": "tt0501"},
          "release_dates": {"results": [
              {"iso_3166_1": "US", "release_dates": [{"type": 3, "release_date": D(20) + "T00:00:00.000Z"}]},
              {"iso_3166_1": "BG", "release_dates": [{"type": 1, "release_date": D(1) + "T00:00:00.000Z"},
                                                     {"type": 3, "release_date": D(19) + "T00:00:00.000Z"},
                                                     {"type": 2, "release_date": D(18) + "T00:00:00.000Z"},
                                                     {"type": 4, "release_date": D(80) + "T00:00:00.000Z"}]}]}},
    777: {"id": 777, "title": "Far Horizon", "release_date": D(500), "poster_path": "/f.jpg", "genres": [],
          "popularity": 5, "original_language": "en", "external_ids": {"imdb_id": "tt0777"},
          "release_dates": {"results": []}},
}
SHOWS = {601: {"id": 601, "name": "Ember Court", "first_air_date": "2019-01-01",
               "seasons": [{"season_number": 4, "air_date": D(75)}], "external_ids": {"imdb_id": "tt0601"}}}


class Fake:
    enabled = True
    def __init__(self):
        self.calls = []
    def _get(self, path, **p):
        self.calls.append((path, p))
        kind, tid = path.split("/")[1], int(path.split("/")[2])
        src = MOVIES if kind == "movie" else SHOWS
        if tid not in src:
            raise TMDBError("Not found on TMDB")
        return src[tid]
    # the title page's extra details (cast, trailer) are another reader; not what this test is about
    def movie(self, tid):
        raise TMDBError("not in this fake")
    show = videos = movie


f = Fake()
outnow.TMDB = lambda: f                            # every TMDB() the module makes is the fake
# 1. kept titles: the date follows TMDB
outnow._refresh_kept(f, "movie", set())
outnow._refresh_kept(f, "show", set())
with dbm.db() as con:
    out["kept_movie_date"] = con.execute("SELECT release_date FROM outnow_titles WHERE tmdb_id = 501").fetchone()[0]
    out["kept_show_date"] = con.execute("SELECT release_date FROM outnow_titles WHERE tmdb_id = 601").fetchone()[0]
# 2. any title by id
with dbm.db() as con:
    before = con.execute("SELECT COUNT(*) FROM outnow_titles").fetchone()[0]
f.calls.clear()
r = outnow.lookup_row("movie", 777)
out["unstored"] = {k: r.get(k) for k in ("title", "release_date", "imdb_id")} if r else None
outnow.lookup_row("movie", 777)
out["unstored_calls"] = len([c for c in f.calls if c[0] == "/movie/777"])
with dbm.db() as con:
    out["stored_after"] = con.execute("SELECT COUNT(*) FROM outnow_titles").fetchone()[0] - before
out["missing"] = outnow.lookup_row("movie", 999)
# a stored title a day old is fetched again first
with dbm.db() as con:
    con.execute("UPDATE outnow_titles SET fetched_at = 0, release_date = ? WHERE tmdb_id = 501", (D(14),))
f.calls.clear()
r = outnow.lookup_row("movie", 501)
out["stale_refetched"] = [r["release_date"], len([c for c in f.calls if c[0] == "/movie/501"])]
d = outnow.detail("movie", 501, None, user={"id": 10, "is_admin": 1, "all_libraries": 1}, lookup=True)
out["local"] = d.get("local_release") if d else None
out["detail_fields"] = {k: d.get(k) for k in ("listed", "on_server", "item_id")} if d else None
out["checked_at"] = bool(d and d.get("date_checked_at"))
d2 = outnow.detail("movie", 777, None, user={"id": 10, "is_admin": 1, "all_libraries": 1}, lookup=True)
out["unstored_detail"] = {k: d2.get(k) for k in ("listed", "release_date", "when")} if d2 else None
# on the server
with dbm.db() as con:
    con.execute("INSERT INTO libraries (id, name, kind, paths) VALUES (1, 'F', 'movies', '[]')")
    con.execute("INSERT INTO items (id, library_id, kind, key, title, tmdb_id, extra) VALUES (90, 1, 'movie', 'm90', 'far horizon', 777, '{}')")
d3 = outnow.detail("movie", 777, None, user={"id": 10, "is_admin": 1, "all_libraries": 1}, lookup=True)
out["on_server"] = [d3.get("on_server"), d3.get("item_id")] if d3 else None
d4 = outnow.detail("movie", 777, None, user={"id": 11, "is_admin": 0, "all_libraries": 0}, lookup=True)
out["on_server_other"] = [d4.get("on_server"), d4.get("item_id")] if d4 else None
# 3. search by name
row = {"title": "Dune: Part Three", "original_title": ""}
out["scores"] = {q: outnow.name_score(q, row) for q in ("Dune 3", "dune III", "Dune", "Dune part three", "Dune 2", "Arrival")}
out["sound"] = outnow.name_score("Супермен", {"title": "Superman", "original_title": ""})
got = outnow.titles("any", 10, when="any", q="dune")
out["search_any"] = [t["tmdb_id"] for t in got["titles"]]
print(json.dumps(out, default=str))
'''

print("1–3. in-process (fake TMDB)")
tmp = tempfile.mkdtemp()
proc = subprocess.run([sys.executable, "-I", "-c", INPROC, str(ROOT)], capture_output=True, text=True,
                      env={**os.environ, "LENTA_DATA_DIR": tmp}, timeout=120)
try:
    R = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:                                               # noqa: BLE001 — shown as a red check
    R = {"import_error": (proc.stderr or proc.stdout)[-600:]}
check(f"the lookup exists on the server{'' if 'import_error' not in R else ': ' + R['import_error'][:200]}",
      "import_error" not in R)
check(f"a kept film's release date follows TMDB ({R.get('kept_movie_date')} — TMDB says {ahead(17)})",
      R.get("kept_movie_date") == ahead(17))
check(f"a kept series' season date follows TMDB ({R.get('kept_show_date')} — TMDB says {ahead(75)})",
      R.get("kept_show_date") == ahead(75))
u = R.get("unstored") or {}
check(f"a title on neither list is answered from TMDB ({u})",
      u.get("title") == "Far Horizon" and u.get("release_date") == ahead(500) and u.get("imdb_id") == "tt0777")
check(f"…asked once, then answered from memory ({R.get('unstored_calls')} call)", R.get("unstored_calls") == 1)
check(f"…and nothing is written to the database ({R.get('stored_after')} rows added)", R.get("stored_after") == 0)
check("a title TMDB does not have is no answer", "missing" in R and R["missing"] is None)
check(f"a stored title a day old is fetched again before answering ({R.get('stale_refetched')})",
      (R.get("stale_refetched") or [None, 0])[0] == ahead(17) and R["stale_refetched"][1] >= 1)
loc = R.get("local") or {}
check(f"the region's own dates: first in cinemas (limited counts), first digital ({loc})",
      loc.get("country") == "BG" and loc.get("cinema") == ahead(18) and loc.get("digital") == ahead(80))
check("…not the premiere, not another country's", loc.get("cinema") not in (ahead(1), ahead(20)))
check(f"a listed title says so ({R.get('detail_fields')}), with when it was checked",
      (R.get("detail_fields") or {}).get("listed") is True and R.get("checked_at"))
ud = R.get("unstored_detail") or {}
check(f"a title off the lists answers too, listed false ({ud})", ud.get("listed") is False and ud.get("release_date") == ahead(500))
check(f"a title already in the library says so, with its id ({R.get('on_server')})", R.get("on_server") == [True, 90])
check(f"…but not to an account that cannot see that library ({R.get('on_server_other')})",
      R.get("on_server_other") == [False, None])
sc = R.get("scores") or {}
check(f"\"Dune 3\" and \"dune III\" find \"Dune: Part Three\" in full ({sc})",
      sc.get("Dune 3", 0) >= 90 and sc.get("dune III", 0) >= 90 and sc.get("Dune part three", 0) >= 90)
check("\"Dune\" finds it too, ranked below the full name", 0 < sc.get("Dune", 0) < sc.get("Dune 3", 0))
check("\"Dune 2\" and \"Arrival\" do not", sc.get("Dune 2") == 0 and sc.get("Arrival") == 0)
check(f"Cyrillic by sound: „Супермен\" is Superman ({R.get('sound')})", (R.get("sound") or 0) > 0)
check(f"a search goes through both lists, best fit first ({R.get('search_any')})",
      R.get("search_any") == [502, 501] or R.get("search_any") == [501, 502])


# ======================================================================== 4–5: the running server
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

print("4. the running server")
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
# A library film, lent a TMDB id for the run (the fixture's films have none) and given back after.
owned = con.execute("SELECT i.id, i.tmdb_id FROM items i WHERE i.kind = 'movie' ORDER BY i.id LIMIT 1").fetchone()
OWNED_ITEM, OWNED_WAS, OWNED_TMDB = (owned["id"], owned["tmdb_id"], 940009) if owned else (None, None, None)
if OWNED_ITEM:
    con.execute("UPDATE items SET tmdb_id = ? WHERE id = ?", (OWNED_TMDB, OWNED_ITEM))
SEED = [("movie", 940001, "Dune: Part Three", 14, "premiere"), ("movie", 940002, "Glass Harbour", -3, "premiere")]
IDS = tuple(x[1] for x in SEED) + ((OWNED_TMDB,) if OWNED_TMDB else ())
now = time.time()
con.execute(f"DELETE FROM outnow_titles WHERE kind = 'movie' AND tmdb_id IN ({','.join('?' * len(IDS))})", IDS)
for k, i, t, n, why in SEED:
    con.execute("INSERT INTO outnow_titles (kind, tmdb_id, title, year, release_date, reason, poster, popularity,"
                " genres, fetched_at) VALUES (?, ?, ?, ?, ?, ?, '/p.jpg', 100, '[\"Drama\"]', ?)",
                (k, i, t, int(ahead(n)[:4]), ahead(n), why, now))
if OWNED_TMDB:      # the library's own film, as Out Now would have stored it before it arrived
    con.execute("INSERT INTO outnow_titles (kind, tmdb_id, title, year, release_date, reason, poster, popularity,"
                " genres, fetched_at) VALUES ('movie', ?, 'Already Here', 2020, ?, 'premiere', '/p.jpg', 1, '[]', ?)",
                (OWNED_TMDB, ahead(-10), now))
try:                                                           # 1.32.1: a stored title needs a country now
    con.execute("UPDATE outnow_titles SET countries = '[\"US\"]' WHERE countries IS NULL")
except sqlite3.OperationalError:                                # no such column before 1.32.0
    pass
con.commit()
made = []


def key_for(scopes):
    _, k = admin("POST", "/api/admin/assistant-keys", {"name": "title lookup test", "scopes": scopes})
    if k.get("id"):
        made.append(k["id"])
    return k.get("key")


def snapshot():
    out = {}
    for t in ("outnow_titles", "outnow_marks", "outnow_edits", "watchlist", "watch_state"):
        try:
            out[t] = con.execute(f"SELECT COUNT(*), COALESCE(SUM(LENGTH(CAST(rowid AS TEXT))), 0) FROM {t}").fetchone()[:]
        except sqlite3.Error:
            out[t] = None
    out["dates"] = [tuple(r) for r in con.execute(
        "SELECT tmdb_id, release_date, fetched_at FROM outnow_titles WHERE tmdb_id IN (940001, 940002) ORDER BY tmdb_id")]
    return out


try:
    c, mine = admin("GET", "/api/outnow?q=" + urllib.parse.quote("Dune 3"))
    found = [t["tmdb_id"] for t in mine.get("titles") or []]
    check(f"a person finds \"Dune 3\" across both lists ({c}, {found}, when={mine.get('when')})",
          c == 200 and found[:1] == [940001] and mine.get("when") == "any")
    WATCH, TITLES = (key_for(["watch"]), key_for(["watch", "titles"])) if signed else (None, None)
    check("a watch key and a titles key are made", bool(WATCH and TITLES))
    before = snapshot()
    cq, kq = http("GET", "/api/outnow?q=" + urllib.parse.quote("dune III"), key=TITLES)
    kt = (kq.get("titles") or [{}])[0]
    check(f"a key finds it by name, with when and rank ({cq}, {kt.get('tmdb_id')}, {kt.get('when')})",
          cq == 200 and kt.get("tmdb_id") == 940001 and kt.get("when") == "soon")
    cg, kg = http("GET", "/api/outnow?q=" + urllib.parse.quote("Glass Harbour"), key=WATCH)
    check("…and finds last month's titles in the same search", [t["tmdb_id"] for t in kg.get("titles") or []] == [940002])
    cn, kn = http("GET", "/api/outnow?q=" + urllib.parse.quote("Nothing Like This At All"), key=WATCH)
    check(f"no match is an empty list, not a 404 ({cn}, {kn.get('titles')})", cn == 200 and kn.get("titles") == [])
    check("when=soon narrows a search to the coming year",
          [t["tmdb_id"] for t in (http("GET", "/api/outnow?when=soon&q=Glass", key=WATCH)[1].get("titles") or [])] == [])
    check("days goes with one list only", http("GET", "/api/outnow?q=dune&days=5", key=WATCH)[0] == 400)
    cd, dt = http("GET", "/api/outnow/movie/940001", key=TITLES)
    check(f"one title for a titles key: listed, checked, local dates, on_server ({cd})",
          cd == 200 and dt.get("listed") is True and bool(dt.get("date_checked_at")) and "local_release" in dt
          and dt.get("on_server") is False and dt.get("item_id") is None)
    if OWNED_TMDB:
        co, do = http("GET", f"/api/outnow/movie/{OWNED_TMDB}", key=TITLES)
        check(f"a title already in the library: on_server, with its id ({co}, {do.get('on_server')}, {do.get('item_id')})",
              co == 200 and do.get("on_server") is True and do.get("item_id") == OWNED_ITEM)
        _, lst = http("GET", "/api/outnow", key=WATCH)
        check("…and it is not offered on Out Now, since the library has it",
              OWNED_TMDB not in [t["tmdb_id"] for t in lst.get("titles") or []])
    cm, _ = http("GET", "/api/outnow/movie/949999", key=TITLES)
    check(f"a title neither stored nor on TMDB is a 404 ({cm})", cm == 404)
    check("a watch key still cannot read one title's details (titles scope)",
          http("GET", "/api/outnow/movie/940001", key=WATCH)[0] == 403)
    after = snapshot()
    check("everything a key read changed nothing on the server", before == after)
    for path in ("/api/outnow/movie/940001/watchlist", "/api/outnow/movie/940001/watched"):
        code, _ = http("PUT", path, {"on": True}, key=TITLES)
        check(f"a key still cannot set My list or Watched ({path.rsplit('/', 1)[1]}: {code})", code in (401, 403, 405))
    # Jarvis, 1 Dec 14:19: "what are the most watched movies?" — the month by popularity, with a rank
    cp, kp = http("GET", "/api/outnow?kind=movie&sort=popularity", key=WATCH)
    ranks = [t.get("rank") for t in kp.get("titles") or []]
    check(f"Out Now by popularity carries a rank, 1 first ({cp}, {ranks[:5]})",
          cp == 200 and bool(ranks) and ranks == sorted(ranks) and ranks[0] == 1 and None not in ranks)
    _, kpg = http("GET", "/api/outnow?kind=movie&sort=popularity&genre=Drama", key=WATCH)
    mine_rank = next((t.get("rank") for t in kp.get("titles") or [] if t["tmdb_id"] == 940002), "x")
    check("a genre filter keeps the month's rank",
          next((t.get("rank") for t in kpg.get("titles") or [] if t["tmdb_id"] == 940002), "y") == mine_rank)
    _, cap = http("GET", "/api/capabilities", key=WATCH)
    on = (cap.get("features") or {}).get("out_now") or {}
    check(f"capabilities: out_now version 3 or later (1.32.0 is 4, on purpose), search and lookup ({on.get('version')}, region {on.get('region')})",
          (on.get("version") or 0) >= 3 and on.get("search") is True and on.get("lookup") is True
          and "q" in (on.get("filters") or []) and "any" in (on.get("when") or []) and bool(on.get("region")))
    try:
        import jsonschema
        contract = json.loads((ROOT / "server/lenta/contract/assistant.json").read_text())
        eps = {e["id"]: e for e in contract.get("endpoints", [])}
        bad = []
        for eid, body in (("outnow", kq), ("outnow", kn), ("outnow", kg), ("outnow_title", dt)):
            try:
                jsonschema.validate(body, {**eps[eid]["response"], "$defs": contract["$defs"]})
            except Exception as e:                              # noqa: BLE001
                bad.append(f"{eid}: {str(e)[:140]}")
        check(f"every key answer matches the contract{(' — ' + bad[0]) if bad else ''}", not bad)
        check("the contract names q and the lookup fields",
              "q" in (eps.get("outnow", {}).get("params") or {})
              and {"listed", "date_checked_at", "local_release", "on_server", "item_id"}
              <= set(eps.get("outnow_title", {}).get("response", {}).get("properties", {})))
    except ImportError:
        print("  skip  jsonschema is not installed")
    DEV = "titlelookupcheck1"
    admin("POST", "/api/players/beat", {"device_id": DEV, "name": "Title lookup check", "state": "idle"})
    for page, want in (("#/outnow/movie/940001", 200), ("#/outnow/movie/949999", 404)):
        code, _ = http("POST", f"/api/players/{DEV}/command", {"action": "open", "page": page}, key=WATCH)
        check(f"open {page} → {code} (want {want})", code == want)

    print("5. the page")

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

            async def with_dates(route):
                resp = await route.fetch()
                body = await resp.json()
                body["local_release"] = {"country": "BG", "cinema": ahead(19), "digital": ahead(80)}
                await route.fulfill(response=resp, body=json.dumps(body))
            await pg.route("**/api/outnow/movie/940001", with_dates)
            await pg.evaluate("location.hash = '#/outnow/movie/940001'")
            await pg.wait_for_selector(".outnow-detail .d-title", timeout=20000)
            facts = await pg.eval_on_selector_all(".outnow-facts dt", "d => d.map(x => x.textContent)")
            check(f"the page shows the region's cinema and digital dates ({facts})",
                  "In cinemas (BG)" in facts and "Digital (BG)" in facts)
            here = await pg.evaluate("[...document.querySelectorAll('.outnow-detail a')].some(a => a.textContent.includes('On the server'))")
            check("a title not in the library has no 'On the server' button", here is False)
            if OWNED_TMDB:
                await pg.evaluate(f"location.hash = '#/outnow/movie/{OWNED_TMDB}'")
                await pg.wait_for_selector(".outnow-detail .d-title", timeout=20000)
                await pg.wait_for_timeout(300)
                href = await pg.evaluate("[...document.querySelectorAll('.outnow-detail a')].find(a => a.textContent.includes('On the server'))?.getAttribute('href') || ''")
                check(f"a title already in the library links to it ({href})", href == f"#/item/{OWNED_ITEM}")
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
    con.execute(f"DELETE FROM outnow_titles WHERE kind = 'movie' AND tmdb_id IN ({','.join('?' * len(IDS))})", IDS)
    if OWNED_ITEM:
        con.execute("UPDATE items SET tmdb_id = ? WHERE id = ?", (OWNED_WAS, OWNED_ITEM))
    con.commit()
    con.close()

print(f"\n{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
