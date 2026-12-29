"""1.36.3 — channel logos that fill their tile, and a guide that can be read from a sofa.

Vlad, 26 Dec: "some icons are too small, not all of them but most" (his picture: small marks, one off to the right) and
"the What's On guide is too small on a TV, barely visible: an independent slider which will only affect the TV's"."""
import asyncio
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine2017                                                             # noqa: E402
import shelf                                                                  # noqa: E402
from PIL import Image, ImageDraw                                              # noqa: E402

fails = []


def check(name, ok, more=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({str(more)[:260]})' if more != '' and not ok else ''}")
    if not ok:
        fails.append(name)


srv = shelf.Server()
A = srv.admin
ART = Path(shelf.DATA) / "images" / "channels"
ART.mkdir(parents=True, exist_ok=True)


def logo(name, size, box, back=(0, 0, 0, 0), colour=(255, 200, 0, 255)):
    im = Image.new("RGBA", size, back)
    ImageDraw.Draw(im).rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=colour)
    (im if back[3] == 0 else im.convert("RGB")).save(ART / name)


logo("small.png", (90, 40), (0, 0, 90, 40))                        # small to begin with
logo("margin.png", (400, 400), (150, 180, 250, 220))               # a mark in the middle of nothing
logo("aside.png", (220, 132), (110, 45, 215, 85))                  # as National Geographic's: off to the right
logo("plate.png", (300, 300), (100, 120, 200, 170), (255, 255, 255, 255))       # no transparency, a white plate
logo("tall.png", (60, 120), (0, 0, 60, 120))
(ART / "broken.png").write_bytes(b"\x89PNG\r\n\x1a\nnothing more")
KINDS = ["small", "margin", "aside", "plate", "tall", "broken"]
N, now = 120, time.time()
con = sqlite3.connect(Path(shelf.DATA) / "lenta.db", timeout=20)
with con:
    con.execute("INSERT INTO libraries (id, name, kind, paths, position, created_at) VALUES (9, 'Live TV', 'livetv', '[]', 9, 1)")
    con.execute("INSERT INTO tv_sources (id, kind, name, config, enabled, status, last_scan, found, created_at) VALUES (1, 'm3u', 'T', '{\"url\": \"http://192.0.2.9/m/x\"}', 1, 'ok', ?, 2, 1)", (now,))
    for n in range(1, N + 1):
        con.execute("INSERT INTO tv_channels (id, source_id, uid, name, number, provider, kind, tune, logo, last_seen) VALUES (?,1,?,?,?,'Спорт','tv','{}',?,1)",
                    (n, f"u{n}", f"Max Sport {n} HD", n, f"/images/channels/{KINDS[(n - 1) % 6]}.png"))
        for k in range(8):
            t = now - 1500 + k * 3000
            con.execute("INSERT INTO tv_programmes (source_id, uid, event_id, start, stop, title, updated_at) VALUES (1,?,?,?,?,?,1)", (f"u{n}", k + 1, t, t + 3000, f"Футбол: Лече – Интер {k}"))
con.close()
A("PUT", "/api/me/prefs", {"home_sections": json.dumps({"custom": [{"id": "c-1", "title": "Channels", "rule": "channels", "channels": list(range(1, 7)), "libs": []}]})})

# How much of its tile a logo fills, and how far its middle is from the tile's: measured on the pixels that can be seen.
MEASURE = """async (sel) => { const out = []; for (const tile of [...document.querySelectorAll(sel)].slice(0, 5)) { const i = tile.querySelector('img'); tile.scrollIntoView({ block: 'center' }); await new Promise(r => setTimeout(r, 200)); await i.decode().catch(() => {});
  const c = document.createElement('canvas'), w = c.width = i.naturalWidth || 1, h = c.height = i.naturalHeight || 1, x = c.getContext('2d'); x.drawImage(i, 0, 0);
  const d = x.getImageData(0, 0, w, h).data; let l = w, r = 0, t = h, b = 0; for (let y = 0; y < h; y++) for (let q = 0; q < w; q++) { const p = (y * w + q) * 4;
    if (d[p + 3] > 40 && !(d[p] > 240 && d[p + 1] > 240 && d[p + 2] > 240)) { l = Math.min(l, q); r = Math.max(r, q + 1); t = Math.min(t, y); b = Math.max(b, y + 1); } }
  const A = tile.getBoundingClientRect(), B = i.getBoundingClientRect(), k = Math.min(B.width / w, B.height / h);
  out.push({ w: (r - l) * k / A.width, h: (b - t) * k / A.height, off: Math.abs(B.left + B.width / 2 + ((l + r) / 2 - w / 2) * k - A.left - A.width / 2) / A.width }); } return out; }"""


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        bad = []

        async def device(q="", year=None, **k):
            ctx = await b.new_context(**({"viewport": {"width": 1920, "height": 1080}} | k))
            if year:
                q = "?tv=1" + await engine2017.become(ctx, year)
            await ctx.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
            page = await ctx.new_page()
            page.q = q
            page.on("pageerror", lambda e: bad.append(str(e)))
            return page

        async def go(page, path, wait):
            await page.goto("about:blank")
            await page.goto(f"{srv.base}/{page.q}#/{path}")
            await page.wait_for_selector(wait, timeout=30000)
            await page.wait_for_timeout(900)

        print("1. the logos fill their tiles")
        pc = await device()
        for where, path, sel in (("Live TV", "library/9", ".tv-card-art"), ("Home", "", ".card.channel .frame")):
            await go(pc, path, sel)
            m = await pc.evaluate(MEASURE, sel)
            for kind, x in zip(KINDS[:5], m):
                ok = max(x["w"] / .84, x["h"] / .64) > (.6 if kind == "plate" else .93)
                check(f"{where}: {kind}: as large as its tile allows, and in the middle", ok and x["off"] < .02, x)
        r = await pc.request.get(f"{srv.base}/api/livetv/channels/1/logo")
        again = await pc.request.get(f"{srv.base}/api/livetv/channels/1/logo", headers={"if-none-match": r.headers["etag"]})
        check("fetched once: asked again, the answer is that nothing changed", again.status == 304, again.status)
        check("a file that is no picture is sent as it is, and breaks nothing", (await pc.request.get(f"{srv.base}/api/livetv/channels/6/logo")).status == 200)

        print("\n2. the guide on a computer and a phone is as it was")
        SIZE = "(() => { const g = (s) => document.querySelector(s), f = (s) => parseFloat(getComputedStyle(g(s)).fontSize); return [f('.guide-prog b'), f('.guide-ch span'), g('.guide-lane').offsetHeight, g('.guide-ch').offsetWidth]; })()"
        await go(pc, "guide", ".guide-prog")
        check("a computer: the same sizes, and no slider", await pc.evaluate(SIZE) == [13, 13.5, 60, 170] and not await pc.locator("#guide-zoom").count(), await pc.evaluate(SIZE))
        phone = await device(viewport={"width": 412, "height": 900}, is_mobile=True, has_touch=True)
        await go(phone, "guide", ".guide-prog")
        check("a phone: the same", (await phone.evaluate(SIZE))[0] == 13 and not await phone.locator("#guide-zoom").count())

        for name, kw in (("2017", {"year": 2017}), ("2020", {"year": 2020}), ("2024", {"q": "?tv=1"})):
            print(f"\n3. the guide on a television of {name}")
            tv = await device(**kw)
            await go(tv, "guide", ".guide-prog")
            a = await tv.evaluate(SIZE)
            check("its letters are 23 px where they were 13", a[0] >= 22 and a[1] >= 21 and a[2] >= 90, a)
            check("a programme's name fits its box", await tv.evaluate("(() => { const b = document.querySelector('.guide-prog.on'); return b.scrollHeight <= b.clientHeight + 1; })()"))
            check("a channel's whole name can be read", await tv.evaluate("[...document.querySelectorAll('.guide-ch span')].slice(0, 20).every(s => s.scrollHeight <= s.clientHeight + 2 && s.scrollWidth <= s.clientWidth + 1)"))
            hours = await tv.locator(".guide-tick").count() / 2
            for _ in range(6):
                if await tv.evaluate("document.activeElement.id === 'guide-zoom'"):
                    break
                await tv.keyboard.press("ArrowUp")
                await tv.wait_for_timeout(200)
            for _ in range(3):
                if await tv.evaluate("document.activeElement.id === 'guide-zoom'"):
                    break
                await tv.keyboard.press("ArrowLeft")
                await tv.wait_for_timeout(200)
            check("the remote reaches the slider", await tv.evaluate("document.activeElement.id === 'guide-zoom'"), await tv.evaluate("document.activeElement.outerHTML.slice(0, 120)"))
            for _ in range(2):
                await tv.keyboard.press("ArrowRight")
                await tv.wait_for_timeout(120)
            await tv.wait_for_timeout(1500)
            c = await tv.evaluate(SIZE)
            check("▶ makes it larger, and shows fewer hours so that the names still fit", c[0] > a[0] + 6 and c[2] > a[2] + 20 and await tv.locator(".guide-tick").count() / 2 < hours, (a, c))
            check("the ring is still on the slider", await tv.evaluate("document.activeElement.id === 'guide-zoom'"))
            if "--look" in sys.argv:
                await tv.screenshot(path=f"/tmp/guide-{name}-6.png")
            await go(tv, "guide", ".guide-prog")
            check("it stays so next time", await tv.evaluate(SIZE) == c)
            await tv.evaluate("document.querySelector('#guide-zoom').focus()")
            for _ in range(2):
                await tv.keyboard.press("ArrowLeft")
                await tv.wait_for_timeout(120)
            await tv.wait_for_timeout(1500)
            check("◀ makes it smaller again", await tv.evaluate(SIZE) == a)
            if "--look" in sys.argv:
                await tv.screenshot(path=f"/tmp/guide-{name}-4.png")
            await tv.keyboard.press("ArrowDown")
            await tv.wait_for_timeout(300)
            took = await tv.evaluate("""async () => { const t = performance.now(); for (let i = 0; i < 20; i++) { const e = new KeyboardEvent('keydown', { key: 'ArrowDown', keyCode: 40, bubbles: true, cancelable: true });
              document.activeElement.dispatchEvent(e); await new Promise(r => requestAnimationFrame(r)); } return Math.round((performance.now() - t) / 20); }""")
            check(f"walking down it is quick: {took} ms a press", took < 60 and await tv.evaluate("!!document.activeElement.closest('.guide-row')"), took)
            await tv.context.close()
        await go(pc, "guide", ".guide-prog")
        check("\nthe computer was not touched by any of it", await pc.evaluate(SIZE) == [13, 13.5, 60, 170])
        check("no error on any page", not bad, bad[:3])
        await b.close()

try:
    asyncio.run(main())
finally:
    srv.stop()
print(f"\n{'ALL PASSED' if not fails else f'{len(fails)} FAILED: ' + '; '.join(fails)}")
sys.exit(bool(fails))
