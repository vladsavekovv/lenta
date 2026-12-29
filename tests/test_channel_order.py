"""The order of the channels in a section on Home (1.38.2).

Vlad, 28 Dec 2026: "whichever channels are chosen - I must be able to reorder them by drag and drop - there must be a button "Reorder", a new
window … when saved and go back to Home I must see the reordered. Also it is enough to click Apply without click save on the page behind", and
"the Reorder must also have an auto reorder option - this will be based on most watched."

A server of its own (tests/shelf.py). LENTA_ROOT=<tree> runs it against another version.
"""
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shelf  # noqa: E402

ok = bad = 0


def check(what, good):
    global ok, bad
    ok, bad = ok + bool(good), bad + (not good)
    print(("  ok    " if good else "  FAIL  ") + what, flush=True)


NAMES = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]


def row(ask):
    r = ask("GET", "/api/home")
    return next(([c["title"] for c in x["items"]] for x in r.get("rows", []) if x["title"] == "Live TV"), None) if isinstance(r, dict) else None


def ready(s):
    now = time.time()
    s.sql("INSERT INTO libraries(id,name,kind,paths,created_at) VALUES(9,'Live TV','livetv','[]',?)", (now,))
    s.sql("INSERT INTO tv_sources(id,name,kind,enabled,config,created_at) VALUES(1,'TV','m3u',1,'{\"url\":\"http://192.0.2.2/x\"}',?)", (now,))
    for i, n in enumerate(NAMES, 1):
        s.sql("INSERT INTO tv_channels(id,source_id,uid,name,number) VALUES(?,?,?,?,?)", (i, 1, f"c{i}", n, i))
    save = lambda **k: s.admin("PUT", "/api/me/prefs", {"home_sections": json.dumps({"custom": [{"id": "c-tv", "title": "Live TV", "libs": [9], "rule": "channels", "channels": [4, 1, 3, 2], **k}]})})
    save()
    check(f"sections from before stay in the order of the numbers ({row(s.admin)})", row(s.admin) == ["Alpha", "Bravo", "Charlie", "Delta"])
    save(order="mine")
    check(f"an order of one's own ({row(s.admin)})", row(s.admin) == ["Delta", "Alpha", "Charlie", "Bravo"])
    for user, ch, secs, ago in ((1, 3, 4000, 1), (2, 2, 9000, 3), (1, 2, 100, 2), (1, 4, 90000, 200)):
        s.sql("INSERT INTO plays(user_id,kind,channel_id,title,sub,device_id,device,started_at,ended_at,watched_s,is_open) VALUES(?,'live',?,?,'','d','PC',?,?,?,0)", (user, ch, NAMES[ch - 1], now - ago * 86400 - secs, now - ago * 86400, secs))
    save(order="watched")
    check(f"most watched first, by everybody together and lately; the rest by number ({row(s.admin)})", row(s.admin) == ["Bravo", "Charlie", "Alpha", "Delta"])
    s.sql("INSERT INTO plays(user_id,kind,channel_id,title,sub,device_id,device,started_at,ended_at,watched_s,is_open) VALUES(1,'live',1,'Alpha','','d','PC',?,?,20000,0)", (now - 20000, now))
    check(f"and it follows what is watched ({row(s.admin)})", row(s.admin) == ["Alpha", "Bravo", "Charlie", "Delta"])
    s.admin("GET", "/api/home/channels-watched")
    a = s.admin.status
    s.guest("GET", "/api/home/channels-watched")
    check(f"how much is watched is told to the administrator only ({a}, {s.guest.status})", (a, s.guest.status) == (200, 403))
    save(order="nonsense")
    check("an order that is none is no order", row(s.admin) == ["Alpha", "Bravo", "Charlie", "Delta"])


async def pages(s):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await (await b.new_context(viewport={"width": 1400, "height": 900})).new_page()
        wrong = []
        pg.on("pageerror", lambda e: wrong.append(str(e)))
        await pg.goto(s.base)
        await pg.evaluate("async (u) => { await fetch('/api/auth/login', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ username: 'admin', password: 'secret123' }) }); }", "")
        await pg.reload()
        await pg.wait_for_timeout(1000)

        async def dialog():
            await pg.evaluate("location.hash = '#/settings/home'")
            await pg.wait_for_selector('li[data-sec="c-tv"] [data-edit]')
            await pg.click('li[data-sec="c-tv"] [data-edit]')
            await pg.wait_for_selector("#sec-form")
        tiles = "[...document.querySelectorAll('#ch-sort .th-grab')].map((b) => b.title)"
        home = "[...document.querySelectorAll('.row')].filter((r) => r.querySelector('h2')?.textContent.includes('Live TV')).map((r) => [...r.querySelectorAll('.card')].map((c) => c.textContent.match(/Alpha|Bravo|Charlie|Delta|Echo|Foxtrot/)?.[0] || c.getAttribute('aria-label') || c.title))[0]"
        await dialog()
        if not await pg.query_selector("#sec-chan-order"):
            check("the section has a Reorder button", False)
            return await b.close()
        await pg.click("#sec-chan-order")
        await pg.wait_for_selector("#ch-sort .th-grab")
        check(f"Reorder opens a window with the chosen channels ({await pg.evaluate(tiles)})", await pg.evaluate(tiles) == NAMES[:4])
        at = lambda n: pg.locator("#ch-sort .th-grab").nth(n).bounding_box()
        a, z = await at(3), await at(0)
        await pg.mouse.move(a["x"] + 40, a["y"] + 30)
        await pg.mouse.down()
        await pg.mouse.move(a["x"], a["y"] + 30, steps=4)
        await pg.mouse.move(z["x"] + 30, z["y"] + 30, steps=8)
        await pg.mouse.up()
        check(f"the last one dragged to the front ({await pg.evaluate(tiles)})", await pg.evaluate(tiles) == ["Delta", "Alpha", "Bravo", "Charlie"])
        await pg.click('#ch-sort [data-ch="3"]')
        await pg.click('#ch-sort [data-ch="1"]')
        check(f"without dragging: one press takes it, the next says where ({await pg.evaluate(tiles)})", await pg.evaluate(tiles) == ["Delta", "Charlie", "Alpha", "Bravo"])
        await pg.click("#ch-ok")
        await pg.wait_for_timeout(700)
        check(f"Apply in that window has saved it ({row(s.admin)})", row(s.admin) == ["Delta", "Charlie", "Alpha", "Bravo"])
        await pg.click("#sec-form [data-close]")
        await pg.evaluate("location.hash = '#/'")
        await pg.wait_for_timeout(1800)
        got = await pg.evaluate(home)
        check(f"back on Home they stand like that ({got})", got == ["Delta", "Charlie", "Alpha", "Bravo"])
        await dialog()
        await pg.click("#sec-chan")
        await pg.wait_for_selector("#chan-form")
        await pg.check('[data-chan="6"]')
        await pg.uncheck('[data-chan="1"]')
        await pg.click("#chan-form button.primary")
        await pg.wait_for_timeout(200)
        await pg.click("#sec-form button.primary")
        await pg.wait_for_timeout(700)
        check(f"channels chosen later come after those that have a place, and Apply is enough ({row(s.admin)})", row(s.admin) == ["Delta", "Charlie", "Bravo", "Foxtrot"])
        await dialog()
        await pg.click("#sec-chan-order")
        await pg.wait_for_selector("#ch-sort .th-grab")
        await pg.click('[data-order="watched"]')
        said = await pg.evaluate("document.querySelector('#ch-sort .th-grab').textContent")
        check(f"Most watched first shows the order, and how long ({await pg.evaluate(tiles)}, {said})", await pg.evaluate(tiles) == ["Bravo", "Charlie", "Delta", "Foxtrot"] and "2 h 31" in said)
        await pg.click("#ch-ok")
        await pg.wait_for_timeout(700)
        check(f"and is saved ({row(s.admin)})", row(s.admin) == ["Bravo", "Charlie", "Delta", "Foxtrot"])
        await pg.click("#sec-form [data-close]")
        # something else on the page is changed and not saved: that still waits for Save
        was = s.admin("GET", "/api/me/prefs")
        await pg.evaluate("() => { const e = document.querySelector('#p-rotate'); e.value = [...(e.options || [])].map((o) => o.value).find((v) => v !== e.value) || '25'; e.dispatchEvent(new Event('change', { bubbles: true })); e.dispatchEvent(new Event('input', { bubbles: true })); }")
        await pg.click('li[data-sec="c-tv"] [data-edit]')
        await pg.fill("#sec-name", "Our TV")
        await pg.click("#sec-form button.primary")
        await pg.wait_for_timeout(700)
        now = s.admin("GET", "/api/me/prefs")
        was, now = was.get("prefs", was), now.get("prefs", now)
        check("a new name is saved with Apply, and what else was changed on the page is not", "Our TV" in now["home_sections"] and now["home_banner_interval"] == was["home_banner_interval"])
        check(f"nothing went wrong on the page ({wrong})", not wrong)
        await b.close()

s = shelf.Server()
try:
    ready(s)
    asyncio.run(pages(s))
finally:
    s.stop()
print(f"\n{ok} ok, {bad} failed")
sys.exit(1 if bad else 0)
