"""The guide of an internet provider comes, stays, and says why when it does not (1.38.4).

Vlad, 28 Dec 2026: "there is no guide anymore from today". His log: at 00:01 the whole guide came, one programme in it was dated
00000000000000, and all of it was thrown away for that. After it LENTA asked three times without reading the list first (twice only because it had
been started again), got an empty guide each time, counted that as done, and the page said "No guide yet".

A server of its own (shelf.py) and a pretend provider (provider.py). LENTA_ROOT=<tree> runs it against another version. Takes four minutes: LENTA looks once a minute.
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provider  # noqa: E402
import shelf  # noqa: E402

fails, n = [], 0


def check(name, ok, more=""):
    global n
    n += 1
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({str(more)[:300]})' if more != '' and not ok else ''}", flush=True)
    if not ok:
        fails.append(name)


def until(what, secs=20):
    end = time.time() + secs
    while time.time() < end:
        got = what()
        if got:
            return got
        time.sleep(.25)
    return what()


pr = provider.Provider()
pr.guide_after_list = True
s = shelf.Server()
A = s.admin
now = time.time()
s.sql("INSERT INTO libraries (id, name, kind, paths, position, created_at) VALUES (9, 'Live TV', 'livetv', '[]', 9, 1)")
asked = lambda what: sum(m["path"].startswith(f"/{what}/") for m in pr.met)
shown = lambda: json.dumps(A("GET", "/api/livetv/epg"), ensure_ascii=False)
state = lambda: json.loads((s.sql("SELECT value FROM settings WHERE key = 'livetv_guide_state'") or [["{}"]])[0][0])


def set_state(**k):
    d = state()
    for v in d.values():
        v.update(k)
    s.sql("INSERT INTO settings(key, value) VALUES('livetv_guide_state', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (json.dumps(d),))


def again():
    s.proc.terminate()
    s.proc.wait(15)
    s.proc = subprocess.Popen([sys.executable, "-m", "lenta"], env=s.env, stdout=s.log, stderr=s.log)
    until(lambda: _up(), 30)


def _up():
    try:
        return urllib.request.urlopen(s.base + "/api/server", timeout=2)
    except OSError:
        return None


async def page_says(width=1400):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": width, "height": 900})
        await ctx.request.post(s.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
        pg = await ctx.new_page()
        await pg.goto(s.base + "/#/guide")
        await pg.wait_for_selector(".guide-page .empty, .guide-row")
        out = [await pg.inner_text(".guide-page")]
        await pg.evaluate("location.hash = '#/settings/livetv'")
        await pg.wait_for_selector("#tv-add")
        await pg.wait_for_timeout(500)
        out.append(await pg.inner_text("main"))
        if os.environ.get("SHOT"):
            await pg.evaluate("location.hash = '#/guide'")
            await pg.wait_for_timeout(1200)
            await pg.screenshot(path=os.environ["SHOT"])
        await b.close()
        return out

try:
    print("1. a guide with a programme that has no date")
    A("POST", "/api/admin/livetv/playlists", {"name": "NetTV", "url": pr.address(), "only": True})
    until(lambda: "Предаване nova" in shown(), 15)
    check("the rest of it is there", "Предаване nova" in shown() and "Предаване bnt1" in shown())
    check("and the one without a date is not", "Без дата" not in shown())

    print("2. LENTA starts again, as it does with every update")
    x, m = asked("x"), asked("m")
    again()
    time.sleep(30)
    check("the guide is not asked for again: it has come today", asked("x") == x and asked("m") == m, (x, asked("x"), m, asked("m")))
    check("and it is still there", "Предаване nova" in shown())

    print("3. a day on which the provider sends it empty")
    pr.guide_after_list = "never"
    set_state(next=0)
    until(lambda: asked("x") > x, 75)
    until(lambda: any(v.get("why") for v in state().values()), 5)
    st = next(iter(state().values()), {})
    check("that is not taken for a guide", st.get("why") == "The provider sent an empty guide.", st)
    check("it is asked for again in half an hour, not in twelve", 1500 < st.get("next", 0) - time.time() < 1900, st.get("next", 0) - time.time())
    check("what was known stays", "Предаване nova" in shown())

    print("4. nothing is known any more")
    s.sql("DELETE FROM tv_programmes")
    guide, settings = asyncio.run(page_says())
    check("the page says what happened and when LENTA asks again", "The provider sent an empty guide." in guide and "asks again after" in guide, guide)
    check("so does Settings", "The provider sent an empty guide." in settings, settings[:300])
    check("and neither shows an address", pr.ip not in guide and "AA:0" not in guide + settings and "AA:0" not in json.dumps(state()))

    print("5. the provider has it again, for those who read the list first")
    pr.guide_after_list = True
    x, m = asked("x"), asked("m")
    set_state(next=0)
    until(lambda: "Предаване nova" in shown(), 80)
    check("and the guide is back by itself", "Предаване nova" in shown() and asked("m") > m, (m, asked("m"), x, asked("x")))
    st = next(iter(state().values()), {})
    check("with nothing left to say", st.get("why") == "" and st.get("tries") == 0 and st.get("next", 0) - time.time() > 11 * 3600, st)
    guide, _ = asyncio.run(page_says())
    check("on the page too", "Предаване nova" in guide and "empty guide" not in guide)
finally:
    s.stop()
print(f"\n{n - len(fails)} ok, {len(fails)} failed")
sys.exit(1 if fails else 0)
