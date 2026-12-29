"""A finger moves the page, wherever it is put down (1.38.3).

Vlad, 28 Dec 2026, a picture of Settings on his phone with its menu open: "I cannot slide with my finger". The menu carries the sidebar's
`overscroll-behavior: contain`, and has nothing of its own to scroll on a phone. Chrome 144 began to obey that there too, so the page stood still.
It needs a Chromium of 144 or later to show; an older one passes whatever the stylesheet says, and the test says so.

A server of its own (tests/shelf.py). LENTA_ROOT=<tree> runs it against another version.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shelf  # noqa: E402

ok = bad = 0


def check(what, good):
    global ok, bad
    ok, bad = ok + bool(good), bad + (not good)
    print(("  ok    " if good else "  FAIL  ") + what, flush=True)


# what moved: the page, or something in it that scrolls by itself
WHERE = "() => [Math.round(scrollY), ...[...document.querySelectorAll('*')].filter((e) => e.scrollTop).map((e) => Math.round(e.scrollTop))].reduce((a, b) => a + b, 0)"
TALL = "() => document.documentElement.scrollHeight - innerHeight"


async def main(s):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        print(f"Chromium {b.version}" + ("" if int(b.version.split(".")[0]) >= 144 else " - too old to show the fault of 28 December"))
        ctx = await b.new_context(viewport={"width": 412, "height": 892}, has_touch=True, is_mobile=True, device_scale_factor=2)
        pg = await ctx.new_page()
        cdp = await ctx.new_cdp_session(pg)

        async def swipe(x, y, by):
            # touch by touch: headless Chromium's own "synthesizeScrollGesture" answers and moves nothing
            touch = lambda kind, *at: cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": v} for v in at]})
            await touch("touchStart", y)
            for n in range(1, 11):
                await touch("touchMove", y + by * n / 10)
                await pg.wait_for_timeout(12)
            await pg.wait_for_timeout(60)                  # held still at the end: no fling, and no press
            await touch("touchEnd")
            await pg.wait_for_timeout(120)

        async def moves(y, x=200):
            """Up and down again from this place: does anything move?"""
            await pg.evaluate("scrollTo(0, 60)")
            await pg.wait_for_timeout(60)
            was = await pg.evaluate(WHERE)
            await swipe(x, y, -250)
            return abs(await pg.evaluate(WHERE) - was) > 40

        async def sign_in(theme):
            await pg.goto(s.base)
            await pg.evaluate("""async (theme) => { const j = { 'content-type': 'application/json' };
              await fetch('/api/auth/login', { method: 'POST', headers: j, body: JSON.stringify({ username: 'admin', password: 'secret123' }) });
              await fetch('/api/me/prefs', { method: 'PUT', headers: j, body: JSON.stringify({ theme }) }); }""", theme)
            await pg.reload()
            await pg.wait_for_timeout(1200)

        for theme in ("hbo", "default"):
            await sign_in(theme)
            await pg.evaluate("location.hash = '#/settings/appearance'")
            await pg.wait_for_selector(".sset-menu-btn")
            await pg.wait_for_timeout(600)
            await pg.tap(".sset-menu-btn")
            await pg.wait_for_timeout(300)
            check(f"{theme}: the menu of Settings is longer than the screen", await pg.evaluate(TALL) > 100)
            still = [y for y in (160, 300, 450, 600, 740) if not await moves(y)]
            check(f"{theme}: a finger anywhere on it moves it (stood still at {still})", not still)
            for _ in range(12):
                await swipe(200, 600, -500)
            last = await pg.evaluate("""() => { const e = [...document.querySelectorAll('.sset-list .sset-item')].filter((x) => x.offsetHeight).pop().getBoundingClientRect(), t = [...document.querySelectorAll('nav')].filter((n) => getComputedStyle(n).position === 'fixed' && n.offsetHeight && n.getBoundingClientRect().top > innerHeight / 2).map((n) => n.getBoundingClientRect().top)[0] || innerHeight; return [Math.round(e.bottom), Math.round(t)]; }""")
            check(f"{theme}: down to its last line, above the bar ({last})", last[0] <= last[1])
            # every page of Settings, its menu closed, and the pages outside it
            names = await pg.evaluate("[...new Set([...document.querySelectorAll('.sset-list a[href]')].map((a) => a.getAttribute('href')))]")
            held, short = [], 0
            for h in [*names, "#/", "#/library/1", "#/library/2", "#/search?q=a"]:
                await pg.evaluate("h => { location.hash = h; }", h)
                await pg.wait_for_timeout(700)
                if await pg.evaluate(TALL) < 120:
                    short += 1
                    continue
                for y in (150, 330, 520, 700):
                    if not await moves(y):
                        what = await pg.evaluate("y => { scrollTo(0, 60); let e = document.elementFromPoint(200, y); const w = []; for (; e && w.length < 4; e = e.parentElement) w.push(e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.classList[0] ? '.' + e.classList[0] : '')); return w.join(' < '); }", y)
                        held.append(f"{h} at {y}: {what}")
            check(f"{theme}: nor does any of {len(names) + 4 - short} other pages stand still under a finger ({held})", not held)
        await b.close()

s = shelf.Server()
try:
    asyncio.run(main(s))
finally:
    s.stop()
print(f"\n{ok} ok, {bad} failed")
sys.exit(1 if bad else 0)
