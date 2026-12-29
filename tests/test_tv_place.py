"""LENTA with a remote: never losing the viewer, and as quick at the bottom of a page as at the top (1.35.0).

Going into a film and back used to land at the top of Home or of the library; one Back on Home closed the app from
five rows down; a film opened with the ring on "Minimize player"; four presses of ▶ asked for the same ten
seconds four times; a television left on an error page stayed on it after the server had come back; and a library
kept every title it had ever shown. Runs a server of its own (tests/shelf.py), with nine hundred films added.
Every arrow, OK and Back here is a key press, and all three clients are gone through.
"""
import asyncio
import gzip
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shelf                                                                  # noqa: E402

fails = []


def check(name, ok, more=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({more})' if more != '' and not ok else ''}")
    if not ok:
        fails.append(name)


srv = shelf.Server()
admin = srv.admin
now = time.time()
import sqlite3                                                                # noqa: E402
con = sqlite3.connect(Path(shelf.DATA) / "lenta.db", timeout=20)
with con:
    for n in range(900):
        con.execute("INSERT INTO items (library_id, kind, key, title, sort_title, year, rating, genres, matched, added_at, updated_at, backdrop, poster, runtime, extra) "
                    "VALUES (2,'movie',?,?,?,1990,6,'[\"Drama\"]',1,?,?,?,?,100,'{}')",
                    (f"movie:bout{n}", f"Bout {n:03d}", f"Bout {n:03d}", now - 8e6 + n, now, f"tmdb:/b{n}.jpg", f"tmdb:/p{n}.jpg"))
        i = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.execute("INSERT INTO files (item_id, library_id, path, size, mtime, duration, added_at) VALUES (?,2,?,1,1,6000,?)", (i, f"/shelf/b{n}.mkv", now))
    con.execute("UPDATE items SET backdrop='tmdb:' || backdrop, poster='tmdb:' || poster WHERE backdrop LIKE '/%'")
con.close()

ROWS = [{"id": f"c-r{n}", "title": f"Row {n}", "libs": [1, 2], "rule": "genre", "genre": g} for n, g in
        enumerate(["Drama", "Comedy", "Action", "Horror", "Family", "Thriller", "Science Fiction", "Drama", "Comedy", "Horror"])]
THEMED = {"id": "c-xmas", "title": "Holiday Wonderland", "libs": [1, 2, 3, 4], "rule": "themed",
          "themed": {"theme": "christmas", "auto": True, "when": "always", "text": "Words.", "pick": []}}
admin("PUT", "/api/me/prefs", {"theme": "hbo", "library_zoom": "4",
      "home_sections": json.dumps({"custom": [THEMED, *ROWS]}), "home_row_order": json.dumps(["recent-1", "c-xmas", *(r["id"] for r in ROWS), "recent-2"])})

PNG = __import__("base64").b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
KEY = {"D": "ArrowDown", "U": "ArrowUp", "L": "ArrowLeft", "R": "ArrowRight", "O": "Enter", "B": "Backspace"}
# what has the ring, and where on the screen it is
RING = """(() => { const a = document.activeElement; if (!a || a === document.body) return { on: '', top: 0, left: 0, y: Math.round(scrollY), hash: location.hash };
  const r = a.getBoundingClientRect(), card = a.closest('.card'), row = a.closest('.row');
  return { on: (card ? 'card ' + (card.dataset.id || a.getAttribute('href')) : a.id ? '#' + a.id : (a.getAttribute('aria-label') || a.textContent || a.tagName).trim().slice(0, 40)),
    row: row ? row.getAttribute('aria-label') : null, rail: !!a.closest('.rail'), top: Math.round(r.top), left: Math.round(r.left), right: Math.round(r.right), y: Math.round(scrollY), hash: location.hash }; })()"""
CLIENTS = [("2017-18", "&legacy=1"), ("2019-22", "&legacy=2"), ("2023 on", "&legacy=0")]
# An engine of 2017 to 2021: no lazy pictures of its own.
NO_LAZY = "delete HTMLImageElement.prototype.loading;"


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def tv(path="", q="", init="", app=False):
            ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
            if init:
                await ctx.add_init_script(init)
            await ctx.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
            page = await ctx.new_page()
            page.errs, page.pics = [], set()

            async def picture(route):
                page.pics.add(route.request.url)
                await route.fulfill(content_type="image/png", body=PNG)
            await page.route("**/api/img/**", picture)
            page.on("pageerror", lambda e: page.errs.append(str(e)))
            await page.goto(f"{srv.base}/?tv=1{'&tvapp=1' if app else ''}{q}#/{path}")
            await page.wait_for_selector(".card, .d-hero, .settings, .empty", timeout=20000)
            await page.wait_for_timeout(900)
            return page

        async def keys(page, s, wait=130):
            for k in s.split():
                await page.keyboard.press(KEY[k])
                await page.wait_for_timeout(wait)

        async def ring(page):
            return await page.evaluate(RING)

        for name, q in CLIENTS:
            print(f"\n1. {name}: back is back to where you were")
            for what, path, walk in (("Home, five rows down and three along", "", "D D D D D R R R"),
                                     ("Home, in the themed section", "", "D D R R R"),
                                     ("a library, twenty rows down", "library/2", "D " * 20 + "R R"),
                                     ("a search", "search?q=bout", "D D D R")):
                page = await tv(path, q)
                await keys(page, walk)
                await page.wait_for_timeout(500)
                was = await ring(page)
                await keys(page, "O")
                await page.wait_for_timeout(900)
                there = await ring(page)
                await keys(page, "B")
                await page.wait_for_timeout(1100)
                back = await ring(page)
                ok = was["on"].startswith("card") and there["hash"].startswith("#/item/") and back["on"] == was["on"] and back["row"] == was["row"] \
                    and abs(back["top"] - was["top"]) < 4 and abs(back["left"] - was["left"]) < 4
                check(what, ok, f"{was} > {there['hash']} > {back}")
                check(f"{what}: no error on the page", not page.errs, page.errs)
                await page.context.close()

            print(f"{name}: a film that has left its row")
            page = await tv("", q)
            await keys(page, "D D D R R")
            was = await ring(page)
            await keys(page, "O")
            await page.wait_for_timeout(800)
            srv.sql("UPDATE items SET genres='[\"Musical\"]' WHERE id=?", (int(was["on"].split()[1]),)) if was["on"].startswith("card ") and was["on"].split()[1].isdigit() else None
            await keys(page, "B")
            await page.wait_for_timeout(1000)
            back = await ring(page)
            check("the ring is on what took its place, in the same row", back["row"] == was["row"] and back["on"].startswith("card") and abs(back["left"] - was["left"]) < 4, f"{was} {back}")
            srv.sql("UPDATE items SET genres='[\"Drama\"]' WHERE genres='[\"Musical\"]'")
            await page.context.close()

            print(f"{name}: Back on Home")
            page = await tv("", q, app=True)
            await page.evaluate("window.close = () => { window.__closed = true; }; 0")
            await keys(page, "D D D D", 200)
            low = await ring(page)
            await keys(page, "B", 500)
            top = await ring(page)
            check("from down the page: up to the top, and still in LENTA", low["y"] > 300 and top["y"] == 0 and not await page.evaluate("!!window.__closed || !!document.querySelector('.modal')"), f"{low} {top}")
            await keys(page, "B", 500)
            check("at the top: it asks", await page.evaluate("!!document.querySelector('.tv-leave') && !window.__closed"))
            check("with the ring on Leave", (await ring(page))["on"] == "Leave", await ring(page))
            await keys(page, "B", 500)
            check("Back again is no: still here", await page.evaluate("!document.querySelector('.modal') && !window.__closed"))
            await keys(page, "B", 500)
            await keys(page, "O", 400)
            check("Leave leaves", await page.evaluate("!!window.__closed"))
            await page.context.close()

            print(f"{name}: the menu")
            page = await tv("", q)
            check("down the left, not across the top", await page.evaluate("(() => { const r = document.querySelector('.rail').getBoundingClientRect(); return !document.documentElement.classList.contains('topnav') && r.left === 0 && r.height > 1000 && r.width < 100; })()"))
            await keys(page, "D D D L", 200)
            on = await ring(page)
            check("one ◀ from the first film of any row", on["rail"], on)
            check("open, it says what things are", await page.evaluate("(() => { const l = document.activeElement.querySelector('.label'); return !!l && l.getBoundingClientRect().width > 30 && document.querySelector('.rail').getBoundingClientRect().width > 250; })()"))
            await keys(page, "D D U R", 200)
            check("and ▶ goes back to the film you left", (await ring(page))["row"] == "Row 0", await ring(page))
            check("where it is a strip again", await page.evaluate("document.querySelector('.rail').getBoundingClientRect().width < 100"))
            await page.context.close()

            page = await tv("library/2", q)
            await keys(page, "U L", 200)
            check("and one ◀ from the drop-downs over a library", (await ring(page))["rail"], await ring(page))
            await page.context.close()

            print(f"{name}: no picture is cut by the edge of the screen")
            for theme in ("hbo", "projector", "netflix"):
                admin("PUT", "/api/me/prefs", {"theme": theme})
                page = await tv("", q)
                cut = []
                for row in ("Holiday Wonderland", "Row 0"):
                    await page.evaluate("(l) => [...document.querySelectorAll('.row')].find(r => r.getAttribute('aria-label') === l).querySelector('.track a').focus()", row)
                    for _ in range(6):
                        await keys(page, "R", 260)
                        r = await ring(page)
                        edge = await page.evaluate("Math.min(innerWidth, document.activeElement.closest('.track').getBoundingClientRect().right)")
                        if r["right"] > edge or r["left"] < 68:
                            cut.append((row, r["left"], r["right"], edge))
                check(f"{theme}", not cut, cut)
                await page.context.close()
            admin("PUT", "/api/me/prefs", {"theme": "hbo"})

            print(f"{name}: a film opens")
            # The picture of before the skip is still on the screen, ready and showing, while the server works.
            page = await tv(f"item/{srv.sql('SELECT id FROM items WHERE title=?', ('Interstellar',))[0][0]}", q,
                            "Object.defineProperty(HTMLMediaElement.prototype, 'readyState', { get: () => 4 });")
            asked = []

            async def playback(route):
                body = json.loads(route.request.post_data)
                asked.append(round(body["start"], 1))
                await asyncio.sleep(0.6)
                await route.fulfill(json={"mode": "transcode", "url": f"/api/hls/t{len(asked)}/index.m3u8", "offset": body["start"], "lead": 0, "origin": 0, "duration": 6000,
                                          "session_id": f"t{len(asked)}", "quality": "original", "reason": "", "title": "Interstellar", "subtitle": "", "file": {"audio": [], "subtitles": []}, "next_id": None})
            await page.route("**/api/playback", playback)

            async def never(route):                       # a conversion that is still working on its first piece
                await asyncio.sleep(20)
                try:
                    await route.abort()
                except Exception:                                                     # the page has gone
                    pass
            await page.route("**/api/hls/**", never)
            await keys(page, "O")
            await page.wait_for_selector("#player")
            await page.wait_for_timeout(1000)
            r = await page.evaluate("document.querySelector('#player').contains(document.activeElement) ? document.activeElement.getAttribute('aria-label') || 'a button' : ''")
            check("the ring is not on any button of the player", r == "", r)
            await page.wait_for_timeout(300)
            before = len(asked)
            await keys(page, "R R R R", 90)
            await page.wait_for_timeout(1500)
            check("four presses of ▶ are forty seconds, asked for once", asked[before:] == [40], asked)
            await keys(page, "R", 90)
            await page.wait_for_timeout(1500)
            check("and the next one goes on from there", asked[-1] == 50 and len(asked) == before + 2, asked)
            await page.context.close()

        print("\n2. a big library costs the same at the bottom as at the top")
        for name, q in CLIENTS:
            page = await tv("library/2", q)
            n0 = await page.evaluate("document.querySelectorAll('*').length")
            for _ in range(70):
                await page.keyboard.press("ArrowDown")
                await page.wait_for_timeout(45)
            await page.wait_for_timeout(700)
            r, n1 = await ring(page), await page.evaluate("document.querySelectorAll('*').length")
            check(f"{name}: seventy presses of ▼ are seventy rows", r["on"].startswith("card") and r["y"] > 70 * 150, r)
            check(f"{name}: and no more on the page than before", n1 < n0 * 2.2, f"{n0} then {n1}")
            check(f"{name}: nothing on the screen is still empty", await page.evaluate("[...document.querySelectorAll('.near-wait')].filter(c => { const b = c.getBoundingClientRect(); return b.bottom > 0 && b.top < innerHeight; }).length") == 0)
            for _ in range(75):
                await page.keyboard.press("ArrowUp")
                await page.wait_for_timeout(40)
            await page.wait_for_timeout(500)
            check(f"{name}: and back up to the first", (await page.evaluate("scrollY")) == 0 and await page.evaluate("Number((document.querySelector('#grid') || {}).dataset?.from || 0) === 0"))
            order = await page.evaluate("[...document.querySelectorAll('#grid .card')].slice(0, 30).map(c => c.dataset.id).join()")
            want = ",".join(str(i["id"]) for i in admin("GET", "/api/libraries/2/items?sort=added&limit=30&offset=0")["items"])
            check(f"{name}: every title in its place", order == want, f"{order} / {want}")
            check(f"{name}: no error", not page.errs, page.errs)
            await page.context.close()

        print("\n3. Home draws what is near, and pictures when they are near")
        for name, q in CLIENTS[:2]:
            page = await tv("", q, NO_LAZY)
            full = await page.evaluate("[...document.querySelectorAll('.rows > .row')].map(r => r.querySelectorAll('.card').length)")
            check(f"{name}: the first rows are whole, the far ones one title", full[0] > 5 and full[-1] == 1, full)
            got = len(page.pics)
            check(f"{name}: and only near pictures are fetched ({got})", 0 < got < 45, got)
            h = await page.evaluate("document.documentElement.scrollHeight")
            for _ in range(12):
                await keys(page, "D", 120)
            await page.wait_for_timeout(500)
            check(f"{name}: the page does not change its height as they come", abs(await page.evaluate("document.documentElement.scrollHeight") - h) < 3, h)
            r = await ring(page)
            check(f"{name}: the last row is reached, whole, with its pictures", r["on"].startswith("card") and await page.evaluate(
                "(() => { const t = document.activeElement.closest('.track'); return t.children.length > 1 && !!(t.querySelector('img') || {}).currentSrc; })()"), r)
            await page.context.close()

        print("\n4. while a page is on its way")
        page = await tv("", "&legacy=1")
        await keys(page, "D D D")
        was = await ring(page)

        async def slow(route):
            await asyncio.sleep(1.5)
            await route.continue_()
        await page.route("**/api/items/*", slow)
        await keys(page, "O", 100)
        check("what was pressed says so at once", await page.evaluate("!!document.querySelector('.tv-going')"))
        await keys(page, "D D", 100)
        moved = await ring(page)
        check("and presses do not walk the page being left", moved["on"] == was["on"], f"{was} {moved}")
        await page.wait_for_timeout(400)
        check("a slow one gets a turning ring", await page.evaluate("document.documentElement.classList.contains('tv-busy')"))
        await keys(page, "B", 600)
        await page.wait_for_timeout(1900)
        end = await page.evaluate("({ hash: location.hash, rows: document.querySelectorAll('.rows').length, busy: document.documentElement.classList.contains('tv-busy') })")
        check("Back before it arrived: Home stays Home when it does", end["hash"] in ("#/", "") and end["rows"] == 1 and not end["busy"], end)
        await page.context.close()

        page = await tv("settings", "&legacy=1")
        await keys(page, "D O", 250)
        await page.wait_for_timeout(1200)
        r = await ring(page)
        check("Settings: the ring stays on the page of settings that was chosen", r["hash"] == "#/settings/" + await page.evaluate("(document.activeElement.getAttribute('href') || '').split('/').pop()") and r["hash"] != "#/settings/appearance", r)
        await page.context.close()

        print("\n5. the server goes away and comes back")
        page = await tv("", "&legacy=1")
        off = {"on": True}

        async def gate(route):
            await (route.abort() if off["on"] else route.continue_())
        await page.route("**/api/**", gate)
        await keys(page, "D O", 300)
        await page.wait_for_timeout(500)
        check("it says it could not reach it", "didn't load" in await page.evaluate("document.querySelector('#view').textContent"))
        off["on"] = False
        await page.wait_for_timeout(4500)
        check("and opens the page by itself when it is back", await page.evaluate("!!document.querySelector('#view .btn.primary') && !document.querySelector('#view .empty')"), await page.evaluate("document.querySelector('#view').textContent.slice(0, 90)"))
        await page.context.close()
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        await ctx.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
        page = await ctx.new_page()
        await page.route("**/api/img/**", lambda r: r.fulfill(content_type="image/png", body=PNG))
        off["on"] = True
        await page.route("**/api/**", gate)
        await page.goto(f"{srv.base}/?tv=1&legacy=1")
        await page.wait_for_timeout(700)
        off["on"] = False
        await page.wait_for_timeout(5000)
        check("the same when it was away as LENTA opened", await page.evaluate("document.querySelectorAll('.rows .card').length > 5"))
        await ctx.close()

        print("\n6. a computer is as it was")
        ctx = await b.new_context(viewport={"width": 1440, "height": 900})
        await ctx.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
        page = await ctx.new_page()
        await page.route("**/api/img/**", lambda r: r.fulfill(content_type="image/png", body=PNG))
        await page.goto(srv.base + "/#/")
        await page.wait_for_selector(".rows .card")
        await page.wait_for_timeout(500)
        d = await page.evaluate("({ bar: document.documentElement.classList.contains('topnav'), rail: document.querySelector('.rail').getBoundingClientRect().height, rows: [...document.querySelectorAll('.rows > .row')].map(r => r.querySelectorAll('.card').length) })")
        whole = [len(r["items"]) for r in admin("GET", "/api/home")["rows"]]
        check("HBO keeps its bar across the top, and every row is whole", d["bar"] and d["rail"] < 120 and d["rows"] == whole, f"{d} {whole}")
        await page.goto(srv.base + "/#/library/2")
        await page.wait_for_selector("#grid .card")
        for _ in range(4):
            await page.evaluate("scrollTo(0, document.documentElement.scrollHeight)")
            await page.wait_for_timeout(500)
        n = await page.evaluate("document.querySelectorAll('#grid .card').length")
        check("a library grows as you scroll", n >= 240, n)
        await ctx.close()
        await b.close()


def fetch(path, **h):
    r = urllib.request.urlopen(urllib.request.Request(srv.base + path, headers=h), timeout=20)
    return r, r.read()


try:
    asyncio.run(main())
    print("\n7. what the server sends is compressed")
    for path in ("/legacy/app.js", "/legacy/app.css", "/js/app.js", "/"):
        plain, a = fetch(path)
        small, z = fetch(path, **{"Accept-Encoding": "gzip"})
        got = gzip.decompress(z) if small.headers.get("content-encoding") == "gzip" else b""
        check(f"{path}: {len(a) // 1024} KB sent as {len(z) // 1024}", got == a and len(z) < len(a) * .6 and small.headers.get("vary") == "Accept-Encoding", small.headers.get("content-encoding"))
        check(f"{path}: an engine that does not ask gets it as it is", plain.headers.get("content-encoding") is None and int(plain.headers["content-length"]) == len(a))
    r, _ = fetch("/legacy/app.js", **{"Accept-Encoding": "gzip"})
    try:
        fetch("/legacy/app.js", **{"Accept-Encoding": "gzip", "If-None-Match": r.headers["etag"]})
        check("unchanged: nothing is sent again", False)
    except urllib.error.HTTPError as e:
        check("unchanged: nothing is sent again", e.code == 304, e.code)
    r, z = fetch("/legacy/app.js", **{"Accept-Encoding": "gzip", "Range": "bytes=0-99"})
    check("part of a file is that part", r.status == 206 and len(z) == 100 and not r.headers.get("content-encoding"))
    png, z = fetch("/img/lenta-mark.png", **{"Accept-Encoding": "gzip"})
    check("a picture is left alone", png.headers.get("content-encoding") is None)
finally:
    srv.stop()
print(f"\n{'ALL PASSED' if not fails else f'{len(fails)} FAILED: ' + '; '.join(fails)}")
sys.exit(bool(fails))
