"""The preview pop-up is the same size over every film and series (1.31.2), and it is the main UI's size (1.32.1).

Vlad, 9 Dec 2026, over a 790 px pop-up on Out Now: "this is very huge - do you actually use the same elements
from the other libraries or the main UI ?" 1.31.2 sized it from the zoom slider; 1.32.1 sizes every pop-up as
it is over a tile of a Home row (`.track.landscape`), whatever the page, tile shape or zoom.

Vlad, 2 Dec 2026, with a screenshot of Out Now's Coming soon: "size of the preview pop up is too small -
make sure all movies and tv series are using the same size. They can reuse the same elements from the
other libraries - there must be no difference". The pop-up (hovercard.js `place()`) grew from the width of
the card under the pointer, so over a poster it came out about half the size it has over a wide picture
(274 px against 513 px in a library at 1920 px), and near the left edge it was narrowed instead of moved.

What this holds, measured in a browser at two window sizes:
  1. a library drawn wide and the same library drawn as posters give the same pop-up, first column and
     middle column alike;
  2. Out Now (always posters since 1.31.1) gives that same pop-up too, for a film and for a series;
  3. every pop-up covers the card it belongs to and stays inside the window.
Needs /tmp/claude-0/intro/uplive.sh. It is an environment dependency, not part of the repo.
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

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

# Out Now titles of our own (removed again at the end), so the page has cards to point at.
SEED = [("movie" if n % 2 else "show", 930000 + n, f"Size Test {n}") for n in range(1, 9)]
con = sqlite3.connect(DB)
today = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 3 * 86400))
con.executemany("DELETE FROM outnow_titles WHERE kind = ? AND tmdb_id = ?", [(k, i) for k, i, _ in SEED])
con.executemany("INSERT INTO outnow_titles(kind, tmdb_id, title, year, release_date, reason, poster, backdrop, "
                "overview, genres, popularity, fetched_at, countries) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [(k, i, t, int(today[:4]), today, "premiere", "/p.jpg", "/b.jpg", "", json.dumps(["Drama"]),
                  100 - n, time.time(), '["US"]') for n, (k, i, t) in enumerate(SEED)])   # 1.32.1: a country is needed
con.commit()

POP = """() => { const p = document.querySelector('.hovercard.in'); if (!p) return null;
  const r = p.getBoundingClientRect(); return { l: r.left, t: r.top, w: r.width, h: r.height }; }"""
PREFS = """async (v) => { await fetch('/api/me/prefs', { method: 'PUT', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(v) }); }"""


async def hover(pg, card):
    await card.evaluate("c => c.scrollIntoView({ block: 'center', inline: 'nearest' })")   # a Home row can sit below the fold
    await pg.mouse.move(2, 2)
    await pg.wait_for_timeout(400)
    b = await card.bounding_box()
    await pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 3)
    try:
        await pg.wait_for_selector(".hovercard.in", timeout=6000)
    except Exception:                                            # noqa: BLE001
        return b, None
    await pg.wait_for_timeout(500)
    return b, await pg.evaluate(POP)


def covers(b, p, vw, vh):
    return (p and p["l"] <= b["x"] + 1 and p["l"] + p["w"] >= b["x"] + b["width"] - 1
            and p["t"] <= b["y"] + 1 and p["t"] + p["h"] >= b["y"] + b["height"] - 1
            and p["l"] >= 0 and p["l"] + p["w"] <= vw and p["t"] >= 0 and p["t"] + p["h"] <= vh)


async def measure(pg, hash_, grid, label, vw, vh):
    await pg.evaluate(f"location.hash = '{hash_}'")
    await pg.wait_for_selector(f"{grid} .card", timeout=20000)
    await pg.wait_for_timeout(900)
    # a live channel or a streaming service has no preview; the first card on Home can be one
    cards = await pg.query_selector_all(f"{grid} .card:not(.channel):not(.streaming)")
    out = []
    for i in (0, min(2, len(cards) - 1)):
        b, p = await hover(pg, cards[i])
        check(f"{vw}px · {label}, card {i + 1}: the pop-up opens, covers the card and stays in the window "
              f"({round(p['w']) if p else '-'}×{round(p['h']) if p else '-'})", covers(b, p, vw, vh))
        out.append(p)
    return out


async def run():
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for vw, vh in ((1920, 1080), (1440, 900)):
            pg = await b.new_page(viewport={"width": vw, "height": vh})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            await pg.goto(BASE + "/", wait_until="load")
            await pg.wait_for_timeout(600)
            await pg.click('[data-user="admin"]')
            if await pg.query_selector("#lp"):
                await pg.fill("#lp", "secret123")
                await pg.click("#login button.primary")
            await pg.wait_for_selector(".card, .page", timeout=45000)
            was = await pg.evaluate("fetch('/api/me/prefs').then(r => r.json()).then(p => p.prefs)")
            try:
                await pg.evaluate(PREFS, {"library_zoom": "4", "card_style": "wide"})
                await pg.reload(wait_until="load")
                await pg.wait_for_selector(".card, .page", timeout=45000)
                home = await measure(pg, "#/", ".track", "a Home row (the main UI)", vw, vh)
                wide = await measure(pg, "#/library/1", "#grid", "library drawn wide", vw, vh)
                await pg.evaluate(PREFS, {"card_style": "poster"})
                await pg.reload(wait_until="load")
                await pg.wait_for_selector(".card, .page", timeout=45000)
                poster = await measure(pg, "#/library/1", "#grid", "the same library as posters", vw, vh)
                outnow = await measure(pg, "#/outnow", "#outnow-grid", "Out Now", vw, vh)
                # 1.32.1: Vlad's own zoom, near the large end, made a 790 px pop-up on 1.32.0
                await pg.evaluate(PREFS, {"library_zoom": "6"})
                await pg.reload(wait_until="load")
                await pg.wait_for_selector(".card, .page", timeout=45000)
                big = await measure(pg, "#/outnow", "#outnow-grid", "Out Now at zoom 6", vw, vh)
                big += await measure(pg, "#/library/1", "#grid", "posters at zoom 6", vw, vh)
                ref = home[0]
                same = lambda p: bool(p and ref) and abs(p["w"] - ref["w"]) <= 2 and abs(p["h"] - ref["h"]) <= 2  # noqa: E731
                ws = lambda ps: [round(p['w']) if p else None for p in ps]   # noqa: E731
                tile = await pg.evaluate("""(() => { const c = document.createElement('div'); c.className = 'row';
                  c.innerHTML = '<div class="track landscape"><div class="card landscape"></div></div>'; document.body.appendChild(c);
                  const w = c.querySelector('.card').getBoundingClientRect().width; c.remove(); return w; })()""")
                check(f"{vw}px: the main UI's pop-up is about 1.7 of a Home row tile ({ws(home)} for a {round(tile)} px tile)",
                      bool(ref) and 1.6 * tile <= ref["w"] <= 1.85 * tile)
                check(f"{vw}px: a library drawn wide gives the main UI's size, first column and middle ({ws(wide)} against {ws(home)[:1]})",
                      all(same(p) for p in wide))
                check(f"{vw}px: drawn as posters, the same size ({ws(poster)})", all(same(p) for p in poster))
                check(f"{vw}px: Out Now's pop-up, film and series, the same size ({ws(outnow)})", all(same(p) for p in outnow))
                check(f"{vw}px: and at a large zoom it does not grow ({ws(big)} against {ws(home)[:1]})", all(same(p) for p in big))
                check(f"{vw}px: no script errors{'' if not errors else ': ' + errors[0][:120]}", not errors)
            finally:
                await pg.evaluate(PREFS, {k: was.get(k) for k in ("library_zoom", "card_style") if was.get(k) is not None})
                await pg.close()
        await b.close()

try:
    asyncio.run(run())
except Exception as e:                                           # noqa: BLE001 — a red check, not a traceback
    check(f"ran through ({type(e).__name__}: {str(e)[:160]})", False)
finally:
    con.executemany("DELETE FROM outnow_titles WHERE kind = ? AND tmdb_id = ?", [(k, i) for k, i, _ in SEED])
    con.commit()
    con.close()

print(f"\n{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
