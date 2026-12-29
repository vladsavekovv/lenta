"""A long menu can be scrolled to its last entry (1.29.1).

Vlad, 30 Nov 2026, with a screenshot of the player's subtitle menu running off the bottom of the
screen: "when there are many entries, like subtitles, I am unable to scroll down at all … we need a fix
asap". The menu (`popMenu` in ui.js, `.menu` in app.css) had no height limit and no overflow, so a film
with twenty-odd subtitle tracks drew a list taller than the window and the tracks below the edge could
never be reached — by wheel, by drag or by remote.

What this holds, on a film given 24 subtitle tracks (the server's answer is widened in the browser, so
the shared fixture is not touched):
  1. desktop: the menu fits inside the window, scrolls inside itself, the wheel reaches the last track,
     and choosing it works;
  2. the page under the menu does not move while the menu is scrolled;
  3. a short menu is not given a scroll bar it does not need;
  4. television: the remote walks down to the last track, it is on screen when it gets there, and OK
     chooses it;
  5. phone: the menu is a bottom sheet, and its last track can be reached too.
Needs /tmp/claude-0/intro/uplive.sh. It is an environment dependency, not part of the repo.
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get("LENTA_TEST_BASE", "http://127.0.0.1:8597")
DB = Path(os.environ.get("LENTA_TEST_DB", "/tmp/claude-0/intro/data/lenta.db"))
fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


if BASE.endswith(":8597"):
    subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL,
                   env={k: v for k, v in os.environ.items() if k != "LENTA_DATA_DIR"})

con = sqlite3.connect(DB)
row = con.execute("SELECT i.id FROM items i JOIN files f ON f.item_id = i.id WHERE i.kind = 'movie'"
                  " ORDER BY i.id LIMIT 1").fetchone()
ITEM = row[0] if row else None
check(f"a film with a file to play ({ITEM})", bool(ITEM))

LANGS = ["en", "ar", "ca", "cs", "da", "de", "el", "es", "eu", "fi", "fr", "gl", "he", "hi", "hu", "id",
         "it", "ja", "ko", "nl", "no", "pl", "pt", "zz"]
N = len(LANGS)


async def widen(route):
    """The film's own answer, with 24 subtitle tracks added to each of its files."""
    resp = await route.fetch()
    try:
        body = await resp.json()
        for f in body.get("files") or []:
            f["subtitles"] = [{"key": f"t{i}", "lang": l, "language": l, "codec": "subrip", "index": 100 + i,
                               "title": "Last one" if i == N - 1 else ""} for i, l in enumerate(LANGS)]
        await route.fulfill(response=resp, body=json.dumps(body), headers={**resp.headers, "content-type": "application/json"})
    except Exception:                                           # noqa: BLE001
        await route.fulfill(response=resp)


async def sign_in(pg, query=""):
    await pg.goto(BASE + "/" + query, wait_until="load")
    await pg.wait_for_timeout(600)
    await pg.click('[data-user="admin"]')
    if await pg.query_selector("#lp"):
        await pg.fill("#lp", "secret123")
        await pg.click("#login button.primary")
    await pg.wait_for_selector(".card, .page", timeout=45000)


async def open_film(pg):
    await pg.route(f"**/api/items/{ITEM}", widen)
    await pg.evaluate(f"location.hash = '#/play/{ITEM}?t=0'")
    await pg.wait_for_selector("#pv", timeout=30000)
    await pg.wait_for_timeout(2500)


# 1.31.0: the subtitle menu ends with Upload… (and Search online… where a key is set) after the tracks.
# "The last entry" here means the last track, which is what could not be reached.
TOOLS_JS = "const TOOLS = /^(Upload…|Search online…)$/;"
MENU = """() => { """ + TOOLS_JS + """ const m = [...document.querySelectorAll('.menu')].pop(); if (!m) return null;
  const r = m.getBoundingClientRect(); const b = [...m.querySelectorAll('button')].filter(x => !TOOLS.test(x.textContent.trim())); const last = b[b.length - 1];
  const lr = last ? last.getBoundingClientRect() : null;
  return { top: r.top, bottom: r.bottom, h: r.height, win: innerHeight, scrollH: m.scrollHeight, client: m.clientHeight,
    scrollTop: m.scrollTop, buttons: b.length, lastText: last ? last.textContent : '',
    lastVisible: !!lr && lr.top >= r.top - 1 && lr.bottom <= r.bottom + 1 && lr.bottom <= innerHeight,
    overflow: getComputedStyle(m).overflowY }; }"""


async def desktop(pw):
    print("1–3. desktop")
    b = await pw.chromium.launch()
    pg = await b.new_page(viewport={"width": 1280, "height": 720})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    await sign_in(pg)
    await open_film(pg)
    await pg.mouse.move(640, 360)
    await pg.evaluate("document.querySelector('[data-dk=\"settings\"]')?.click()")
    await pg.wait_for_selector(".pset", timeout=10000)
    await pg.click('.pset-dd[data-ps="subs"]')
    await pg.wait_for_selector(".menu", timeout=5000)
    m = await pg.evaluate(MENU)
    check(f"the subtitle menu lists all {N} tracks and None ({(m or {}).get('buttons')})", (m or {}).get("buttons", 0) >= N + 1)
    check(f"the menu fits inside the window (top {round((m or {}).get('top', -1))}, bottom {round((m or {}).get('bottom', 0))} of {(m or {}).get('win')})",
          bool(m) and m["top"] >= 0 and m["bottom"] <= m["win"])
    check(f"it scrolls inside itself ({(m or {}).get('overflow')}, {(m or {}).get('scrollH')} > {(m or {}).get('client')})",
          bool(m) and m["overflow"] in ("auto", "scroll") and m["scrollH"] > m["client"])
    check("the last track starts out of sight", bool(m) and not m["lastVisible"])
    page_y = await pg.evaluate("[scrollX, scrollY, document.scrollingElement.scrollTop]")
    box = await pg.evaluate("(() => { const r = document.querySelector('.menu').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    await pg.mouse.move(*box)
    for _ in range(12):
        await pg.mouse.wheel(0, 400)
        await pg.wait_for_timeout(80)
    await pg.wait_for_timeout(300)
    m2 = await pg.evaluate(MENU)
    check(f"the wheel brings the last track into view ({(m2 or {}).get('lastText', '')[:40]})",
          bool(m2) and m2["lastVisible"] and m2["scrollTop"] > 0)
    check("the page under the menu did not move", await pg.evaluate("[scrollX, scrollY, document.scrollingElement.scrollTop]") == page_y)
    await pg.evaluate("(() => { " + TOOLS_JS + " const b = [...document.querySelector('.menu').querySelectorAll('button')].filter(x => !TOOLS.test(x.textContent.trim())); b[b.length - 1].click(); })()")
    await pg.wait_for_timeout(1200)
    picked = await pg.evaluate("document.querySelector('.pset-dd[data-ps=\"subs\"]')?.textContent || ''")
    check(f"choosing the last track works ({picked.strip()[:50]})", "zz" in picked.lower() or "(SUBRIP)" in picked and "None" not in picked)
    # a short menu: no scroll bar
    await pg.click('.pset-dd[data-ps="speed"]')
    await pg.wait_for_selector(".menu", timeout=5000)
    s = await pg.evaluate(MENU)
    check("a short menu is drawn whole, with nothing to scroll", bool(s) and s["scrollH"] <= s["client"] and s["lastVisible"])
    check(f"no script errors{'' if not errors else ': ' + errors[0][:120]}", not errors)
    await b.close()


async def television(pw):
    print("4. television (remote)")
    b = await pw.chromium.launch()
    pg = await b.new_page(viewport={"width": 1280, "height": 720})
    await sign_in(pg, "?tv=1")
    await open_film(pg)
    await pg.keyboard.press("ArrowDown")
    await pg.wait_for_timeout(300)
    await pg.evaluate("document.querySelector('[data-dk=\"settings\"]')?.click()")
    await pg.wait_for_selector(".pset", timeout=10000)
    await pg.focus('.pset-dd[data-ps="subs"]')
    await pg.keyboard.press("Enter")
    await pg.wait_for_selector(".menu", timeout=5000)
    await pg.wait_for_timeout(300)
    m = await pg.evaluate(MENU)
    check("on a television the menu fits inside the screen", bool(m) and m["top"] >= 0 and m["bottom"] <= m["win"])
    for _ in range(N + 4):
        await pg.keyboard.press("ArrowDown")
        await pg.wait_for_timeout(120)
    await pg.wait_for_timeout(400)
    st = await pg.evaluate("""() => { const a = document.activeElement; const m = document.querySelector('.menu');
      const r = a.getBoundingClientRect(), mr = m ? m.getBoundingClientRect() : null;
      const b = m ? [...m.querySelectorAll('button')] : [];
      // on a television there is no Upload…, so the last button is the last track
      return { last: !!m && a === b[b.length - 1], text: a.textContent,
               visible: !!mr && r.top >= mr.top - 1 && r.bottom <= mr.bottom + 1 && r.bottom <= innerHeight }; }""")
    check(f"the remote walks down to the last track ({st['text'][:40]})", st["last"])
    check("…and it is on screen when the ring reaches it", st["visible"])
    await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(1200)
    picked = await pg.evaluate("document.querySelector('.pset-dd[data-ps=\"subs\"]')?.textContent || ''")
    check(f"OK chooses it ({picked.strip()[:50]})", "(SUBRIP)" in picked and "None" not in picked)
    await b.close()


async def phone(pw):
    print("5. phone")
    b = await pw.chromium.launch()
    ctx = await b.new_context(**pw.devices["Pixel 7"])
    pg = await ctx.new_page()
    await sign_in(pg)
    await open_film(pg)
    await pg.evaluate("document.querySelector('[data-dk=\"settings\"]')?.click()")
    await pg.wait_for_selector(".pset", timeout=10000)
    await pg.evaluate("document.querySelector('.pset-dd[data-ps=\"subs\"]').click()")
    await pg.wait_for_selector(".sheet .action-list button", timeout=5000)
    await pg.wait_for_timeout(500)
    reach = await pg.evaluate("""async () => { const bs = [...document.querySelectorAll('.sheet .action-list button')];
      const last = bs[bs.length - 1]; last.scrollIntoView({ block: 'end' }); await new Promise(r => setTimeout(r, 300));
      const r = last.getBoundingClientRect(); return { n: bs.length, onScreen: r.top >= 0 && r.bottom <= innerHeight }; }""")
    check(f"on a phone the sheet lists every track and the last can be scrolled to ({reach['n']})",
          reach["n"] >= N + 1 and reach["onScreen"])
    await b.close()


async def run():
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        for part in (desktop, television, phone):
            try:
                await part(pw)
            except Exception as e:                               # noqa: BLE001 — a red check, not a traceback
                check(f"{part.__name__} ran through ({type(e).__name__}: {str(e)[:160]})", False)

if ITEM:
    asyncio.run(run())
print(f"\n{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
