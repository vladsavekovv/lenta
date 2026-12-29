"""Library links narrowed by years and by "added in the last N days" (1.26.4).

Jarvis, 11 Nov 2026: Vlad asked "open LENTA, search by year and show me the list of the movies" and "show
me all new movies uploaded to LENTA in the last month", and Jarvis had to answer "I can't". Jarvis never
sees titles, so the list has to be LENTA's own page; and a library page could be sorted by year or by
date added, but not cut down to a range of years or to the last few weeks.

This test builds a small library of invented films (removed afterwards) and holds:
  1. the list endpoint: `year_from`/`year_to` keep exactly the titles inside the range (a title with no
     year left out), `added_days` exactly the titles added that recently, and they combine with `genre`,
     `filter` and `sort`; `total` counts what fits; wrong values are refused;
  2. `/api/find` takes `added_days` too: `matches` counts exactly what fits, a random pick never leaves
     it, and nothing fitting is `matches: 0`;
  3. capabilities name `added_days` and the link parameters, and the link parameters named there are
     exactly the ones the page reads;
  4. the page, in a real browser: a link with each parameter shows exactly what fits, the heading says
     what it is narrowed by, "Show all" goes back keeping the sort, and a link with a nonsense value
     shows the library rather than an error;
  5. nothing that worked before changes: the same requests and links without the new parameters give
     the same answers they gave before this test touched anything.
"""
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get("LENTA_TEST_BASE", "http://127.0.0.1:8597")
DB = Path(os.environ.get("LENTA_TEST_DB", "/tmp/claude-0/intro/data/lenta.db"))
LIB = "Web link test films"
CLIPS = Path(tempfile.mkdtemp(prefix="lenta-links-"))
DAY = 86400

fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


class Client:
    def __init__(self, user, password="secret123"):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        self.ok = self.call("POST", "/api/auth/login", {"username": user, "password": password})[0] == 200

    def call(self, method, path, body=None):
        req = urllib.request.Request(BASE + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with self.op.open(req, timeout=30) as r:
                raw = r.read().decode()
                return r.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode() or "{}")
            except ValueError:
                return e.code, {}
        except Exception:                               # noqa: BLE001 — a dead server is a red check
            return 0, {}

    def get(self, path, **params):
        return self.call("GET", path + ("?" + urllib.parse.urlencode(params) if params else ""))


if BASE.endswith(":8597"):
    subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL)

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
admin = Client("admin")
check("the administrator signs in", admin.ok)

# ---- 5, before: what existing requests answer before anything is added
libs = admin.get("/api/libraries")[1] or []
first_movies = next((l["id"] for l in libs if isinstance(l, dict) and l.get("kind") == "movies"), None)
OLD = [dict(sort="added"), dict(sort="year"), dict(sort="title", filter="unwatched"), dict(sort="rating", limit=500)]
before_items = [admin.get(f"/api/libraries/{first_movies}/items", **p) for p in OLD] if first_movies else []
OLD_FIND = [dict(q="", random=1, kind="film", year_from=1980, year_to=1989), dict(q="zzzz no such film"),
            dict(q="", kind="any", unwatched=1)]
before_find = [admin.get("/api/find", **p) for p in OLD_FIND]


def tidy():
    con.execute("DELETE FROM files WHERE library_id IN (SELECT id FROM libraries WHERE name = ?)", (LIB,))
    con.execute("DELETE FROM items WHERE library_id IN (SELECT id FROM libraries WHERE name = ?)", (LIB,))
    con.execute("DELETE FROM libraries WHERE name = ?", (LIB,))
    con.commit()


tidy()
lib = con.execute("INSERT INTO libraries(name, kind, paths) VALUES(?, 'movies', '[]')", (LIB,)).lastrowid
made = {}
now = time.time()


def film(key, title, year, genres, days_ago):
    iid = con.execute(
        "INSERT INTO items(library_id, kind, key, title, sort_title, year, genres, extra, added_at) "
        "VALUES(?, 'movie', ?, ?, ?, ?, ?, ?, ?)",
        (lib, f"linktest:{key}", title, title, year, json.dumps(genres), json.dumps({"parsed_title": title}),
         now - days_ago * DAY)).lastrowid
    path = CLIPS / f"{key}.mp4"
    path.write_bytes(b"")
    con.execute("INSERT INTO files(item_id, library_id, path) VALUES(?,?,?)", (iid, lib, str(path)))
    made[key] = iid


#     key   title              year  genres          added (days ago)
film("f1", "Amber Causeway",   1981, ["Drama"],       400)
film("f2", "Quiet Furnace",    1985, ["Comedy"],        3)
film("f3", "Lantern Choir",    1989, ["Drama"],        20)
film("f4", "Hollow Regatta",   1990, ["Drama"],         1)   # just outside the 1980s, added yesterday
film("f5", "Marble Tide",      1979, ["Drama"],       200)   # just outside the 1980s
film("f6", "Unknown Year",     None, ["Drama"],         5)   # no year: out of any year range
film("f7", "Pewter Coast",     2003, ["Animation"],    45)   # added 45 days ago: outside 30
film("f8", "Saffron Gauge",    1984, ["Drama"],        29)
con.commit()
check(f"a library of invented films, made for this test ({len(made)})", len(made) == 8)
name = {v: k for k, v in made.items()}


def listed(**params):
    code, r = admin.get(f"/api/libraries/{lib}/items", limit=500, **params)
    items = r.get("items") if isinstance(r, dict) else None
    return code, {name.get(i.get("id")) for i in (items or [])}, (r.get("total") if isinstance(r, dict) else None), r


# ---- 1. the list endpoint
print("1. the library list")
code, got, total, _ = listed(year_from=1980, year_to=1989)
want = {"f1", "f2", "f3", "f8"}
check(f"1980–1989 is exactly the four films inside it ({code}, {sorted(got)})", code == 200 and got == want)
check(f"total counts what fits ({total})", total == 4)
code, got, _, _ = listed(year_from=1990)
check(f"from 1990 on: 1990 and 2003, the film with no year left out ({sorted(got)})", got == {"f4", "f7"})
code, got, _, _ = listed(year_to=1979)
check(f"up to 1979: the 1979 film only ({sorted(got)})", got == {"f5"})
code, got, total, _ = listed(added_days=30)
want = {"f2", "f3", "f4", "f6", "f8"}
check(f"added in the last 30 days is exactly those ({sorted(got)})", got == want and total == 5)
code, got, _, _ = listed(added_days=2)
check(f"added in the last 2 days: yesterday's only ({sorted(got)})", got == {"f4"})
code, got, _, _ = listed(year_from=1980, year_to=1989, added_days=30)
check(f"both together: the 1980s films added this month ({sorted(got)})", got == {"f2", "f3", "f8"})
code, got, _, _ = listed(year_from=1980, year_to=1989, genre="Drama")
check(f"with a genre ({sorted(got)})", got == {"f1", "f3", "f8"})
code, _, _, r = listed(year_from=1980, year_to=1989, sort="year")
order = [name.get(i["id"]) for i in (r.get("items") or [])] if isinstance(r, dict) else []
check(f"with sort=year, newest year first ({order})", order == ["f3", "f2", "f8", "f1"])
code, _, _, r = listed(added_days=30, sort="added")
order = [name.get(i["id"]) for i in (r.get("items") or [])] if isinstance(r, dict) else []
check(f"with sort=added, newest first ({order})", order == ["f4", "f2", "f6", "f3", "f8"])
code, got, _, _ = listed(added_days=30, filter="unwatched")
check(f"with filter=unwatched (nothing here is watched) ({sorted(got)})", got == {"f2", "f3", "f4", "f6", "f8"})
for bad in (dict(year_from=1990, year_to=1980), dict(year_from="abc"), dict(year_from=1500),
            dict(added_days=0), dict(added_days=-3), dict(added_days=99999)):
    code, _, _, _ = listed(**bad)
    check(f"refused, not ignored: {bad} → {code}", code in (400, 422))

# ---- 2. /api/find added_days
print("2. /api/find added_days")
code, r = admin.get("/api/find", q="", random=1, kind="film", library=lib, added_days=30)
check(f"matches counts exactly what fits ({code}, {r.get('matches')})", code == 200 and r.get("matches") == 5)
seen = set()
for _ in range(40):
    code, r = admin.get("/api/find", q="", random=1, kind="film", library=lib, added_days=30)
    seen.add(name.get(r.get("item_id")))
check(f"40 random picks never leave the last 30 days ({sorted(x or '?' for x in seen)})",
      seen <= {"f2", "f3", "f4", "f6", "f8"} and len(seen) >= 2)
code, r = admin.get("/api/find", q="", random=1, kind="film", library=lib, added_days=30, year_from=1980,
                    year_to=1989)
check(f"with years too: 3 fit ({r.get('matches')})", r.get("matches") == 3)
code, r = admin.get("/api/find", q="", random=1, kind="film", library=lib, added_days=2, year_to=1980)
check(f"nothing fitting is matches 0 and no id ({r.get('matches')}, {r.get('item_id')})",
      code == 200 and r.get("matches") == 0 and r.get("item_id") is None)
for bad in (0, -1, 40000, "x"):
    code, _ = admin.get("/api/find", q="", random=1, kind="film", added_days=bad)
    check(f"added_days={bad!r} refused ({code})", code in (400, 422))

# ---- 3. capabilities
print("3. capabilities")
code, cap = admin.get("/api/capabilities")
f = (cap or {}).get("features", {}) if isinstance(cap, dict) else {}
check(f"find lists added_days ({f.get('find', {}).get('filters')})", "added_days" in f.get("find", {}).get("filters", []))
check(f"find's version rose to 4 or later ({f.get('find', {}).get('version')})", (f.get("find", {}).get("version") or 0) >= 4)
links = f.get("web_links", {}).get("library", [])
check(f"web_links names the library link parameters ({links})",
      set(links) == {"sort", "genre", "filter", "year_from", "year_to", "added_days"})
views = (ROOT / "web/js/views.js").read_text()
body = views[views.find("async function library(id, q)"):views.find("\nasync function", views.find("async function library(id, q)") + 10)]
helper = views[views.find("function linkNarrowing("):views.find("async function library(id, q)")]
read = (set(re.findall(r"q\.get\('([a-z_]+)'\)", body + helper))
        | set(re.findall(r"whole\('([a-z_]+)'", helper))) - {"q"}
check(f"…and they are exactly what the page reads ({sorted(read)})", read == set(links))
contract = json.loads((ROOT / "server/lenta/contract/assistant.json").read_text())
described = set(contract.get("web_links", {}).get("library", {}).get("params", {}))
check(f"the contract describes the library link with the same parameters ({sorted(described)})",
      bool(links) and described == set(links))

# ---- 4. the page
print("4. the page, in a browser")
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
    check("Playwright is available", False)

def browser_checks():
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        page = br.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(BASE, wait_until="load")
        page.wait_for_timeout(400)
        page.click('[data-user="admin"]')
        if page.query_selector("#lp"):
            page.fill("#lp", "secret123")
            page.click("#login button.primary")
        page.wait_for_selector(".card", timeout=45000)

        def show(link):
            page.goto(f"{BASE}/#/library/{lib}{link}", wait_until="load")
            page.wait_for_selector(".page-sub", timeout=30000)
            page.wait_for_timeout(700)
            ids = page.eval_on_selector_all("#grid [data-id]", "els => els.map(e => Number(e.dataset.id))")
            sub = page.inner_text(".page-sub")
            return {name.get(i) for i in ids}, sub, page.query_selector(".empty h3")

        got, sub, _ = show("")
        check(f"the plain link shows all eight ({len(got)}; {sub!r})", got == set(made))
        check("…and says nothing about narrowing", "narrowed" not in (page.content() or "") or not page.query_selector("#narrowed"))
        got, sub, _ = show("?year_from=1980&year_to=1989&sort=year")
        check(f"1980–1989 shows exactly the four ({sorted(got)})", got == {"f1", "f2", "f3", "f8"})
        check(f"…and the heading says so ({sub!r})", "4 movies" in sub and "1980–1989" in sub)
        link = page.query_selector("#narrowed-clear")            # absent on an older page: a red check, not a crash
        clear = (link.get_attribute("href") if link else "") or ""
        check(f"Show all goes back to the library, keeping the sort ({clear})",
              clear == f"#/library/{lib}?sort=year")
        if link:
            link.click()
            page.wait_for_timeout(900)
        ids = page.eval_on_selector_all("#grid [data-id]", "els => els.map(e => Number(e.dataset.id))")
        check(f"…and pressing it shows all eight again ({len(ids)})", {name.get(i) for i in ids} == set(made))
        got, sub, _ = show("?added_days=30&sort=added")
        check(f"added_days=30 shows exactly the five ({sorted(got)})", got == {"f2", "f3", "f4", "f6", "f8"})
        check(f"…and the heading says 'added in the last 30 days' ({sub!r})", "added in the last 30 days" in sub)
        got, sub, _ = show("?year_from=1980&year_to=1989&added_days=30")
        check(f"both together: three ({sorted(got)}; {sub!r})", got == {"f2", "f3", "f8"}
              and "1980–1989" in sub and "30 days" in sub)
        got, sub, _ = show("?year_from=1980&year_to=1989&genre=Comedy")
        check(f"with a genre in the link ({sorted(got)})", got == {"f2"})
        got, sub, empty = show("?added_days=2&year_to=1979")
        check(f"nothing fitting says 'with these filters' ({empty and empty.inner_text()!r})",
              not got and empty is not None and "with these filters" in empty.inner_text())
        got, sub, _ = show("?year_from=abc&added_days=0&year_to=1980x")
        check(f"nonsense values are ignored: the whole library, no error ({len(got)}; {sub!r})",
              got == set(made) and "Show all" not in sub)
        got, sub, _ = show("?year_from=1990&year_to=1980")
        check(f"years the wrong way round are ignored ({len(got)})", got == set(made))
        got, sub, _ = show("?year_from=1980&year_to=1989")    # drawn, and its heading read, before the sort changes
        page.select_option("#sort", "title")
        page.wait_for_timeout(900)
        check(f"changing the sort keeps the narrowing ({page.evaluate('location.hash')})",
              "year_from=1980" in page.evaluate("location.hash") and "sort=title" in page.evaluate("location.hash"))
        check(f"no script errors on any of it ({errors[:2]})", not errors)

        # 5. the older links on the real library show what they showed
        if first_movies:
            for p in ("?sort=year", "?sort=added&filter=unwatched"):
                page.goto(f"{BASE}/#/library/{first_movies}{p}", wait_until="load")
                page.wait_for_selector(".page-sub", timeout=30000)
                page.wait_for_timeout(700)
                sub = page.inner_text(".page-sub")
                code, r = admin.get(f"/api/libraries/{first_movies}/items",
                                    **dict(urllib.parse.parse_qsl(p[1:])))
                check(f"old link {p} on the real library: heading count is the list's ({sub!r}, {r.get('total')})",
                      sub.startswith(f"{r.get('total')} ") and "Show all" not in sub)
        br.close()


if sync_playwright:
    try:
        browser_checks()
    except Exception as e:                              # noqa: BLE001 — reported, and the library still removed
        check(f"the browser part ran to the end ({type(e).__name__}: {str(e)[:80]})", False)

tidy()

# ---- 5. nothing that worked before changes
print("5. nothing that worked before changes")
if first_movies:
    after_items = [admin.get(f"/api/libraries/{first_movies}/items", **p) for p in OLD]
    for p, b, a in zip(OLD, before_items, after_items):
        same = b[0] == a[0] == 200 and b[1].get("total") == a[1].get("total") and \
            [i["id"] for i in b[1].get("items", [])] == [i["id"] for i in a[1].get("items", [])]
        if p.get("sort") == "random":
            same = b[0] == a[0]
        check(f"library list {p}: same answer as before ({b[1].get('total')} / {a[1].get('total')})", same)
else:
    check("the fixture has a movies library to compare", False)
after_find = [admin.get("/api/find", **p) for p in OLD_FIND]
for p, b, a in zip(OLD_FIND, before_find, after_find):
    # A request with no words but a filter picks at random (as it did before 1.26.4), so only the count
    # can be compared; a request with words must give the same id.
    keep = ("matches", "ambiguous") if p.get("random") or not p.get("q") else ("item_id", "matches", "ambiguous", "candidate_ids")
    check(f"find {p}: same answer as before", b[0] == a[0] and all(b[1].get(k) == a[1].get(k) for k in keep))
check("the test library is gone again",
      con.execute("SELECT COUNT(*) FROM libraries WHERE name = ?", (LIB,)).fetchone()[0] == 0)

print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
raise SystemExit(1 if fails else 0)
