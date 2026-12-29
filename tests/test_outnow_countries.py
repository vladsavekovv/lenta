"""Out Now and Coming soon: the USA, Canada and Europe only, and a choice by country (1.32.0).

Vlad, 4 Dec 2026: "I want to have the possibility to choose the movies by which country released them and
the limit must be USA / American / European - the rest should be completely ignored from the whole fetch".
Asked which borderline countries count, he kept Canada and left out Russia, Belarus, Turkey, Ukraine and
Moldova. 9 Dec (1.32.1): he still saw Indian and Nigerian films, and asked for a menu of USA, Canada, Europe.

What this holds:
  1. the fetch (in-process, a fake TMDB): every discover call, films and series, asks for those countries
     only; a film's country is read from its details (with the IMDb id in the same call) and not asked for
     again the next day; a title from elsewhere is not stored even if TMDB sends it; a co-production
     counts when any of its countries does; a list stored before this version is fetched again at once;
  2. the list: each title carries its countries; `country=` narrows to a code, several, or a group
     (europe, america); the menu of countries is the list's own; a stored title from elsewhere is never
     shown; an unknown or excluded country is a 400 that names the known ones;
  3. keys: a titles key sees `countries`, a watch key does not; capabilities say version 4 with the list;
     a device can be sent #/outnow?country=FR and not country=RU;
  4. the page: a Country menu that narrows the tiles and keeps its choice in the address.
Needs /tmp/claude-0/intro/uplive.sh for sections 2–4. It is an environment dependency, not part of the repo.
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
ago = lambda n: (TODAY - timedelta(days=n)).isoformat()        # noqa: E731
ahead = lambda n: (TODAY + timedelta(days=n)).isoformat()      # noqa: E731

INPROC = r'''
import json, os, sys, datetime
sys.path.insert(0, os.path.join(sys.argv[1], "server"))
D = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
out = {}
try:
    from lenta import db as dbm, outnow
    from lenta.metadata import TMDBError
    dbm.init_db()
    getattr(outnow, "COUNTRIES")
except Exception as e:
    print(json.dumps({"import_error": repr(e)})); sys.exit(0)

# Films TMDB might send for the month — including ones a country limit must drop, as if TMDB ignored it.
FILMS = {501: ("Harbour Lights", ["US"]), 502: ("Les Quais", ["FR"]), 503: ("Northern Road", ["CA"]),
         504: ("Shanghai Nights", ["CN"]), 505: ("Moscow Gold", ["RU"]), 506: ("Bosphorus", ["TR"]),
         507: ("Seoul Bridge", ["KR", "US"]), 508: ("Mumbai Rain", ["IN"]), 509: ("Kyiv Snow", ["UA"])}
SERIES = {601: ("Fjord", ["NO"]), 602: ("Istanbul Tales", ["TR"]), 603: ("Sofia Nights", ["BG"]), 604: ("Tokyo Ward", ["JP"])}

class Fake:
    enabled = True
    def __init__(self): self.calls = []
    def _get(self, path, **p):
        self.calls.append((path, p))
        if path.startswith("/genre/"):
            return {"genres": [{"id": 18, "name": "Drama"}]}
        if path == "/discover/movie":
            if p.get("page") != 1 or p.get("primary_release_date.gte", "") > D(0):
                return {"results": [], "total_pages": 1}
            return {"results": [{"id": i, "title": t, "release_date": D(-2), "poster_path": f"/{i}.jpg",
                                 "popularity": 100 - i % 100, "genre_ids": [18], "original_language": "en"}
                                for i, (t, _) in FILMS.items()], "total_pages": 1}
        if path == "/discover/tv":
            if p.get("page") != 1 or (p.get("air_date.gte") or p.get("first_air_date.gte") or "") > D(0):
                return {"results": [], "total_pages": 1}
            return {"results": [{"id": i, "name": t, "poster_path": f"/{i}.jpg", "popularity": 50, "genre_ids": [18],
                                 "original_language": "en", "origin_country": c} for i, (t, c) in SERIES.items()],
                    "total_pages": 1}
        if path.startswith("/tv/"):
            i = int(path.split("/")[2])
            return {"first_air_date": D(-3), "number_of_seasons": 1, "seasons": [{"season_number": 1, "air_date": D(-3)}],
                    "origin_country": SERIES[i][1], "external_ids": {"imdb_id": f"tt{i}"}}
        if path.startswith("/movie/") and path.count("/") == 2:
            i = int(path.split("/")[2])
            return {"id": i, "origin_country": FILMS[i][1], "external_ids": {"imdb_id": f"tt{i}"}}
        raise TMDBError("Not found on TMDB")

f = Fake()
outnow.refresh(force=True, tmdb=f)
out["origin"] = sorted({p.get("with_origin_country") for path, p in f.calls if path.startswith("/discover/") and "with_origin_country" in p}, key=str)
out["detail_calls"] = sorted(int(path.split("/")[2]) for path, p in f.calls if path.startswith("/movie/") and path.count("/") == 2)
out["detail_append"] = sorted({p.get("append_to_response") for path, p in f.calls if path.startswith("/movie/") and path.count("/") == 2}, key=str)
out["ext_calls"] = [path for path, p in f.calls if path.endswith("/external_ids")]
with dbm.db() as con:
    out["stored"] = sorted((r[0], r[1], json.loads(r[2] or "null"), r[3]) for r in con.execute(
        "SELECT kind, tmdb_id, countries, imdb_id FROM outnow_titles"))
t = outnow.titles("any")
out["shown"] = sorted(c["tmdb_id"] for c in t["titles"])
out["menu"] = t.get("countries")
out["cards"] = {c["tmdb_id"]: c.get("countries") for c in t["titles"]}
out["fr"] = sorted(c["tmdb_id"] for c in outnow.titles("any", country=["FR"])["titles"])
out["europe"] = sorted(c["tmdb_id"] for c in outnow.titles("any", country=["europe"])["titles"])
out["america"] = sorted(c["tmdb_id"] for c in outnow.titles("any", country=["america"])["titles"])
out["two"] = sorted(c["tmdb_id"] for c in outnow.titles("any", country=["CA", "NO"])["titles"])
out["movie_ranks"] = sorted((c["tmdb_id"], c["rank"]) for c in outnow.titles("movie", sort="popularity")["titles"])
# The next day: what is known is not asked for again.
outnow._fetched.clear()
g = Fake()
outnow.refresh(force=True, tmdb=g)
out["again"] = [path for path, p in g.calls if path.startswith("/movie/")]
# A row stored before 1.32.0 (no countries) makes the list stale at once; a stored title from elsewhere
# is never shown even when it got in.
outnow._fetched.clear()
with dbm.db() as con:
    con.execute("UPDATE outnow_titles SET countries = NULL WHERE tmdb_id = 501")
out["stale_old"] = outnow._stale("movie")
with dbm.db() as con:
    con.execute("UPDATE outnow_titles SET countries = '[\"US\"]' WHERE tmdb_id = 501")
    con.execute("INSERT OR REPLACE INTO outnow_titles(kind, tmdb_id, title, year, release_date, poster, genres, fetched_at, countries)"
                " VALUES('movie', 590, 'Slipped In', 2026, ?, '/x.jpg', '[]', strftime('%s','now'), '[\"CN\"]')", (D(-1),))
outnow._fetched.update({(k, w): __import__("time").time() for k in outnow.KINDS for w in outnow.WHEN})
out["stale_now"] = outnow._stale("movie")
out["slipped"] = 590 in [c["tmdb_id"] for c in outnow.titles("any")["titles"]]
# 1.32.1: TMDB may answer nothing when asked for several countries at once; then every title is still
# checked against its own countries. And a film whose details cannot be read is left out, not let in.
class Picky(Fake):
    def _get(self, path, **p):
        if path.startswith("/discover/") and "|" in str(p.get("with_origin_country") or ""):
            self.calls.append((path, p))
            return {"results": [], "total_pages": 1, "total_results": 0}
        if path == "/movie/502":
            self.calls.append((path, p))
            raise TMDBError("TMDB unreachable")
        return super()._get(path, **p)
outnow._fetched.clear()
outnow._elsewhere.clear() if hasattr(outnow, "_elsewhere") else None
with dbm.db() as con:
    con.execute("DELETE FROM outnow_titles")
h = Picky()
outnow.refresh(force=True, tmdb=h)
with dbm.db() as con:
    out["picky_stored"] = sorted(r[0] for r in con.execute("SELECT tmdb_id FROM outnow_titles"))
out["picky_plain"] = any(path.startswith("/discover/") and "with_origin_country" not in p for path, p in h.calls)
print(json.dumps(out, default=str))
'''

print("1. the fetch")
tmp = tempfile.mkdtemp()
proc = subprocess.run([sys.executable, "-I", "-c", INPROC, str(ROOT)], capture_output=True, text=True,
                      env={**os.environ, "LENTA_DATA_DIR": tmp}, timeout=120)
try:
    R = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:                                               # noqa: BLE001 — shown as a red check
    R = {"import_error": (proc.stderr or proc.stdout)[-600:]}
check(f"the country limit exists{'' if 'import_error' not in R else ': ' + R['import_error'][:160]}", "import_error" not in R)
origin = (R.get("origin") or [None])
codes = set((origin[0] or "").split("|"))
check(f"every discover call, films and series, asks for one set of countries ({len(origin)} kind{'s' if len(origin) != 1 else ''})",
      len(origin) == 1 and origin[0])
check("…the USA, Canada and Europe (GB, FR, DE, BG, NO, CH, RS among them)",
      {"US", "CA", "GB", "FR", "DE", "BG", "NO", "CH", "RS"} <= codes)
check(f"…and not Russia, Belarus, Turkey, Ukraine, Moldova, China, Korea, India or Japan",
      bool(codes) and not codes & {"RU", "BY", "TR", "UA", "MD", "CN", "KR", "IN", "JP"})
stored = {(k, i): (c, imdb) for k, i, c, imdb in R.get("stored") or []}
kept_ids = sorted(i for k, i in stored)
check(f"only titles from those countries are stored ({kept_ids})", kept_ids == [501, 502, 503, 507, 601, 603])
check("a co-production counts when one of its countries does (Korea with the USA)", ("movie", 507) in stored)
check(f"a film's country and IMDb id come from one details call ({R.get('detail_append')}, no extra IMDb calls: {len(R.get('ext_calls') or [])})",
      R.get("detail_append") == ["external_ids"] and not R.get("ext_calls"))
check("each stored title keeps its countries", (stored.get(("movie", 502)) or [None])[0] == ["FR"]
      and (stored.get(("show", 603)) or [None])[0] == ["BG"])
check("…and its IMDb id", (stored.get(("movie", 501)) or [None, None])[1] == "tt501")
check(f"the next day a film already known is not asked for again ({R.get('again')})", R.get("again") == [])
check("a list stored before 1.32.0 (no countries) counts as out of date, so it is fetched again at once",
      R.get("stale_old") is True)
check("…and an up-to-date list does not", R.get("stale_now") is False)
check("a title from elsewhere that is stored anyway is never shown", R.get("slipped") is False)

check(f"when TMDB answers nothing for several countries at once, it is asked plainly ({R.get('picky_plain')})",
      R.get("picky_plain") is True)
check(f"…and every title is still checked against its own countries ({R.get('picky_stored')})",
      R.get("picky_stored") == [501, 503, 507, 601, 603])
check("a film whose country could not be read (502) is left out, not let in", 502 not in (R.get("picky_stored") or [502]))

print("2. the list, in-process")
check(f"the list shows the six ({R.get('shown')})", R.get("shown") == [501, 502, 503, 507, 601, 603])
check("each title carries its countries", (R.get("cards") or {}).get("507") == ["KR", "US"])
menu = {m["code"]: m["count"] for m in R.get("menu") or []}
check(f"the country menu is the list's own ({menu})", menu == {"US": 2, "FR": 1, "CA": 1, "NO": 1, "BG": 1})
check(f"country=FR narrows to France ({R.get('fr')})", R.get("fr") == [502])
check(f"europe is every European country ({R.get('europe')})", R.get("europe") == [502, 601, 603])
check(f"america is the USA and Canada ({R.get('america')})", R.get("america") == [501, 503, 507])
check(f"two countries: any of them ({R.get('two')})", R.get("two") == [503, 601])
ranks = [r for _, r in R.get("movie_ranks") or []]
check(f"films are ranked among the films kept, 1 to 4 ({R.get('movie_ranks')})", sorted(ranks) == [1, 2, 3, 4])


# ======================================================================== 2–4: the running server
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
check("the administrator signs in", signed)

SEED = [("movie", 940101, "Harbour Lights", ["US"]), ("movie", 940102, "Les Quais", ["FR"]),
        ("movie", 940103, "Northern Road", ["CA"]), ("show", 940104, "Fjord", ["NO"]),
        ("movie", 940105, "Slipped In", ["CN"])]
IDS = [i for _, i, _, _ in SEED]
con = sqlite3.connect(DB)
made = []
try:
    con.execute(f"DELETE FROM outnow_titles WHERE tmdb_id IN ({','.join('?' * len(IDS))})", IDS)
    try:
        con.executemany("INSERT INTO outnow_titles(kind, tmdb_id, title, year, release_date, reason, poster, backdrop,"
                        " genres, popularity, fetched_at, countries) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        [(k, i, t, TODAY.year, ago(2), "premiere", "/p.jpg", "/b.jpg", '["Drama"]', 50 + n, time.time(),
                          json.dumps(c)) for n, (k, i, t, c) in enumerate(SEED)])
        con.commit()
        seeded = True
    except sqlite3.OperationalError as e:                     # no countries column before 1.32.0
        print(f"  (could not seed: {e})")
        seeded = False
    check("titles with countries can be stored on the running server", seeded)

    print("2. the list, over HTTP")
    c, d = admin("GET", "/api/outnow?when=out")
    ours = {t["tmdb_id"]: t for t in d.get("titles") or [] if t["tmdb_id"] in IDS}
    check(f"the list answers with our titles, not the one from China ({sorted(ours)})",
          c == 200 and set(ours) == {940101, 940102, 940103, 940104})
    check("each carries its countries", (ours.get(940102) or {}).get("countries") == ["FR"])
    check("the answer has a country menu", any(m.get("code") == "FR" for m in d.get("countries") or []))
    for q, want in (("FR", {940102}), ("europe", {940102, 940104}), ("america", {940101, 940103}),
                    ("US,NO", {940101, 940104}), ("fr", {940102})):
        c, d = admin("GET", f"/api/outnow?country={q}")
        got = {t["tmdb_id"] for t in d.get("titles") or [] if t["tmdb_id"] in IDS}
        check(f"country={q} → {sorted(got)}", c == 200 and got == want)
    c, d = admin("GET", "/api/outnow?country=RU")
    det = d.get("detail") if isinstance(d, dict) else None
    check(f"country=RU is refused, naming the countries there are ({c})",
          c == 400 and isinstance(det, dict) and "FR" in (det.get("known") or []) and "RU" not in (det.get("known") or []))
    c, _ = admin("GET", "/api/outnow?country=" + ",".join(["FR"] * 13))
    check(f"more than twelve is refused ({c})", c == 400)

    print("3. keys and devices")

    def key_for(scopes):
        _, k = admin("POST", "/api/admin/assistant-keys", {"name": "country test", "scopes": scopes})
        if k.get("id"):
            made.append(k["id"])
        return k.get("key")

    tk, wk = key_for(["watch", "titles"]), key_for(["watch"])
    c, d = http("GET", "/api/outnow?country=FR", key=tk)
    t = next((x for x in d.get("titles") or [] if x.get("tmdb_id") == 940102), {})
    check(f"a titles key can narrow by country and sees countries ({c}, {t.get('countries')})", c == 200 and t.get("countries") == ["FR"])
    c, d = http("GET", "/api/outnow?country=FR", key=wk)
    t = next((x for x in d.get("titles") or [] if x.get("tmdb_id") == 940102), {})
    check(f"a watch key can narrow too, without the countries ({c}, {sorted(t)})", c == 200 and t and "countries" not in t)
    c, cap = http("GET", "/api/capabilities", key=tk)
    on = ((cap.get("features") or {}).get("out_now") or {})
    check(f"capabilities: out_now version 4, the countries and the groups ({on.get('version')})",
          on.get("version") == 4 and "BG" in (on.get("countries") or []) and "RU" not in (on.get("countries") or [])
          and set((on.get("country_groups") or {})) == {"europe", "america"} and "country" in (on.get("filters") or []))
    wl = ((cap.get("features") or {}).get("web_links") or {})
    check(f"web_links version 5 offers country on #/outnow ({wl.get('version')})",
          wl.get("version") == 5 and "country" in (wl.get("outnow") or []))
    c, pl = admin("GET", "/api/players")
    dev = next(iter((pl or {}).get("players") or []), None)
    if dev:
        c1, _ = admin("POST", f"/api/players/{dev['id']}/command", {"action": "open", "page": "#/outnow?country=FR"})
        c2, _ = admin("POST", f"/api/players/{dev['id']}/command", {"action": "open", "page": "#/outnow?country=RU"})
        check(f"a device can be sent #/outnow?country=FR, not country=RU ({c1}, {c2})", c1 == 200 and c2 == 400)
    else:
        from importlib import import_module
        sys.path.insert(0, str(ROOT / "server"))
        try:
            players = import_module("lenta.players")
            ADMIN = {"id": con.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()[0], "is_admin": 1, "username": "admin"}
            ok = players._page("#/outnow?country=FR", ADMIN) == "#/outnow?country=FR"
            try:
                players._page("#/outnow?country=RU", ADMIN)
                bad = False
            except Exception as e:                            # noqa: BLE001
                bad = getattr(e, "status_code", 0) == 400
            check("a device page #/outnow?country=FR is accepted, country=RU refused", ok and bad)
        except Exception as e:                                # noqa: BLE001
            check(f"a device page with a country is checked ({type(e).__name__}: {e})", False)

    print("4. the page")

    async def run():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            b = await pw.chromium.launch()
            pg = await b.new_page(viewport={"width": 1920, "height": 1080})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            await pg.goto(BASE + "/", wait_until="load")
            await pg.wait_for_timeout(600)
            await pg.click('[data-user="admin"]')
            if await pg.query_selector("#lp"):
                await pg.fill("#lp", "secret123")
                await pg.click("#login button.primary")
            await pg.wait_for_selector(".card, .page", timeout=45000)
            await pg.evaluate("location.hash = '#/outnow'")
            await pg.wait_for_selector("#outnow-grid .card", timeout=20000)
            labels = await pg.evaluate("[...document.querySelectorAll('#on-country option')].map(o => o.textContent.trim())")
            check(f"the toolbar has a Country menu: All countries, USA, Canada, Europe ({labels})",
                  labels == ["All countries", "USA", "Canada", "Europe"])
            await pg.select_option("#on-country", "europe")
            await pg.wait_for_function("location.hash.includes('country=europe')", timeout=5000)
            await pg.wait_for_timeout(1200)
            shown = await pg.evaluate("[...document.querySelectorAll('#outnow-grid .card')].map(c => c.dataset.id || c.getAttribute('href') || '')")
            sub = await pg.evaluate("document.querySelector('.page-sub')?.textContent || ''")
            mine = [s for s in shown if any(str(i) in s for i in IDS)]
            check(f"choosing Europe keeps it in the address and shows Europe's titles ({len(mine)}: {sub.strip()[:80]})",
                  sorted(mine) == sorted(s for s in mine if "940102" in s or "940104" in s) and len(mine) == 2 and "Europe" in sub)
            check("…and the menu still says Europe", await pg.evaluate("document.querySelector('#on-country').value") == "europe")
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
