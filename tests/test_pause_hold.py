"""A paused film keeps its conversion, and the carousels keep their arrows beside the mini player (1.32.2).

Vlad, 11 Dec 2026, with a screenshot of Terminator 2 spinning at 1:17:05: "If I pause a movie and then play
it again ... very often it happens that it loads until it breaks and give me the Try Again button, even then I
sometimes have to press the Try Again button several times". And, with Home behind the mini player: "When
send the player into mini mode, the left and right arrow of the carousels are disappearing".

1. The pause. Housekeeping stops FFmpeg once it is AHEAD_LIMIT segments ahead of the viewer. But a paused
   player still asks for the playlist every few seconds, and `wait_for()` woke FFmpeg on every request — so
   the stop never held, the rest of the film was converted during the pause, the session finished, was
   cleared 90 s later, and play had to build a new conversion from scratch: the step that fails on his
   server. Measured here before the fix: 49 → 159 segments in a 120 s pause with the viewer at segment 12.
   Now `wait_for()` wakes FFmpeg only for a file that is not there yet.
2. The arrows. The mini player wrote its clock into the page every frame; the carousels re-measure after a
   change to the page, and each change cancelled the look already asked for — so with a film playing it
   never happened, and a Home drawn behind the full player kept "nothing more to the right". Now the clock
   is written when the second changes, and a look asked for is kept.

Section 1 runs in-process; sections 2 and 3 need /tmp/claude-0/intro/uplive.sh (an environment
dependency, not part of the repo) and FFmpeg. Section 2 makes its own 20-minute film and library and removes
them again.
"""
import asyncio
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))
BASE = os.environ.get("LENTA_TEST_BASE", "http://127.0.0.1:8597")
fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


# ---- 1. wait_for wakes FFmpeg only for what is not there yet --------------------------------------------
print("1. A playlist request does not wake a held conversion")
os.environ.setdefault("LENTA_DATA_DIR", tempfile.mkdtemp())
from lenta import transcode  # noqa: E402


class Fake:
    paused = True
    done = type("E", (), {"is_set": lambda self: False})()
    def alive(self): return True


woke = []
real = transcode._resume
transcode._resume = lambda s: woke.append(1)
d = Path(tempfile.mkdtemp())
(d / "index.m3u8").write_text("#EXTM3U\n#EXTINF:4.0,\nseg00000.ts\n")
(d / "seg00000.ts").write_bytes(b"x")
check("the playlist is answered", transcode.wait_for(Fake(), d / "index.m3u8", timeout=1))
check("answering a playlist that exists does not wake FFmpeg", not woke)
transcode.wait_for(Fake(), d / "seg00000.ts", timeout=1)
check("nor does a segment that exists", not woke)
t0 = time.time()
transcode.wait_for(Fake(), d / "seg00001.ts", timeout=0.5)
check("a segment not yet made wakes it, once", len(woke) == 1)
transcode._resume = real
shutil.rmtree(d, ignore_errors=True)
src = (ROOT / "server/lenta/transcode.py").read_text()
check("touch() still wakes it when the viewer comes near", "_resume(session)" in src.split("def touch", 1)[1].split("def ", 1)[0])

# ---- the live sections -----------------------------------------------------------------------------------
try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None
if not shutil.which("ffmpeg") or async_playwright is None or not Path("/tmp/claude-0/intro/uplive.sh").exists():
    print("  (skipping sections 2 and 3: no ffmpeg, Playwright or test server here)")
    print(f"\n{len(fails)} failed" if fails else "\nall passed")
    sys.exit(1 if fails else 0)

subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL,
               env={k: v for k, v in os.environ.items() if k != "LENTA_DATA_DIR"})
TDIR = Path("/tmp/claude-0/intro/data/transcode")
FILMDIR = Path(tempfile.mkdtemp(prefix="pausehold-"))
film = FILMDIR / "Pause Hold Test (2021)" / "Pause Hold Test (2021).avi"
film.parent.mkdir(parents=True)
# mpeg4 in AVI so the browser cannot play it as it is and the server has to convert it
subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=192x108:rate=12", "-f", "lavfi",
                "-i", "sine=frequency=330:sample_rate=48000", "-t", "1200", "-ac", "2", "-c:v", "mpeg4", "-q:v",
                "15", "-g", "24", "-c:a", "mp3", "-b:a", "64k", str(film), "-y"], check=True, timeout=300)

async def sign_in(pg):
    await pg.goto(BASE + "/")
    await pg.click('[data-user="admin"]'); await pg.fill('#lp', 'secret123'); await pg.click('#login button.primary')
    await pg.wait_for_timeout(1500)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        pg = await b.new_page(viewport={"width": 1100, "height": 900})
        asked = {"seg": -1, "sessions": set(), "posts": 0}

        def seen(r):
            m = re.search(r"/api/hls/([^/]+)/seg(\d{5})", r.url)
            if m:
                asked["sessions"].add(m.group(1)); asked["seg"] = max(asked["seg"], int(m.group(2)))
            if r.url.endswith("/api/playback") and r.request.method == "POST":
                asked["posts"] += 1
        pg.on("response", seen)
        await sign_in(pg)
        before = await pg.evaluate("fetch('/api/me/prefs').then(r => r.json()).then(j => (j.prefs || j).theme || null)")
        lid = None
        try:
            r = await pg.evaluate("""(p) => fetch('/api/admin/libraries', {method: 'POST', headers: {'content-type':
              'application/json'}, body: JSON.stringify({name: 'Pause hold test', kind: 'movies', paths: [p]})})
              .then(r => r.json())""", str(FILMDIR))
            lid = r.get("id")
            item = None
            for _ in range(60):
                j = await pg.evaluate(f"fetch('/api/libraries/{lid}/items?limit=2').then(r => r.json())")
                arr = j.get("items", j) if isinstance(j, dict) else j
                if arr:
                    item = arr[0]["id"]; break
                await pg.wait_for_timeout(1000)

            print("2. A pause holds the conversion where it stands, and play goes on with it")
            check("the test film was added", item is not None)
            if item is None:
                return
            await pg.goto(f"{BASE}/#/play/{item}?t=300")
            await pg.wait_for_function("(() => { const v = document.querySelector('#pv'); return v && v.currentTime > 0"
                                       " && !v.paused })()", timeout=60000)
            await pg.wait_for_timeout(6000)
            await pg.keyboard.press("Space")
            await pg.wait_for_timeout(1000)
            check("the film is paused", await pg.evaluate("document.querySelector('#pv').paused"))
            sid = next(iter(asked["sessions"]), None)
            posts = asked["posts"]
            await pg.wait_for_timeout(45000)
            made = len(list((TDIR / sid).glob("seg*"))) if sid and (TDIR / sid).exists() else -1
            limit = transcode.AHEAD_LIMIT + 8
            print(f"     viewer at segment {asked['seg']}, {made} made after a 45 s pause")
            check(f"FFmpeg did not run on through the pause (≤ {limit} segments beyond the viewer)",
                  0 <= made <= asked["seg"] + limit)
            await pg.keyboard.press("Space")
            t = await pg.evaluate("document.querySelector('#pv').currentTime")
            await pg.wait_for_timeout(6000)
            t2 = await pg.evaluate("document.querySelector('#pv').currentTime")
            check("play goes on after the pause", t2 > t + 3)
            check("with the same conversion: nothing was started again", asked["posts"] == posts
                  and asked["sessions"] == {sid})
            check("and no message covers the picture",
                  not await pg.evaluate("!!document.querySelector('#pc .message')"))

            print("3. The carousels keep their arrows with the mini player open")
            await pg.evaluate("""fetch('/api/me/prefs', {method: 'PUT', headers: {'content-type': 'application/json'},
              body: JSON.stringify({theme: 'hbo'})})""")
            await pg.mouse.move(500, 300)
            await pg.click('[data-a="minimize"]')
            await pg.wait_for_timeout(1500)
            rows = await pg.evaluate("""[...document.querySelectorAll('.scroller')].map(s => { const t = s.querySelector('.track');
              return { over: t.scrollWidth > t.clientWidth + 4, can: s.classList.contains('can-right') }; })""")
            over = [r for r in rows if r["over"]]
            check("Home has rows with more to the right", len(over) > 0)
            check("every one of them offers the right arrow", over and all(r["can"] for r in over))
            n = await pg.evaluate("""new Promise(res => { let n = 0; const o = new MutationObserver(() => n++);
              o.observe(document.documentElement, { childList: true, subtree: true });
              setTimeout(() => { o.disconnect(); res(n); }, 2000); })""")
            check(f"the mini player leaves the page quiet between seconds ({n} changes in 2 s)", n <= 6)
            vis = False
            if await pg.locator(".scroller.can-right").count():     # on 1.32.1 there is none to hover
                sc = pg.locator(".scroller.can-right").first
                await sc.scroll_into_view_if_needed(); await sc.hover(); await pg.wait_for_timeout(400)
                vis = await pg.evaluate("""(() => { const s = document.querySelector('.scroller.can-right');
                  const b = s.querySelector('.scroll-btn.next'); const r = b.getBoundingClientRect();
                  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                  return getComputedStyle(b).opacity === '1' && !!hit && !!hit.closest('.scroll-btn'); })()""")
            check("hovering a row shows its arrow, on top", vis)
            await pg.evaluate("document.querySelector('[data-dk=\"close\"], .dock [data-a=\"close\"]')?.click()")

            print("4. Leaving the page lets the server go (1.32.3)")
            # Jarvis's "next" on the PC, 11 Dec: three conversions left running for ~100 s each until the
            # clean-up found them. A page that is reloaded or sent to another address said "stopped" and
            # never stopped the stream.
            started = []
            async def note(r):
                if r.url.endswith("/api/playback"):
                    try: started.append((await r.json()).get("session_id"))
                    except Exception: pass
            pg.on("response", lambda r: asyncio.ensure_future(note(r)))
            await pg.evaluate("localStorage.setItem('lenta.quality', '480p')")      # a stream, not the file
            await pg.goto(f"{BASE}/#/play/{item}?t=60")
            await pg.wait_for_timeout(5000)
            first = next((x for x in started if x), None)
            await pg.goto(f"{BASE}/?left=1#/")                                  # the page itself replaced
            await pg.wait_for_timeout(3000)
            log = Path("/tmp/claude-0/intro/live.log").read_text(errors="ignore") if Path("/tmp/claude-0/intro/live.log").exists() else ""
            check("a stream was started to leave", bool(first))
            check("the server stopped it within seconds of the page going", bool(first) and f"Stopped session {first}" in log)
            print("5. hls.js may run its converter in a worker, and a failing stream says why (1.32.3)")
            said = []
            pg.on("console", lambda c: said.append(c.text))
            await pg.goto(f"{BASE}/#/play/{item}?t=120")
            await pg.wait_for_timeout(5000)
            check("no worker refused by the page's security policy",
                  not any("worker" in x and "violates" in x for x in said))
            await pg.route("**/api/hls/*/seg*", lambda r: r.fulfill(status=500, body="no"))
            await pg.goto(f"{BASE}/?again=2#/play/{item}?t=240")
            await pg.wait_for_timeout(8000)
            named = [x for x in said if x.startswith("[LENTA player]")]
            check("a piece that fails is named in the console, with its status and number",
                  any("HTTP 500" in x and "piece" in x for x in named))
            await pg.unroute("**/api/hls/*/seg*")
            src = (ROOT / "server/lenta/main.py").read_text()
            check("the policy names worker-src with blob:", "worker-src 'self' blob:" in src)
            await pg.evaluate("localStorage.removeItem('lenta.quality')")
        finally:
            if lid:
                await pg.evaluate(f"fetch('/api/admin/libraries/{lid}', {{method: 'DELETE'}})")
            if before:            # the theme the run found, not one of ours
                await pg.evaluate("""(t) => fetch('/api/me/prefs', {method: 'PUT', headers: {'content-type':
                  'application/json'}, body: JSON.stringify({theme: t})})""", before)
            await b.close()

try:
    asyncio.run(main())
finally:
    shutil.rmtree(FILMDIR, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
