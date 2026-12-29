"""What was watched, for Jarvis's key: raw data, with the device (1.26.13).

Vlad, 17 Nov 2026: "which TV Series I watched recently?" — Jarvis had no way to ask LENTA, so it looked at
YouTube. Jarvis asked for an embeddable panel and a list for its key. Vlad, 21:09 and 21:10: "without any
embeddable panels please – you provide raw data to Jarvis, you do not embed to any other device", and "we
need to report devices to Jarvis as well … just the pure data".

So `GET /api/history`: the account's own films and episodes, newest first, with progress, when, and the
name of the device it was watched on. This file holds:
  1. the device: a page sends its name with each progress report, LENTA keeps it with the watch state,
     a later report without one keeps the last name, a long name is trimmed rather than refused, and the
     real player page sends the name set in Settings;
  2. the list: newest first, film/episode with show, season and number, progress, finished titles at
     their full length, `kind` and `limit` narrowing, bad values refused;
  3. whose: only the caller's own account, only libraries it may see;
  4. the key: a `watch` key reads it as ids, numbers and the device; titles only with a `titles` key;
     a key without `watch` is refused; the answer matches the contract's schema exactly;
  5. nothing embedded: LENTA still refuses to be framed by any page.
Needs /tmp/claude-0/intro/uplive.sh. It is an environment dependency, not part of the repo.
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path("/home/claude/lenta")
BASE = "http://127.0.0.1:8597"
DB = Path("/tmp/claude-0/intro/data/lenta.db")
fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


def http(method, path, body=None, headers=None, opener=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with (opener or urllib.request.build_opener()).open(req, timeout=60) as r:
            t = r.read().decode(errors="replace")
            try:
                body = json.loads(t) if t else {}
            except ValueError:                   # a page, not an answer — the headers are what is wanted
                body = {}
            return r.status, body, dict(r.headers)
    except urllib.error.HTTPError as e:
        t = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(t), dict(e.headers)
        except ValueError:
            return e.code, {}, dict(e.headers)
    except Exception:                                # noqa: BLE001 — a dead server is a failed check
        return 0, {}, {}


class Person:
    def __init__(self, user):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        self.ok = self.call("POST", "/api/auth/login", {"username": user, "password": "secret123"})[0] == 200

    def call(self, method, path, body=None):
        c, r, _ = http(method, path, body, opener=self.op)
        return c, r


class Key:
    def __init__(self, key):
        self.key = key or ""

    def call(self, method, path, body=None):
        c, r, _ = http(method, path, body, headers={"Authorization": f"Bearer {self.key}"})
        return c, r


subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL,
               env={k: v for k, v in os.environ.items() if k != "LENTA_DATA_DIR"})
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
admin, guest = Person("admin"), Person("guest")
check("both accounts sign in", admin.ok and guest.ok)
uid = {r["username"]: r["id"] for r in con.execute("SELECT id, username FROM users")}

# ---- a library made for this test, removed after ----------------------------------------------------
NAME = "History test (temporary)"
CLIPS = Path(tempfile.mkdtemp(prefix="lenta-history-"))


def tidy():
    for r in con.execute("SELECT id FROM libraries WHERE name = ?", (NAME,)).fetchall():
        con.execute("DELETE FROM watch_state WHERE item_id IN (SELECT id FROM items WHERE library_id = ?)", (r["id"],))
        con.execute("DELETE FROM files WHERE library_id = ?", (r["id"],))
        con.execute("DELETE FROM items WHERE library_id = ?", (r["id"],))
        con.execute("DELETE FROM libraries WHERE id = ?", (r["id"],))
    con.commit()


tidy()
lib = con.execute("INSERT INTO libraries(name, kind, paths) VALUES(?, 'shows', '[]')", (NAME,)).lastrowid
made = {}


def item(key, title, kind, parent=None, season=None, number=None, year=None, file=True):
    iid = con.execute(
        "INSERT INTO items(library_id, kind, parent_id, key, title, sort_title, year, extra, parent_index, "
        "index_number, added_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (lib, kind, parent, f"histtest:{key}", title, title, year, "{}", season, number, time.time())).lastrowid
    if file:
        p = CLIPS / f"{key}.mp4"
        p.write_bytes(b"")
        con.execute("INSERT INTO files(item_id, library_id, path) VALUES(?,?,?)", (iid, lib, str(p)))
    made[key] = iid
    return iid


item("film", "Zorbulon Rising", "movie", year=2021)
show = item("show", "The Quillmore Files", "show", year=2019, file=False)
season = item("s2", "Season 2", "season", parent=show, season=2, file=False)
item("e3", "The Third One", "episode", parent=season, season=2, number=3)
item("e4", "The Fourth One", "episode", parent=season, season=2, number=4)
item("book", "A Book Nobody Asked For", "book")
con.commit()
# guest must be able to see this library for section 3's "only your own" to mean anything
had = con.execute("SELECT library_id FROM user_libraries WHERE user_id = ?", (uid["guest"],)).fetchall() \
    if con.execute("SELECT name FROM sqlite_master WHERE name = 'user_libraries'").fetchone() else None
if had is not None:
    con.execute("INSERT OR IGNORE INTO user_libraries(user_id, library_id) VALUES(?, ?)", (uid["guest"], lib))
    con.commit()


def progress(who, key, pos, dur, device=None, state="paused"):
    body = {"item_id": made[key], "position": pos, "duration": dur, "state": state}
    if device is not None:
        body["device"] = device
    return who.call("POST", "/api/progress", body)


def stored(key, user="admin"):
    r = con.execute("SELECT device, position, completed FROM watch_state WHERE user_id = ? AND item_id = ?",
                    (uid[user], made[key])).fetchone()
    return dict(r) if r else {}


# ---------------------------------------------------------------------------------------------------
print("1. the device")
code, _ = progress(admin, "film", 300, 6000, device="Living room TV")
check(f"a progress report with a device name is taken ({code})", code == 200)
check(f"…and the name is kept with the watch state ({stored('film')})", stored("film").get("device") == "Living room TV")
time.sleep(1.1)
progress(admin, "film", 400, 6000)
check(f"a later report with no name keeps the last one ({stored('film').get('device')})",
      stored("film").get("device") == "Living room TV" and stored("film").get("position") == 400)
time.sleep(1.1)
code, _ = progress(admin, "e3", 600, 1300, device="x" * 70)
check(f"a name longer than 40 is trimmed, not refused ({code}, {len(stored('e3').get('device') or '')})",
      code == 200 and stored("e3").get("device") == "x" * 40)
time.sleep(1.1)
progress(admin, "e3", 1290, 1300, device="Vlad's phone")          # finished: past the end credits
check(f"a finished episode keeps its device ({stored('e3')})",
      stored("e3").get("completed") == 1 and stored("e3").get("device") == "Vlad's phone")
time.sleep(1.1)
progress(admin, "e4", 120, 1300, device="Office PC")
time.sleep(1.1)
progress(admin, "book", 50, 9000, device="Office PC")
src = (ROOT / "web/js/player.js").read_text()
check("the player page sends its device name with every report", "device: (() => { try { return deviceName();" in src)

# ---------------------------------------------------------------------------------------------------
print("\n2. the list")
code, h = admin.call("GET", "/api/history")
mine = [x for x in (h.get("items") or []) if x.get("item_id") in made.values()]
check(f"answers ({code})", code == 200 and isinstance(h.get("items"), list))
order = [x["item_id"] for x in mine]
check(f"newest first: e4, e3, film ({order})", order == [made["e4"], made["e3"], made["film"]])
check("a book is not a film or an episode, and is left out", made["book"] not in order)
e3 = next((x for x in mine if x["item_id"] == made["e3"]), {})
check(f"an episode carries its show, season and number ({e3})",
      e3.get("kind") == "episode" and e3.get("show_id") == show and e3.get("season") == 2 and e3.get("episode") == 3)
check(f"a finished episode is at its full length and says so ({e3.get('position_s')}, {e3.get('completed')})",
      e3.get("completed") is True and e3.get("position_s") == 1300.0 and e3.get("duration_s") == 1300.0)
film = next((x for x in mine if x["item_id"] == made["film"]), {})
check(f"a film: how far in, of how long, on which device ({film})",
      film.get("kind") == "film" and film.get("show_id") is None and film.get("position_s") == 400.0
      and film.get("duration_s") == 6000.0 and film.get("device") == "Living room TV" and film.get("completed") is False)
check(f"when, as a time ({film.get('watched_at')})",
      isinstance(film.get("watched_at"), int) and abs(film["watched_at"] - time.time()) < 120)
code, h = admin.call("GET", "/api/history?kind=film")
check(f"kind=film: films only ({code})", code == 200 and all(x["kind"] == "film" for x in h.get("items", []))
      and made["film"] in [x["item_id"] for x in h.get("items", [])])
code, h = admin.call("GET", "/api/history?kind=show")
check("kind=show: episodes only", code == 200 and all(x["kind"] == "episode" for x in h.get("items", []))
      and made["e4"] in [x["item_id"] for x in h.get("items", [])])
code, h = admin.call("GET", "/api/history?limit=1")
check(f"limit=1: just the newest ({[x['item_id'] for x in h.get('items', [])]})",
      code == 200 and [x["item_id"] for x in h.get("items", [])] == [made["e4"]])
for bad in ("kind=song", "limit=0", "limit=51"):
    check(f"{bad} is refused ({admin.call('GET', '/api/history?' + bad)[0]})",
          admin.call("GET", "/api/history?" + bad)[0] in (400, 422))
old = con.execute("SELECT 1 FROM watch_state w JOIN items i ON i.id = w.item_id WHERE w.user_id = ? "
                  "AND w.device IS NULL AND i.kind IN ('movie','episode') AND w.updated_at IS NOT NULL", (uid["admin"],)).fetchone()
if old:
    code, h = admin.call("GET", "/api/history?limit=50")
    check("a title watched before 1.26.13 is still listed, with no device",
          any(x["device"] is None for x in h.get("items", [])))

# ---------------------------------------------------------------------------------------------------
print("\n3. whose")
code, h = guest.call("GET", "/api/history?limit=50")
check(f"another account sees none of this account's history ({code})",
      code == 200 and not set(made.values()) & {x["item_id"] for x in h.get("items", [])})
if had is not None:
    progress(guest, "e4", 60, 1300, device="Guest tablet")
    code, h = guest.call("GET", "/api/history?limit=50")
    g = [x for x in h.get("items", []) if x["item_id"] == made["e4"]]
    check(f"…and its own shows with its own device ({g})", len(g) == 1 and g[0]["device"] == "Guest tablet")
    con.execute("DELETE FROM user_libraries WHERE user_id = ? AND library_id = ?", (uid["guest"], lib))
    con.commit()
    code, h = guest.call("GET", "/api/history?limit=50")
    check("a library the account may no longer see drops out of its history",
          made["e4"] not in [x["item_id"] for x in h.get("items", [])])
code, h = admin.call("GET", "/api/history?limit=50")
check("the admin's own entry for e4 is untouched by the guest's",
      next((x for x in h.get("items", []) if x["item_id"] == made["e4"]), {}).get("device") == "Office PC")

# ---------------------------------------------------------------------------------------------------
print("\n4. the key")
keys = []


def make(scopes):
    code, r = admin.call("POST", "/api/admin/assistant-keys", {"name": "history test", "scopes": scopes})
    if r.get("id"):
        keys.append(r["id"])
    return Key(r.get("key"))


watch, titled, lib_only = make(["watch"]), make(["watch", "titles"]), make(["library"])
code, h = watch.call("GET", "/api/history")
w = [x for x in h.get("items", []) if x["item_id"] in made.values()]
check(f"a watch key reads the history ({code}, {len(w)})", code == 200 and len(w) == 3)
check(f"…as ids, numbers, times and the device — no title ({sorted(w[0]) if w else None})",
      bool(w) and all("title" not in x and "year" not in x and "episode_title" not in x for x in w)
      and w[0].get("device") == "Office PC")
text = json.dumps(h, ensure_ascii=False)
check("no title of this library anywhere in that answer",
      not any(t in text for t in ("Zorbulon", "Quillmore", "The Third One", "The Fourth One")))
code, h = titled.call("GET", "/api/history")
t = {x["item_id"]: x for x in h.get("items", [])}
check(f"a titles key gets the film's title and year ({t.get(made['film'], {}).get('title')}, "
      f"{t.get(made['film'], {}).get('year')})",
      t.get(made["film"], {}).get("title") == "Zorbulon Rising" and t.get(made["film"], {}).get("year") == 2021)
check(f"…and an episode's show and own title ({t.get(made['e3'], {}).get('title')}, "
      f"{t.get(made['e3'], {}).get('episode_title')})",
      t.get(made["e3"], {}).get("title") == "The Quillmore Files"
      and t.get(made["e3"], {}).get("episode_title") == "The Third One")
code, _ = lib_only.call("GET", "/api/history")
check(f"a key without `watch` is refused ({code})", code == 403)
code, caps = watch.call("GET", "/api/capabilities")
hf = ((caps or {}).get("features") or {}).get("history") or {}
check(f"capabilities name it: history version 1, with the device ({hf})",
      hf.get("version") == 1 and hf.get("device") is True and hf.get("limit_max") == 50)
contract = json.loads((ROOT / "server/lenta/contract/assistant.json").read_text())
ep = next((e for e in contract["endpoints"] if e["path"] == "/api/history"), None)
check("the contract describes /api/history in the watch scope", bool(ep) and ep.get("scope") == "watch")
try:
    import jsonschema
    if not ep:
        raise LookupError("no /api/history in the contract")
    schema = {**ep["response"], "$defs": contract.get("$defs", {})}
    for name, k in (("watch", watch), ("titles", titled)):
        _, a = k.call("GET", "/api/history?limit=50")
        try:
            jsonschema.validate(a, schema)
            check(f"the {name} key's answer matches the contract's schema", True)
        except jsonschema.ValidationError as e:
            check(f"the {name} key's answer matches the contract's schema ({e.message[:120]})", False)
except ImportError:
    print("  skip  jsonschema is not installed — schema not checked")
except LookupError as e:
    check(f"the answers match the contract's schema ({e})", False)
for k in keys:
    admin.call("DELETE", f"/api/admin/assistant-keys/{k}")

# ---------------------------------------------------------------------------------------------------
print("\n5. nothing embedded")
code, _, hdr = http("GET", "/")
csp = hdr.get("Content-Security-Policy") or hdr.get("content-security-policy") or ""
check(f"LENTA still refuses to be put in any page's frame ({'frame-ancestors' in csp})", "frame-ancestors 'none'" in csp)

# ---- the real player page sends the name it was given ----------------------------------------------
print("\n6. the player page")
row = con.execute("SELECT i.id FROM items i JOIN files f ON f.item_id = i.id WHERE i.kind = 'movie' "
                  "AND f.path NOT LIKE ? ORDER BY i.id LIMIT 1", (str(CLIPS) + "%",)).fetchone()
try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None
if row and async_playwright:
    fid = row["id"]
    keep = con.execute("SELECT * FROM watch_state WHERE user_id = ? AND item_id = ?", (uid["admin"], fid)).fetchone()
    keep = dict(keep) if keep else None

    async def page():
        async with async_playwright() as p:
            b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
            ctx = await b.new_context(viewport={"width": 1280, "height": 720})
            await ctx.add_init_script("try { localStorage.setItem('lenta.deviceName', 'Test bedroom TV'); } catch (e) {}")
            pg = await ctx.new_page()
            await pg.goto(BASE + "/", wait_until="load")
            await pg.click('[data-user="admin"]')
            await pg.fill("#lp", "secret123")
            await pg.click("#login button.primary")
            await pg.wait_for_timeout(2000)
            await pg.evaluate(f"location.hash = '#/play/{fid}'")
            got = None
            for _ in range(60):
                await asyncio.sleep(0.5)
                r = con.execute("SELECT device FROM watch_state WHERE user_id = ? AND item_id = ? AND updated_at > ?",
                                (uid["admin"], fid, start)).fetchone()
                if r and r["device"]:
                    got = r["device"]
                    break
                if _ % 8 == 7:
                    await pg.evaluate("document.querySelector('#pv') && document.querySelector('#pv').play()")
            await b.close()
            return got

    start = time.time()
    try:
        got = asyncio.run(page())
    except Exception as e:                       # noqa: BLE001
        got = f"(browser stopped: {e})"
    check(f"playing a film in the browser stores the device name set in Settings ({got})", got == "Test bedroom TV")
    con.execute("DELETE FROM watch_state WHERE user_id = ? AND item_id = ?", (uid["admin"], fid))
    if keep:
        cols = ",".join(keep)
        con.execute(f"INSERT INTO watch_state({cols}) VALUES({','.join('?' * len(keep))})", tuple(keep.values()))
    con.commit()
else:
    print("  skip  no fixture film with a file, or no Playwright")

tidy()
con.close()
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
raise SystemExit(1 if fails else 0)
