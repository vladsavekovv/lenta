"""Vlad's three from the television, 26 Dec (1.35.1), on browsers that lay pages out as his sets do (engine2017.py).

"The All Movies section loads very slowly": nine seconds in his video, because 1.35.0 measured pictures before the
old engines had given them a height and drew six hundred films instead of sixty. "The slider in the libraries does not
work": the remote's arrows never reached it, and on a set without CSS grid it could not have changed anything. It is
the television's own now, kept there; a phone and a computer keep the account's. "Save is grayed out": the key panel
saved itself and left Save dead, and going away and back lit it up with the old answer.
"""
import asyncio
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine2017                                                             # noqa: E402
import shelf                                                                  # noqa: E402

fails = []


def check(name, ok, more=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({more})' if more != '' and not ok else ''}")
    if not ok:
        fails.append(name)


srv = shelf.Server()
admin = srv.admin
now = time.time()
con = sqlite3.connect(Path(shelf.DATA) / "lenta.db", timeout=20)
with con:
    for n in range(900):
        con.execute("INSERT INTO items (library_id, kind, key, title, sort_title, year, rating, genres, matched, added_at, updated_at, backdrop, runtime, extra) "
                    "VALUES (2,'movie',?,?,?,1990,6,'[\"Drama\"]',1,?,?,?,100,'{}')", (f"movie:bout{n}", f"Bout {n:03d}", f"Bout {n:03d}", now - 8e6 + n, now, f"tmdb:/b{n}.jpg"))
con.close()
admin("PUT", "/api/me/prefs", {"theme": "hbo", "library_zoom": "4", "home_row_order": "[]"})
admin("PUT", "/api/admin/settings", {"library_sections": '{"2": 6}'})
PNG = __import__("base64").b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
KEY = {"D": "ArrowDown", "U": "ArrowUp", "L": "ArrowLeft", "R": "ArrowRight", "O": "Enter", "B": "Backspace"}
GRID = """(() => { const g = document.querySelector('#grid'), k = [...g.children]; if (!k.length) return null;
  const top = k[0].getBoundingClientRect().top; let n = 0; while (n < k.length && Math.abs(k[n].getBoundingClientRect().top - top) < 3) n++;
  return { cards: k.length, line: n, zoom: document.querySelector('#zoom')?.value, on: document.activeElement.id, wide: document.documentElement.scrollWidth,
    tall: k[0].querySelector('.frame').offsetHeight }; })()"""
RING = """(() => { const a = document.activeElement, r = a.getBoundingClientRect(), c = a.closest('.card'); return { on: c ? c.dataset.id : a.id || a.textContent.trim().slice(0, 30), top: Math.round(r.top), y: Math.round(scrollY) }; })()"""


def prefs():
    return admin("GET", "/api/auth/me")["prefs"]


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def browser(year=None, **k):
            ctx = await b.new_context(**({"viewport": {"width": 1920, "height": 1080}} | k))
            q = await engine2017.become(ctx, year) if year else ""
            await ctx.route("**/api/img/**", lambda r: r.fulfill(content_type="image/png", body=PNG))
            await ctx.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
            page = await ctx.new_page()
            page.errs, page.asked, page.pics = [], [], []
            page.on("pageerror", lambda e: page.errs.append(str(e)))
            page.on("request", lambda r: (page.asked if "/items?" in r.url else page.pics if "/api/img/" in r.url else []).append(r.url))
            page.q = q
            return page

        async def go(page, path, wait=".card, .settings, .sset"):
            await page.goto("about:blank")
            await page.goto(f"{srv.base}/{'?tv=1' + page.q if page.q else ''}#/{path}")
            await page.wait_for_selector(wait, timeout=60000)

        async def keys(page, s, wait=160):
            for k in s.split():
                await page.keyboard.press(KEY[k])
                await page.wait_for_timeout(wait)

        for year in (2017, 2018, 2020):
            print(f"\n{year}: a library of nine hundred")
            page = await browser(year)
            await go(page, "library/2", "#grid .card")
            await page.wait_for_timeout(100)
            g = await page.evaluate(GRID)
            check("what fills the screen is drawn, and not hundreds", g["cards"] <= 80 and g["tall"] > 100, g)
            await page.wait_for_timeout(1500)
            g = await page.evaluate(GRID)
            check("nor a moment later", g["cards"] <= 130, g)
            check("one or two questions to the server", len(page.asked) <= 3, len(page.asked))
            check("pictures only for what is near", 0 < len(set(page.pics)) <= 100, len(set(page.pics)))
            await keys(page, "D D D " + "D " * 25 + "R", 60)
            await page.wait_for_timeout(500)
            r = await page.evaluate(RING)
            check("the lines are where they should be, far down", r["y"] > 25 * g["tall"] and 0 <= r["top"] < 1000 and r["on"].isdigit(), f"{r} {g}")
            await keys(page, "O", 900)
            await keys(page, "B", 1300)
            back = await page.evaluate(RING)
            check("and Back is back there", back["on"] == r["on"] and abs(back["top"] - r["top"]) < 5, f"{r} {back}")

            print(f"{year}: the size of the pictures")
            await go(page, "library/2", "#grid .card")
            await page.wait_for_timeout(700)
            await keys(page, "U")
            for _ in range(8):
                if (await page.evaluate("document.activeElement.id")) == "zoom":
                    break
                await keys(page, "R" if await page.evaluate("document.activeElement.tagName") == "SELECT" else "U")
            check("the remote reaches the slider", (await page.evaluate("document.activeElement.id")) == "zoom")
            sizes = {4: (await page.evaluate(GRID))["line"]}
            for z in (5, 6, 7):
                await keys(page, "R", 350)
                g = await page.evaluate(GRID)
                sizes[int(g["zoom"])] = g["line"]
            for z in (6, 5, 4, 3, 2, 1):
                await keys(page, "L", 350)
                g = await page.evaluate(GRID)
                sizes[int(g["zoom"])] = g["line"]
            check("each step is a size of its own", len(sizes) == 7 and [sizes[z] for z in range(1, 8)] == sorted({*sizes.values()}, reverse=True), sizes)
            check("the page is no wider than the screen", g["wide"] == 1920, g)
            await keys(page, "R", 200)
            await page.wait_for_timeout(700)
            check("the account's size is left alone", prefs()["library_zoom"] == "4", prefs()["library_zoom"])
            await keys(page, "D", 200)
            check("▼ leaves the slider", (await page.evaluate("document.activeElement.id")) != "zoom")
            await page.reload()
            await page.wait_for_selector("#grid .card")
            await page.wait_for_timeout(500)
            g = await page.evaluate(GRID)
            check("this television still has its own when it opens again", g["zoom"] == "2" and g["line"] == sizes[2], g)
            check("no error", not page.errs, page.errs)
            await page.context.close()

            print(f"{year}: the menu has the theme's colour")
            page = await browser(year)
            await go(page, "")
            await page.wait_for_timeout(500)
            c = await page.evaluate("getComputedStyle(document.querySelector('.rail')).backgroundColor")
            check("black in HBO", c == "rgb(0, 0, 0)", c)
            rows = await page.evaluate("[...document.querySelectorAll('.rows > .row')].map(r => r.querySelector('.frame').offsetHeight)")
            check("and rows have their height at once", min(rows) > 60, rows)
            await page.context.close()

        print("\na computer and a phone keep the account's size")
        for name, k in (("computer", {"viewport": {"width": 1440, "height": 900}}), ("phone", {"viewport": {"width": 412, "height": 900}, "has_touch": True, "is_mobile": True})):
            page = await browser(**k)
            await go(page, "library/2", "#grid .card")
            await page.evaluate("(() => { const z = document.querySelector('#zoom'); z.value = '6'; z.dispatchEvent(new Event('input', { bubbles: true })); })()")
            await page.wait_for_timeout(900)
            check(f"{name}: moved there, it is the account's", prefs()["library_zoom"] == "6" and not await page.evaluate("localStorage.getItem('lenta.tvPictureSize')"), prefs()["library_zoom"])
            admin("PUT", "/api/me/prefs", {"library_zoom": "4"})
            await page.context.close()

        print("\nSettings › LENTA app: Show what the remote sends")
        admin("PUT", "/api/me/prefs", {"tv_key_watch": "1"})
        for name, year in (("2017", 2017), ("2020", 2020), ("computer", None)):
            page = await browser(year)
            await go(page, "settings/app", "#p-keywatch")
            await page.wait_for_timeout(500)
            save = "(() => { const b = document.querySelector('#lay-save'); return b && !b.hidden && !b.disabled; })()"
            check(f"{name}: ticked, and nothing to save", await page.evaluate("document.querySelector('#p-keywatch').checked") and not await page.evaluate(save))
            await page.evaluate("document.querySelector('#p-keywatch').focus()")
            await page.keyboard.press("Space")
            await page.wait_for_timeout(300)
            check(f"{name}: unticked, Save can be pressed", await page.evaluate(save))
            await page.click("#lay-save")
            await page.wait_for_timeout(700)
            check(f"{name}: and it is saved", prefs()["tv_key_watch"] == "0", prefs()["tv_key_watch"])
            check(f"{name}: with nothing left to save, and the panel gone", not await page.evaluate(save) and not await page.evaluate("document.querySelector('#lenta-keys')"))
            await page.evaluate("location.hash = '#/settings/account'")
            await page.wait_for_timeout(600)
            await page.evaluate("location.hash = '#/settings/app'")
            await page.wait_for_selector("#p-keywatch")
            await page.wait_for_timeout(500)
            check(f"{name}: away and back: still off, still nothing to save", not await page.evaluate("document.querySelector('#p-keywatch').checked") and not await page.evaluate(save))
            admin("PUT", "/api/me/prefs", {"tv_key_watch": "1"})
            await page.context.close()
        await b.close()

try:
    asyncio.run(main())
finally:
    srv.stop()
print(f"\n{'ALL PASSED' if not fails else f'{len(fails)} FAILED: ' + '; '.join(fails)}")
sys.exit(bool(fails))
