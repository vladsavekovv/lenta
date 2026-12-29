"""A film resumed after a long pause carries on (1.28.1).

Vlad, 30 Nov 2026: "if I leave the movie paused for longer time and then resume it it runs until whatever
it has buffered and then does not resume the buffering but stops instead" — with a photograph of "The
stream stopped" over the picture.

Why: paused, the player stops asking for video once its buffer is full; after IDLE_TIMEOUT (90 s) without
a request the server stops the conversion (transcode.py), which is right — it frees the graphics card.
On resume the buffer played out, the next piece was asked of a conversion that no longer existed (404),
hls.js gave up, and the player said the stream had stopped.

What this holds, in a real browser, on a converted stream (the headless browser here has no H.264, so the
fixture's films are converted, as many of Vlad's are):
  1. a pause long enough to ask about: on resume the player finds the conversion gone and builds the
     stream again from the second it stood at — a new conversion, the picture moving, no message;
  2. any other way a conversion goes away while watched (a short pause, here): when the picture runs
     past what it holds, the stream is rebuilt from where it stood instead of stopping;
  3. the position is kept — it carries on from where it was, not from the start;
  4. a stream that really cannot be rebuilt still says so: twice a minute at most, then the message.
The server's 90 s is not waited for: the conversion is stopped with the same call the server's own
housekeeping makes (DELETE /api/hls/<id> → stop_session), which is what a 90-second pause leads to.
Needs /tmp/claude-0/intro/uplive.sh. It is an environment dependency, not part of the repo.
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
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

op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))


def http(method, path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"Content-Type": "application/json"})
    try:
        with op.open(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:                                           # noqa: BLE001
        return 0


def get_json(path):
    try:
        with op.open(urllib.request.Request(BASE + path), timeout=30) as r:
            return json.loads(r.read().decode() or "{}")
    except Exception:                                           # noqa: BLE001
        return {}


signed = http("POST", "/api/auth/login", {"username": "admin", "password": "secret123"}) == 200
con = sqlite3.connect(DB)
row = con.execute("SELECT i.id FROM items i JOIN files f ON f.item_id = i.id WHERE i.kind = 'movie'"
                  " ORDER BY f.duration DESC, i.id LIMIT 1").fetchone()
ITEM = row[0] if row else None
check(f"a film with a file to play ({ITEM}) and an administrator signed in", bool(ITEM) and signed)

SESSIONS = """() => [...new Set(performance.getEntriesByType('resource').map(e => e.name)
  .map(n => (n.match(/\\/api\\/hls\\/([^/]+)\\//) || [])[1]).filter(Boolean))]"""
STATE = """() => { const v = document.querySelector('#pv'); const m = document.querySelector('#pc .message h3');
  const b = v && v.buffered.length ? v.buffered.end(v.buffered.length - 1) : 0;
  return { t: v ? v.currentTime : -1, paused: v ? v.paused : null, end: b, message: m ? m.textContent : '' }; }"""


async def run():
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        ctx = await b.new_context(viewport={"width": 1280, "height": 800})
        # Say H.264 cannot be decoded here, so the server converts the film (to VP9, LENTA_DEV_VP9) and
        # the player streams it — the road a converted film takes, which is the one that broke.
        await ctx.add_init_script("""(() => {
          const no = (t) => /avc1|h264|mp4a|audio\\/mp4|video\\/mp4/i.test(String(t));
          const cpt = HTMLMediaElement.prototype.canPlayType;
          HTMLMediaElement.prototype.canPlayType = function (t) { return no(t) && !/vp9|vp09|opus|webm/i.test(String(t)) ? '' : cpt.call(this, t); };
          if (window.MediaSource) { const its = MediaSource.isTypeSupported.bind(MediaSource);
            MediaSource.isTypeSupported = (t) => (/avc1/i.test(String(t)) ? false : its(t)); }
        })();""")
        pg = await ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        await pg.goto(BASE + "/", wait_until="load")
        await pg.wait_for_timeout(500)
        await pg.click('[data-user="admin"]')
        if await pg.query_selector("#lp"):
            await pg.fill("#lp", "secret123")
            await pg.click("#login button.primary")
        await pg.wait_for_selector(".card", timeout=45000)

        async def start():
            # leave first: the same address twice is no navigation, and the film would just carry on
            await pg.evaluate("location.hash = '#/'")
            await pg.wait_for_timeout(1200)
            await pg.evaluate(f"location.hash = '#/play/{ITEM}?t=0'")
            await pg.wait_for_function("(() => { const v = document.querySelector('#pv'); return v && v.currentTime > 1.5 && !v.paused; })()",
                                       timeout=45000)
            return await pg.evaluate(SESSIONS)

        async def pause():
            await pg.evaluate("document.querySelector('#pv').dispatchEvent(new Event('click'))")
            await pg.keyboard.press("k")
            await pg.wait_for_timeout(300)
            if not (await pg.evaluate(STATE))["paused"]:
                await pg.keyboard.press("Space")
            await pg.wait_for_function("document.querySelector('#pv').paused", timeout=5000)

        async def resume_and_run_past_buffer(label):
            s0 = await pg.evaluate(STATE)
            await pg.keyboard.press("k")
            await pg.wait_for_timeout(300)
            if (await pg.evaluate(STATE))["paused"]:
                await pg.keyboard.press("Space")
            await pg.wait_for_timeout(1500)
            # run past what the player holds: what the buffer runs out into after a long pause
            s1 = await pg.evaluate(STATE)
            # the fixture's films are a minute long: stay well inside, or the film simply ends
            target = min(max(s1["end"], s1["t"]) + 6, 44)
            await pg.evaluate(f"document.querySelector('#pv').currentTime = {target}")
            moved, message = False, ""
            for _ in range(40):
                await pg.wait_for_timeout(500)
                st = await pg.evaluate(STATE)
                message = st["message"]
                if message:
                    break
                if not st["paused"] and st["t"] > 2.0 and st["t"] != s1["t"]:
                    t0 = st["t"]
                    await pg.wait_for_timeout(1500)
                    st2 = await pg.evaluate(STATE)
                    if st2["t"] > t0 + 0.5:
                        moved = True
                        break
            return s0, moved, message

        # ---- 1. a long pause: the conversion is gone, found out on resume
        print("1. a pause long enough to ask about")
        first = await start()
        check(f"the film plays as a converted stream ({first})", len(first) >= 1)
        await pg.wait_for_timeout(1500)
        await pause()
        before = await pg.evaluate("document.querySelector('#pv').currentTime")
        code = http("DELETE", f"/api/hls/{first[-1]}")             # what 90 s of silence leads to
        check(f"the server stops the conversion, as its housekeeping would ({code})", code in (200, 204))
        await pg.wait_for_timeout(21000)                            # longer than the player's 20 s
        s0, moved, message = await resume_and_run_past_buffer("long")
        after = await pg.evaluate(SESSIONS)
        check(f"on resume a new conversion is built ({len(after)} conversions seen)", len(after) > len(first))
        check(f"the picture carries on past what it had held{'' if not message else ' — it said: ' + message}",
              moved and not message)

        # ---- 2. the net: the conversion goes during a short pause, found out when the picture runs out
        print("2. a conversion that goes away by any other road")
        await start()                                               # from the top again: room to run
        await pg.wait_for_timeout(1500)
        await pause()
        here = await pg.evaluate(SESSIONS)
        code = http("DELETE", f"/api/hls/{here[-1]}")
        await pg.wait_for_timeout(1500)                             # short: the resume does not ask
        s0, moved, message = await resume_and_run_past_buffer("short")
        check(f"running out of what it held, the stream is rebuilt instead of stopping{'' if not message else ' — it said: ' + message}",
              moved and not message)
        # ---- 3. the position: the film's own, as the player reports it to the server
        print("3. the place in the film")
        did = await pg.evaluate("localStorage.getItem('lenta.device')")

        async def film_position():
            for _ in range(12):
                await pg.wait_for_timeout(500)
                p = next((x for x in get_json("/api/now-playing").get("players") or [] if x.get("device_id") == did), {})
                if p.get("position_s") is not None and p.get("state") == "playing":
                    return float(p["position_s"])
            return None

        at_pause_pos = None
        await pg.wait_for_timeout(1000)
        await pause()
        await pg.wait_for_timeout(2500)                             # one check-in carries the paused position
        p = next((x for x in get_json("/api/now-playing").get("players") or [] if x.get("device_id") == did), {})
        at_pause_pos = p.get("position_s")
        here = await pg.evaluate(SESSIONS)
        http("DELETE", f"/api/hls/{here[-1]}")
        await pg.wait_for_timeout(21000)
        await pg.keyboard.press("k")
        await pg.wait_for_timeout(300)
        if (await pg.evaluate(STATE))["paused"]:
            await pg.keyboard.press("Space")
        resumed = await film_position()
        check(f"after the rebuild it carries on from where it was, not from the start (paused at "
              f"{at_pause_pos}, playing again at {resumed})",
              at_pause_pos is not None and resumed is not None and at_pause_pos > 3
              and abs(resumed - at_pause_pos) < 8)

        # ---- 4. a stream that cannot be rebuilt still says so
        print("4. a stream that cannot come back")
        await start()
        await pg.wait_for_timeout(1500)
        await pg.route("**/api/hls/**", lambda r: r.fulfill(status=404, body="gone"))
        await pg.route("**/api/playback", lambda r: r.fulfill(status=500, body='{"detail":"no"}',
                                                              headers={"Content-Type": "application/json"}))
        s4 = await pg.evaluate(STATE)
        await pg.evaluate(f"document.querySelector('#pv').currentTime = {min(max(s4['end'], s4['t']) + 6, 44)}")
        said = ""
        for _ in range(30):
            await pg.wait_for_timeout(500)
            said = (await pg.evaluate(STATE))["message"]
            if said:
                break
        check(f"after trying, it tells you rather than spinning for ever ({said or 'nothing'})", bool(said))
        check(f"no script errors{'' if not errors else ': ' + errors[0][:120]}", not errors)
        await b.close()

if ITEM and signed:
    try:
        asyncio.run(run())
    except Exception as e:                                       # noqa: BLE001 — a red check, not a traceback
        check(f"the walk ran through ({type(e).__name__}: {str(e)[:160]})", False)

print(f"\n{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
