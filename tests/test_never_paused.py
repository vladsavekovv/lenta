"""A film must never stand paused unless someone paused it (1.26.14).

Vlad, 18 Nov 2026, 12:39–12:42: "it can never be paused unless I said pause", "this MUST NEVER ALLOWE TO
HAPPEN", "this bug must be fixed on priority and it must never re-appear". On the living-room television
(the 2017 Samsung set) Jarvis closed LENTA's TV app, started it again with the last film, and the film
stood paused — through a second start, through two play commands that both answered "ok", and with LENTA
reporting "playing" over a picture that stood still.

The causes, and what this file holds against each, on the desktop client and on the 2017 build (with
play() behaving as Chromium 47's does — it returns nothing):
  1. closing the page writes the film down; the next start puts it back in the mini player PAUSED; an
     `open` of that same film then only opened it out to full screen. Now it plays — checked by the
     position moving, not by a flag;
  2. a second `open` of the same film did nothing at all, because the address already said so and an
     unchanged address fires no event. Now it plays;
  3. `play` answered "ok" as soon as play() had been asked. Now it is "done" only when the position moves:
     a stalled picture is rebuilt where it stood and played; one that cannot be made to move is `failed`
     with reason `stalled`, never "ok";
  4. the state said "playing" whenever the element was not paused. Now a picture that stands still is
     never reported as playing;
  5. what a person chose still holds: a film paused by Vlad and opened out from the mini player stays paused.
Needs /tmp/claude-0/intro/uplive.sh. It is an environment dependency, not part of the repo.
"""
import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path("/home/claude/lenta")
BASE = "http://127.0.0.1:8597"
DB = Path("/tmp/claude-0/intro/data/lenta.db")
FF = shutil.which("ffmpeg")
fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

M47_PLAY = """(() => {
  const real = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () { const r = real.apply(this, arguments);
    if (r && r.catch) r.catch(() => {}); return undefined; };
})();"""


class Client:
    def __init__(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        self.ok = self.call("POST", "/api/auth/login", {"username": "admin", "password": "secret123"})[0] == 200

    def call(self, method, path, body=None):
        req = urllib.request.Request(BASE + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with self.op.open(req, timeout=60) as r:
                t = r.read().decode()
                return r.status, (json.loads(t) if t else {})
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode(errors="replace"))
            except ValueError:
                return e.code, {}
        except Exception:                            # noqa: BLE001
            return 0, {}


# ---------------------------------------------------------------------------------------------------
print("0. the code")
pl = (ROOT / "web/js/player.js").read_text()
check("play is verified by the position moving", "export async function playNow()" in pl and "function moving(" in pl)
check("the play command answers done only through that check", "return (await playNow()) ? yes() : { ...no(), reason: 'stalled' };" in pl)
check("a standing picture is never reported as playing", "const still = !v.paused && now - (P.movedAt || 0) > 2500;" in pl)
check("the router plays the film it finds already open", "playRouteSameItem();" in (ROOT / "web/js/app.js").read_text())

subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL,
               env={k: v for k, v in os.environ.items() if k != "LENTA_DATA_DIR"})
admin = Client()
check("the administrator signs in", admin.ok)
code, caps = admin.call("GET", "/api/capabilities")
pf = ((caps or {}).get("features") or {}).get("players") or {}
check(f"capabilities: players version 7, with reason stalled ({pf.get('version')})",
      pf.get("version") == 7 and "stalled" in (pf.get("reasons") or []))
check("the contract's reasons include stalled", '"stalled"' in (ROOT / "server/lenta/contract/assistant.json").read_text())

MEDIA = Path(tempfile.mkdtemp(prefix="lenta-paused-"))
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
lid, ep = None, None
if FF and admin.ok and async_playwright:
    show = MEDIA / "Never Paused Show/Season 1"
    show.mkdir(parents=True)
    subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=240",
                    "-f", "lavfi", "-i", "sine=f=440:d=240", "-map", "0:v", "-map", "1:a",
                    "-c:v", "libx264", "-preset", "ultrafast", "-g", "25", "-c:a", "aac",
                    str(show / "Never Paused Show S01E01.mp4")], check=True)
    code, lib = admin.call("POST", "/api/admin/libraries",
                           {"name": "Never paused test (temporary)", "kind": "shows", "paths": [str(MEDIA)]})
    lid = lib.get("id")
    admin.call("POST", f"/api/admin/libraries/{lid}/scan")
    for _ in range(90):
        r = con.execute("SELECT i.id FROM items i JOIN files f ON f.item_id = i.id "
                        "WHERE i.kind = 'episode' AND i.library_id = ?", (lid,)).fetchone()
        if r:
            ep = r["id"]
            break
        time.sleep(1)
check(f"an episode to play ({ep})", bool(ep))


def devices():
    return admin.call("GET", "/api/now-playing")[1].get("players", [])


async def send(did, body, limit=45):
    code, r = admin.call("POST", f"/api/players/{did}/command", body)
    cid, t0 = r.get("command_id"), time.time()
    while time.time() - t0 < limit:
        d = next((x for x in devices() if x["device_id"] == did), {})
        lc = d.get("last_command") or {}
        if lc.get("id") == cid and lc.get("status") in ("done", "failed"):
            return lc
        await asyncio.sleep(0.2)
    return {}


MOVES = """async () => { const v = document.querySelector('#pv'); if (!v) return 'no video';
  const a = v.currentTime; await new Promise(r => setTimeout(r, 1600));
  return (!v.paused && v.currentTime > a + 0.3) ? 'moving' : (v.paused ? 'paused' : 'still'); }"""


EAT_PLAY = """(() => {
  // The engine ignores the first two requests to play, as the 2017 set did after a cold start on 18 Nov.
  window.__eat = 2;
  const real = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    if (window.__eat > 0) { window.__eat--; return undefined; }
    const r = real.apply(this, arguments); if (r && r.catch) r.catch(() => {}); return undefined; };
})();"""


async def signin(pg, query):
    await pg.goto(BASE + "/" + query, wait_until="load")
    await pg.click('[data-user="admin"]')
    await pg.fill("#lp", "secret123")
    await pg.click("#login button.primary")
    await pg.wait_for_timeout(2000)


def dev(did):
    return next((x for x in devices() if x["device_id"] == did), {})


async def client(tag, query, m47):
    """Jarvis's sequence of 18 Nov, and the other ways a film can stand still, on one client."""
    seen = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        ctx = await b.new_context(viewport={"width": 1280, "height": 720})
        if m47:
            await ctx.add_init_script(M47_PLAY)
        pg = await ctx.new_page()
        await signin(pg, query)
        await pg.evaluate(f"location.hash = '#/play/{ep}'")
        did = None
        for _ in range(60):
            await asyncio.sleep(0.5)
            mine = [d for d in devices() if d.get("item_id") == ep]
            if mine:
                did = mine[0]["device_id"]
                break
        await pg.wait_for_timeout(3000)
        seen["first"] = await pg.evaluate(MOVES)
        # the mini player, then the page closed: the next start puts the film back, paused
        await send(did, {"action": "minimize"})
        await pg.wait_for_timeout(1000)
        await pg.evaluate("window.dispatchEvent(new Event('pagehide'))")
        await pg.close()
        pg = await ctx.new_page()
        await pg.goto(BASE + "/" + query, wait_until="load")
        for _ in range(40):
            await asyncio.sleep(0.5)
            d = dev(did)
            if d.get("item_id") == ep:
                break
        await pg.wait_for_timeout(2500)
        d = dev(did)
        seen["restored"] = (d.get("state"), d.get("paused_by"), d.get("small"))
        # 1. Jarvis: start that film on this device
        seen["open1"] = await send(did, {"action": "open", "item_id": ep})
        await pg.wait_for_timeout(800)
        seen["after_open1"] = await pg.evaluate(MOVES)
        # 2. the same start again (12:38:03), on the film paused meanwhile
        await send(did, {"action": "pause"})
        await pg.wait_for_timeout(1500)
        d = dev(did)
        seen["remote_paused"] = (d.get("state"), d.get("paused_by"))
        seen["open2"] = await send(did, {"action": "open", "item_id": ep})
        await pg.wait_for_timeout(800)
        seen["after_open2"] = await pg.evaluate(MOVES)
        # 3. paused, then play (12:38:26)
        await send(did, {"action": "pause"})
        await pg.wait_for_timeout(800)
        seen["play"] = await send(did, {"action": "play"})
        seen["after_play"] = await pg.evaluate(MOVES)
        # 4. "playing" over a picture standing still (12:39:43)
        await pg.evaluate("document.querySelector('#pv').playbackRate = 0")
        await pg.wait_for_timeout(6500)
        seen["frozen_state"] = dev(did).get("state")
        seen["play_frozen"] = await send(did, {"action": "play"})
        seen["after_play_frozen"] = await pg.evaluate(MOVES)
        await pg.wait_for_timeout(2500)
        seen["moving_state"] = dev(did).get("state")
        # A picture that nothing can start: play() does nothing at all, even on a rebuilt stream.
        await pg.evaluate("(() => { window.__realPlay = HTMLMediaElement.prototype.play; "
                          "HTMLMediaElement.prototype.play = function () { return Promise.resolve(); }; "
                          "document.querySelector('#pv').pause(); })()")
        seen["play_dead"] = await send(did, {"action": "play"})
        await pg.evaluate("(() => { HTMLMediaElement.prototype.play = window.__realPlay; })()")
        await send(did, {"action": "play"})
        await pg.wait_for_timeout(1500)
        # 6. a pause nobody asked for — the device's own — is answered by playing again
        await pg.evaluate("document.querySelector('#pv').pause()")
        await pg.wait_for_timeout(2500)
        seen["device_pause"] = await pg.evaluate(MOVES)
        # 6b. … but not in the phone's small window: there another app took the sound, and taking it back stops that app (YouTube, 2 Jan)
        await pg.evaluate("document.documentElement.classList.add('pip')")
        await pg.evaluate("document.querySelector('#pv').pause()")
        await pg.wait_for_timeout(2500)
        seen["pip_other_app"] = await pg.evaluate("document.querySelector('#pv').paused")
        #     the small window's own button: plays, and pauses for good
        await pg.evaluate("window.lentaPipToggle && window.lentaPipToggle()")
        await pg.wait_for_timeout(1500)
        seen["pip_button"] = [await pg.evaluate(MOVES)]
        await pg.evaluate("window.lentaPipToggle && window.lentaPipToggle()")
        await pg.wait_for_timeout(2500)
        seen["pip_button"].append(await pg.evaluate("document.querySelector('#pv').paused"))
        # 6c. when the other app is silent the film plays on by itself (Vlad, 2 Jan) — not in the gap between two clips, not after a pause by hand
        paused = lambda: pg.evaluate("document.querySelector('#pv').paused")
        await pg.evaluate("window.lentaPipToggle && window.lentaPipToggle()")
        await pg.wait_for_timeout(1200)
        await pg.evaluate("window.__other = true; window.LentaApp = Object.assign(window.LentaApp || {}, { otherSound: () => window.__other })")
        await pg.evaluate("document.querySelector('#pv').pause()")
        await pg.wait_for_timeout(3000)
        quiet = [await paused()]                                       # the other app plays: still
        await pg.evaluate("window.__other = false; setTimeout(() => { window.__other = true; }, 800)")
        await pg.wait_for_timeout(2500)
        quiet.append(await paused())                                   # 0.8 s between two clips: still
        await pg.evaluate("window.__other = false")
        await pg.wait_for_timeout(3500)
        quiet.append(await pg.evaluate(MOVES))                         # silent: plays on
        await pg.evaluate("window.lentaPipToggle && window.lentaPipToggle()")
        await pg.wait_for_timeout(6500)
        quiet.append(await paused())                                   # paused by hand: stays, however silent it is
        seen["pip_goes_on"] = quiet
        # 6d. after a short clip too: the phone counts LENTA's own sound for 10 s after a pause, and that is not the other app (app 1.3.3)
        await pg.evaluate("window.lentaPipToggle && window.lentaPipToggle()")
        await pg.wait_for_timeout(1200)
        await pg.evaluate("""(() => { const v = document.querySelector('#pv'), t = Date.now(); window.__other = true;
          const own = () => Date.now() - t < 10000;
          Object.assign(window.LentaApp, { otherSound: () => window.__other || own(), sounds: () => (window.__other ? 1 : 0) + (own() ? 1 : 0) }); v.pause(); })()""")
        await pg.wait_for_timeout(3000)
        short = [await paused()]
        await pg.evaluate("window.__other = false")
        await pg.wait_for_timeout(2400)
        short.append(await pg.evaluate(MOVES))
        #     … a longer clip: still while it plays past those 10 s; and the small window closed meanwhile: nothing starts later
        await pg.evaluate("""(() => { const v = document.querySelector('#pv'), t = Date.now(); window.__other = true;
          const own = () => Date.now() - t < 10000;
          Object.assign(window.LentaApp, { otherSound: () => window.__other || own(), sounds: () => (window.__other ? 1 : 0) + (own() ? 1 : 0) }); v.pause(); })()""")
        await pg.wait_for_timeout(13500)
        short.append(await paused())
        await pg.evaluate("window.lentaPipClosed(); window.__other = false")
        await pg.wait_for_timeout(3000)
        short.append(await paused())
        seen["pip_short"] = short
        await pg.evaluate("delete window.LentaApp; document.documentElement.classList.remove('pip')")
        await send(did, {"action": "play"})
        await pg.wait_for_timeout(1500)
        # 7. but a pause someone asked for stays: by command …
        await send(did, {"action": "pause"})
        await pg.wait_for_timeout(4000)
        seen["kept_remote"] = await pg.evaluate("document.querySelector('#pv').paused")
        # … and by hand on that device (a click on the picture)
        await send(did, {"action": "play"})
        await pg.wait_for_timeout(1500)
        await pg.evaluate("(() => { const e = document.querySelector('.player .center') || document.querySelector('#pv'); "
                          "e.dispatchEvent(new MouseEvent('click', { bubbles: true })); })()")
        await pg.wait_for_timeout(4000)
        d = dev(did)
        seen["kept_hand"] = (await pg.evaluate("document.querySelector('#pv').paused"), d.get("paused_by"))
        # 5. paused by Vlad in the mini player, then opened out by its own button: stays paused
        await send(did, {"action": "minimize"})
        await pg.wait_for_timeout(800)
        await pg.evaluate("(() => { const b = document.querySelector('.player.mini'); if (b) b.click(); })()")
        await pg.wait_for_timeout(3000)
        seen["chosen_pause"] = await pg.evaluate("document.querySelector('#pv') ? document.querySelector('#pv').paused : null")
        await send(did, {"action": "stop"})
        await pg.close()
        await ctx.close()
        # 8. the cold start of 18 Nov: the engine ignores the first requests to play. LENTA must notice
        # the film never got going and start it — not leave it standing.
        ctx = await b.new_context(viewport={"width": 1280, "height": 720})
        await ctx.add_init_script(EAT_PLAY)
        pg = await ctx.new_page()
        await signin(pg, query)
        before = {d["device_id"] for d in devices()}
        new = None
        for _ in range(30):
            await asyncio.sleep(0.5)
            fresh = [d["device_id"] for d in devices() if d["device_id"] not in before or d["device_id"] != did]
            fresh = [x for x in fresh if x != did]
            if fresh:
                new = fresh[-1]
                break
        seen["cold_open"] = await send(new, {"action": "open", "item_id": ep}) if new else {}
        await pg.wait_for_timeout(13000)
        seen["cold_after"] = await pg.evaluate(MOVES)
        if new:
            await send(new, {"action": "stop"})
        await b.close()
    return seen


async def touch_bar():
    """9. On a phone the bar under the film has Pause beside Stop (until 1.41.1 it had only Stop), and everything in it fits."""
    got = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        for name, w, h in (("upright", 340, 660), ("sideways", 800, 360)):
            ctx = await b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True)
            await ctx.request.post(BASE + "/api/auth/login", data={"username": "admin", "password": "secret123"})
            pg = await ctx.new_page()
            await pg.goto(f"{BASE}/#/play/{ep}")
            await pg.wait_for_selector(".player.touch .dock-full", timeout=15000)
            await pg.wait_for_timeout(1500)
            got[name] = await pg.evaluate("""(() => {
              const all = [...document.querySelectorAll('.dock-full button')].filter(x => x.offsetWidth).map(x => [x.dataset.dk, x.getBoundingClientRect()]);
              const at = (n) => all.find(x => x[0] === n)?.[1];
              return { pause: !!at('toggle'), stop: !!at('stop'), fits: all.every(x => x[1].left >= 0 && x[1].right <= innerWidth),
                       apart: !!at('toggle') && !!at('stop') && at('toggle').right <= at('stop').left }; })()""")
            await ctx.close()
        await b.close()
    return got


async def main():
    out = {}
    for tag, query, m47 in (("desktop", "", False), ("2017 build", "?tv=1&legacy=1", True)):
        try:
            out[tag] = await client(tag, query, m47)
        except Exception as e:                     # noqa: BLE001 — a crash is a failed check
            print(f"  ({tag}: the browser part stopped: {e})")
            out[tag] = {}
    return out


if ep:
    res = asyncio.run(main())
    for tag, s in res.items():
        print(f"\n{tag}")
        check(f"{tag}: the film plays to begin with ({s.get('first')})", s.get("first") == "moving")
        check(f"{tag}: after a restart the mini player is put back paused, and says so ({s.get('restored')})",
              s.get("restored") == ("paused", "restore", True))
        check(f"{tag}: 1. `open` of that film is done ({(s.get('open1') or {}).get('status')})",
              (s.get("open1") or {}).get("status") == "done")
        check(f"{tag}: 1. …and it PLAYS — the position moves ({s.get('after_open1')})", s.get("after_open1") == "moving")
        check(f"{tag}: a pause by command says so ({s.get('remote_paused')})", s.get("remote_paused") == ("paused", "remote"))
        check(f"{tag}: 2. the same `open` again ({(s.get('open2') or {}).get('status')})",
              (s.get("open2") or {}).get("status") == "done")
        check(f"{tag}: 2. …plays ({s.get('after_open2')})", s.get("after_open2") == "moving")
        check(f"{tag}: 3. `play` on a paused film is done ({(s.get('play') or {}).get('status')})",
              (s.get("play") or {}).get("status") == "done")
        check(f"{tag}: 3. …and it plays ({s.get('after_play')})", s.get("after_play") == "moving")
        check(f"{tag}: 4. a picture standing still is not reported as playing ({s.get('frozen_state')})",
              s.get("frozen_state") in ("buffering", "paused"))
        check(f"{tag}: 3. `play` on a standing picture rebuilds it and is done ({s.get('play_frozen')})",
              (s.get("play_frozen") or {}).get("status") == "done")
        check(f"{tag}: 3. …and it moves again ({s.get('after_play_frozen')})", s.get("after_play_frozen") == "moving")
        check(f"{tag}: 4. …and is reported as playing again ({s.get('moving_state')})", s.get("moving_state") == "playing")
        pd = s.get("play_dead") or {}
        check(f"{tag}: 3. a picture that cannot be made to move is `failed`/`stalled`, never ok ({pd})",
              pd.get("status") == "failed" and pd.get("reason") == "stalled")
        check(f"{tag}: 6. a pause nobody asked for is answered by playing again ({s.get('device_pause')})",
              s.get("device_pause") == "moving")
        check(f"{tag}: 6b. in the phone's small window another app keeps the sound it took ({s.get('pip_other_app')})",
              s.get("pip_other_app") is True)
        check(f"{tag}: 6b. the small window's button plays, and its pause stays ({s.get('pip_button')})",
              s.get("pip_button") == ["moving", True])
        check(f"{tag}: 6c. the other app is silent: the film plays on, but not between two clips, nor after a pause by hand ({s.get('pip_goes_on')})",
              s.get("pip_goes_on") == [True, True, "moving", True])
        check(f"{tag}: 6d. after a short clip it plays on as soon, a long one is let be, and a closed window stays still ({s.get('pip_short')})",
              s.get("pip_short") == [True, "moving", True, True])
        check(f"{tag}: 7. a pause by command stays paused ({s.get('kept_remote')})", s.get("kept_remote") is True)
        check(f"{tag}: 7. a pause by hand stays paused and says `you` ({s.get('kept_hand')})", s.get("kept_hand") == (True, "you"))
        check(f"{tag}: 5. paused by hand in the mini player and opened out: stays paused ({s.get('chosen_pause')})",
              s.get("chosen_pause") is True)
        check(f"{tag}: 8. cold start, the engine ignoring play: `open` is done ({(s.get('cold_open') or {}).get('status')})",
              (s.get("cold_open") or {}).get("status") == "done")
        check(f"{tag}: 8. …and LENTA gets it moving by itself ({s.get('cold_after')})", s.get("cold_after") == "moving")

    print("\nthe bar under the film on a phone")
    for name, s in asyncio.run(touch_bar()).items():
        check(f"{name}: 9. Pause stands beside Stop, and everything fits ({s})", all(s.values()))

if lid:
    admin.call("DELETE", f"/api/admin/libraries/{lid}")
    for t in ("watch_state", ):
        con.execute(f"DELETE FROM {t} WHERE item_id IN (SELECT id FROM items WHERE library_id = ?)", (lid,))
    con.execute("DELETE FROM files WHERE library_id = ?", (lid,))
    con.execute("DELETE FROM items WHERE library_id = ?", (lid,))
    con.execute("DELETE FROM libraries WHERE id = ?", (lid,))
    con.commit()
shutil.rmtree(MEDIA, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
raise SystemExit(1 if fails else 0)
