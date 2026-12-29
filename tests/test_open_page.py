"""A LENTA page opened on any device by a player command (1.26.5).

Vlad, 11 Nov 2026: "it must be visible everywhere — we at LENTA do not differentiate between devices —
our content is playable, displayable and reachable from any device." 1.26.4 gave library links years and
"added in the last N days", but a program could only *play* something on a device (`open` with an item,
a channel or an album); a list reached a screen only where the program opened a browser tab itself. So
"show me the 1980s films" could not land on the television or the phone.

`open` now takes `page`, a LENTA link. This test holds:
  1. the server checks a page before queuing it: only LENTA's own routes, only the parameters each reads,
     only a library or title the account can see — and writes it out again in a fixed form;
  2. the device is handed the page, and the command reports done;
  3. it lands, and shows the narrowed list, on every kind of client LENTA has: a desktop browser, a
     phone, a television in each of its three builds (2023+, 2019–2022, 2017–2018);
  4. a film playing full screen goes to the mini player and keeps playing — it is not stopped;
  5. nothing that worked before changes: `open` with an item still plays it, and the old refusals stand;
     capabilities say what `open` takes and which pages there are, and the contract agrees.
"""
import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get("LENTA_TEST_BASE", "http://127.0.0.1:8597")
DB = Path(os.environ.get("LENTA_TEST_DB", "/tmp/claude-0/intro/data/lenta.db"))
MEDIA = Path("/tmp/claude-0/intro/media-openpage")
LIB = "Open page test films"
DAY = 86400

fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


def http(method, path, body=None, headers=None, opener=None, timeout=30):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with (opener or urllib.request.build_opener()).open(req, timeout=timeout) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except ValueError:
            return e.code, {}
    except Exception:                                   # noqa: BLE001 — a dead server is a red check
        return 0, {}


if BASE.endswith(":8597"):
    subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL)


def session(user):
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    ok = http("POST", "/api/auth/login", {"username": user, "password": "secret123"}, opener=op)[0] == 200
    return ok, (lambda m, p, b=None: http(m, p, b, opener=op))


ok_a, admin = session("admin")
ok_g, guest = session("guest")
check("both accounts sign in", ok_a and ok_g)
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row

# A watch key, as Jarvis has one.
code, made = admin("POST", "/api/admin/assistant-keys", {"name": "open page test", "scopes": ["watch"]})
KEY = made.get("key")
key_id = made.get("id")
check(f"a watch key is made ({code})", bool(KEY))
jarvis = lambda m, p, b=None: http(m, p, b, headers={"Authorization": f"Bearer {KEY}"})      # noqa: E731

# ---- a small films library: three real clips (one to play), years and dates set afterwards
FF = shutil.which("ffmpeg")
shutil.rmtree(MEDIA, ignore_errors=True)
MEDIA.mkdir(parents=True)
FILMS = [("Brass Lantern", 1983, 3), ("Cedar Orbit", 1987, 10), ("Dune Relay", 1995, 2)]
for title, year, _ in FILMS:
    subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=300", "-f", "lavfi",
                    "-i", "sine=f=440:d=300", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                    "-movflags", "+faststart", str(MEDIA / f"{title} ({year}).mp4")], check=True)
for old in con.execute("SELECT id FROM libraries WHERE name = ?", (LIB,)).fetchall():
    admin("DELETE", f"/api/admin/libraries/{old['id']}")
code, lib = admin("POST", "/api/admin/libraries", {"name": LIB, "kind": "movies", "paths": [str(MEDIA)]})
lib_id = lib.get("id")
if lib_id:
    admin("POST", f"/api/admin/libraries/{lib_id}/scan")
ids = {}
for _ in range(90):
    rows = con.execute("SELECT i.id, i.title FROM items i JOIN files f ON f.item_id = i.id "
                       "WHERE i.library_id = ? AND i.kind = 'movie'", (lib_id or 0,)).fetchall()
    if len(rows) == 3:
        ids = {r["title"]: r["id"] for r in rows}
        break
    time.sleep(1)
check(f"the test films are scanned ({sorted(ids)})", len(ids) == 3)
for title, year, days in FILMS:
    if title in ids:
        con.execute("UPDATE items SET year = ?, added_at = ? WHERE id = ?", (year, time.time() - days * DAY, ids[title]))
con.commit()
eighties = {ids.get("Brass Lantern"), ids.get("Cedar Orbit")}
guest_libs = {r["library_id"] for r in con.execute(
    "SELECT library_id FROM user_libraries WHERE user_id = (SELECT id FROM users WHERE username = 'guest')")}

# ---- 5 (part): capabilities and the contract
print("capabilities and contract")
code, cap = jarvis("GET", "/api/capabilities")
feat = (cap or {}).get("features", {}) if isinstance(cap, dict) else {}
pl = feat.get("players", {})
check(f"players is version 3 or later and open takes a page ({pl.get('version')}, {pl.get('open')})",
      (pl.get("version") or 0) >= 3 and "page" in (pl.get("open") or []))
wl = feat.get("web_links", {})
check(f"web_links names every page open may show ({sorted(k for k in wl if k != 'version')})",
      {"home", "library", "item", "search", "pick"} <= set(wl))
contract = json.loads((ROOT / "server/lenta/contract/assistant.json").read_text())
cmd = next((e for e in contract.get("endpoints", []) if e.get("id") == "command"), {})
check("the contract's command takes page", "page" in cmd.get("body", {}).get("properties", {})
      and "page" in cmd.get("actions", {}).get("open", {}).get("needs one of", []))
check("the contract describes the same pages", {"home", "library", "item", "search", "pick"} <= set(contract.get("web_links", {})))

# A device to send to: a page check-in is enough for the server's half.
DEV = "openpagecheck01"
admin("POST", "/api/players/beat", {"device_id": DEV, "name": "Check", "state": "idle"})


def send(**body):
    return jarvis("POST", f"/api/players/{DEV}/command", {"action": "open", **body})


def collect():
    return admin("POST", "/api/players/beat", {"device_id": DEV, "name": "Check", "state": "idle"})[1].get("commands", [])


# ---- 1. the server checks a page
print("1. the server checks a page before it is queued")
collect()
code, r = send(page=f"#/library/{lib_id}?year_from=1980&year_to=1989&sort=year")
got = collect()
check(f"a library page with years is accepted ({code})", code == 200 and bool(r.get("command_id")))
check(f"the device is handed it, as a page ({got})",
      len(got) == 1 and got[0].get("target") == "page"
      and got[0].get("page") == f"#/library/{lib_id}?year_from=1980&year_to=1989&sort=year")
for page in ("#/", f"#/item/{ids.get('Cedar Orbit')}", "#/search?q=brass", f"#/pick?ids={ids.get('Brass Lantern')},{ids.get('Dune Relay')}",
             f"#/library/{lib_id}?added_days=30"):
    code, _ = send(page=page)
    got = collect()
    check(f"accepted and handed over unchanged: {page} ({code})", code == 200 and got and got[0].get("page") == page)
code, _ = send(page=f"  #/library/{lib_id}?genre=Science+Fiction  ")
got = collect()
check(f"written out again in one form ({got and got[0].get('page')})",
      code == 200 and got and got[0].get("page") == f"#/library/{lib_id}?genre=Science+Fiction")
REFUSED = [
    ("https://example.com/", 400), ("javascript:alert(1)", 400), ("#/settings", 400), ("#/admin", 400),
    ("#/play/1", 400), ("/#/library/1", 400), (f"#/library/{lib_id}?evil=1", 400),
    (f"#/library/{lib_id}?sort=year&sort=title", 400), ("#/?q=x", 400), ("#/pick?ids=1;2", 400),
    (f"#/item/{ids.get('Cedar Orbit')}?photo=first", 400), ("#/library/999999", 404), ("#/item/999999999", 404),
    ("#/library/abc", 400), (f"#/search?q={'x' * 300}", 400),
]
for page, want in REFUSED:
    code, r = send(page=page)
    check(f"refused {page[:50]!r} → {code} (want {want})", code == want)
check("nothing refused was queued", collect() == [])
code, _ = jarvis("POST", f"/api/players/{DEV}/command", {"action": "open", "page": "#/", "item_id": 1})
check(f"page and item_id together are refused ({code})", code == 400)
# A library the guest may not see is "not there" for the guest, as everywhere else.
hidden = next((r["id"] for r in con.execute("SELECT id FROM libraries") if guest_libs and r["id"] not in guest_libs), None)
if hidden:
    guest("POST", "/api/players/beat", {"device_id": "guestopenpage1", "name": "G", "state": "idle"})
    code, _ = guest("POST", "/api/players/guestopenpage1/command", {"action": "open", "page": f"#/library/{hidden}"})
    check(f"the guest cannot send a library it may not see ({code})", code == 404)
    allowed = sorted(guest_libs)[0]
    code, _ = guest("POST", "/api/players/guestopenpage1/command", {"action": "open", "page": f"#/library/{allowed}"})
    check(f"…and can send one it may ({code})", code == 200)

# ---- 5 (part): what worked before
print("5. open still does what it did")
code, _ = send(item_id=ids.get("Cedar Orbit"))
got = collect()
check(f"open with an item still plays it ({got})", code == 200 and got and got[0].get("target") == "item"
      and got[0].get("item_id") == ids.get("Cedar Orbit") and "page" not in got[0])
code, _ = jarvis("POST", f"/api/players/{DEV}/command", {"action": "open"})
check(f"open with nothing is refused ({code})", code == 400)
code, _ = send(item_id=999999999)
check(f"open with an unknown item is still 404 ({code})", code == 404)
code, _ = jarvis("POST", "/api/players/nosuchdevice9/command", {"action": "open", "page": "#/"})
check(f"a device that is not there is still 404 ({code})", code == 404)


# ---- 2–4. on every kind of client
CLIENTS = [
    ("desktop browser", "", {"viewport": {"width": 1440, "height": 900}}),
    ("phone", "", {"viewport": {"width": 412, "height": 915}, "is_mobile": True, "has_touch": True}),
    ("television, 2023+", "?tv=1", {"viewport": {"width": 1920, "height": 1080}}),
    ("television, 2019–2022 build", "?tv=1&legacy=2", {"viewport": {"width": 1920, "height": 1080}}),
    ("television, 2017–2018 build", "?tv=1&legacy=1", {"viewport": {"width": 1920, "height": 1080}}),
]


async def last_command(did, cid):
    for _ in range(40):
        players = jarvis("GET", "/api/now-playing")[1].get("players") or []
        me = next((p for p in players if p.get("device_id") == did), {})
        lc = me.get("last_command") or {}
        if lc.get("id") == cid and lc.get("status") in ("done", "failed", "expired"):
            return lc
        await asyncio.sleep(0.5)
    return {}


async def device(pw, label, query, ctx_opts):
    b = await pw.chromium.launch()
    ctx = await b.new_context(**ctx_opts)
    pg = await ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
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
        for _ in range(20):                         # the server knows the device once it has checked in
            if any(p.get("device_id") == did for p in jarvis("GET", "/api/now-playing")[1].get("players") or []):
                break
            await asyncio.sleep(0.5)
        page = f"#/library/{lib_id}?year_from=1980&year_to=1989&sort=year"
        code, r = jarvis("POST", f"/api/players/{did}/command", {"action": "open", "page": page})
        lc = await last_command(did, r.get("command_id"))
        check(f"{label}: the command is done ({code}, {lc.get('status')})", code == 200 and lc.get("status") == "done")
        try:
            await pg.wait_for_function(f"location.hash === {json.dumps(page)}", timeout=10000)
            await pg.wait_for_selector("#narrowed", timeout=15000)
            await pg.wait_for_timeout(600)
        except Exception:                           # noqa: BLE001 — reported by the checks below
            pass
        shown = set(await pg.eval_on_selector_all("#grid [data-id]", "els => els.map(e => Number(e.dataset.id))"))
        sub = (await pg.inner_text(".page-sub")) if await pg.query_selector(".page-sub") else ""
        check(f"{label}: the page is on screen, showing the 1980s films only ({len(shown)}; {sub!r})",
              shown == eighties and "1980–1989" in sub)
        if label == "desktop browser" or label.startswith("television, 2023"):
            # 4. a film playing full screen: it goes to the mini player and goes on playing.
            film = ids.get("Dune Relay")
            await pg.evaluate(f"location.hash = '#/play/{film}'")
            playing = False
            try:
                await pg.wait_for_function("(() => { const v = document.querySelector('.player video');"
                                           " return v && !v.paused && v.currentTime > 1; })()", timeout=40000)
                playing = True
            except Exception:                       # noqa: BLE001
                pass
            check(f"{label}: a film is playing first", playing)
            code, r = jarvis("POST", f"/api/players/{did}/command", {"action": "open", "page": f"#/library/{lib_id}?added_days=5"})
            lc = await last_command(did, r.get("command_id"))
            await pg.wait_for_timeout(2500)
            state = await pg.evaluate("""(() => { const v = document.querySelector('.player video');
                return { hash: location.hash, mini: document.body.classList.contains('mini-player'),
                         paused: v ? v.paused : null, t: v ? v.currentTime : null }; })()""")
            check(f"{label}: the page opens over the film ({lc.get('status')}, {state['hash']})",
                  lc.get("status") == "done" and state["hash"] == f"#/library/{lib_id}?added_days=5")
            check(f"{label}: the film went to the mini player and is still playing ({state})",
                  state["mini"] and state["paused"] is False)
            await pg.evaluate("document.querySelector('.player video')?.pause()")
        check(f"{label}: no script errors ({errors[:2]})", not errors)
    finally:
        await b.close()


async def run():
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        for label, query, opts in CLIENTS:
            try:
                await device(pw, label, query, opts)
            except Exception as e:                  # noqa: BLE001 — one client failing must not hide the rest
                check(f"{label}: ran to the end ({type(e).__name__}: {str(e)[:90]})", False)


print("2–4. on every kind of client")
if lib_id and len(ids) == 3:
    try:
        asyncio.run(run())
    except ImportError:
        check("Playwright is available", False)

# ---- tidy up
if lib_id:
    admin("DELETE", f"/api/admin/libraries/{lib_id}")
if key_id:
    admin("DELETE", f"/api/admin/assistant-keys/{key_id}")
shutil.rmtree(MEDIA, ignore_errors=True)
check("the test library is removed again",
      con.execute("SELECT COUNT(*) FROM libraries WHERE name = ?", (LIB,)).fetchone()[0] == 0)

print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
raise SystemExit(1 if fails else 0)
