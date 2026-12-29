"""Watching back: a channel of an internet provider from any moment of the last day (1.40.0).

Vlad, 29 Dec: "allow rewind back of 24 hours for example", and "dont break it at any cost". NetTV says in its list how the
past of a channel is asked for; checked on his server the same night. The provider here says it the same way, writes down
which moment was asked for, and sends that moment: a minute here is always the same minute, so its picture can be told.

    python3 tests/test_watch_back.py        LENTA_ROOT=<tree> runs it against another version; SHOTS=<folder> keeps pictures
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine2017                                                             # noqa: E402
import provider                                                               # noqa: E402
import shelf                                                                  # noqa: E402

fails = 0
SHOTS = os.environ.get("SHOTS")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({str(more)[:400]})' if more != '' and not ok else ''}", flush=True)


pr = provider.Provider()
srv = shelf.Server()
A = srv.admin
said = []


def ask(method, path, body=None, who=A):
    r = who(method, path, body) if body is not None else who(method, path)
    said.append((path, r.decode("utf-8", "replace") if isinstance(r, bytes) else json.dumps(r, ensure_ascii=False)))
    return r


def channels():
    return {c["name"]: c for c in ask("GET", "/api/livetv/channels")["channels"]}


def back(name, ago, screen="one", at=None):
    pr.asked.clear()
    t = time.time()
    r = ask("POST", f"/api/livetv/channels/{ch[name]['id']}/watch", {"screen": screen, "at": at or t - ago})
    return r, t


def holds(r):
    x = ask("GET", f"{r['url']}?token={r['token']}")
    x = x.decode() if isinstance(x, bytes) else str(x)
    return sum(float(q) for q in re.findall(r"#EXTINF:([\d.]+)", x)), x


def leave(r):
    A("DELETE", f"/api/livetv/live/{r['id']}?token={r['token']}")


try:
    srv.sql("INSERT INTO libraries (id, name, kind, paths, position, created_at) VALUES (9, 'Live TV', 'livetv', '[]', 9, 1)")
    print("1. What the list says")
    A("POST", "/api/admin/livetv/playlists", {"name": "NetTV", "url": pr.address()})
    end = time.time() + 20
    while time.time() < end and not channels():
        time.sleep(0.3)
    time.sleep(2)
    ch = channels()
    check("nothing can be gone back in when the list does not say so", all(c.get("back") == 0 for c in ch.values()), {k: c.get("back") for k, c in ch.items()})
    pr.back = {"Nova HD": "default", "БНТ 1 HD": "append", "RING BG HD": "shift", "Travel TV": "other"}
    srv.sql("UPDATE tv_sources SET config = json_remove(config, '$.back')")          # as a list read by 1.39.0 is stored
    before = pr.lists["AA:01"]
    srv.proc.terminate()
    srv.proc.wait(20)
    srv.proc = subprocess.Popen([sys.executable, "-m", "lenta"], env=srv.env, stdout=srv.log, stderr=srv.log)
    for _ in range(80):
        try:
            urllib.request.urlopen(srv.base + "/api/server", timeout=2)
            break
        except OSError:
            time.sleep(0.25)
    end = time.time() + 40
    while time.time() < end and not any(c.get("back") for c in (A("GET", "/api/livetv/channels") or {}).get("channels", [])):
        time.sleep(0.5)
    ch = channels()
    check("after the update the list is read once more by itself, and the channels that can are marked",
          {k: c.get("back") for k, c in ch.items() if c.get("back")} == {"Nova HD": 24, "БНТ 1 HD": 24, "RING BG HD": 12}, {k: c.get("back") for k, c in ch.items()})
    check("once, not every minute", pr.lists["AA:01"] - before == 1, pr.lists["AA:01"] - before)

    print("2. The stream")
    r, t = back("Nova HD", 3600)
    check("an hour ago starts in under three seconds", A.status == 200 and time.time() - t < 3, (A.status, time.time() - t, r))
    asked = pr.asked[0][1] if pr.asked else {}
    check("the provider was asked for that very second, for an hour from it", abs(int(asked.get("utc", 0)) - (t - 3600)) < 2 and asked.get("duration") == "3600"
          and abs(int(asked.get("lutc", 0)) - t) < 5, asked)
    time.sleep(9)
    got, text = holds(r)
    check("no more is taken than half a minute ahead", 25 < got < 60, got)
    check("nothing of it slides away, and a television begins at its beginning", "MEDIA-SEQUENCE:0" in text and "EVENT" in text and "TIME-OFFSET=0" in text and "ENDLIST" not in text, text[:300])
    time.sleep(24)
    got, text = holds(r)
    moments = [int(p["utc"]) for _, p in pr.asked]
    check("where one piece ends the next goes on, to the second", len(moments) > 1 and all(27 <= b - a <= 30 for a, b in zip(moments, moments[1:])) and got > 45, (moments, got))
    leave(r)
    # 1.40.1: a television's own player goes on three pieces from the end of a list that has none yet. The list grew by seven at
    # once, and it left out four and broke at the hole. Its list grows with what it takes.
    r, t = back("Nova HD", 3600)
    time.sleep(7)
    names = lambda step="&step=1": re.findall(r"seg(\d{5})", (lambda x: x.decode() if isinstance(x, bytes) else str(x))(A("GET", f"{r['url']}?token={r['token']}{step}")))
    taken, holes = -1, []
    first, every = names(), names("")
    for _ in range(5):
        now3 = [int(x) for x in names()]
        nxt = now3[-3] if len(now3) > 2 else now3[0]
        holes += [(taken, nxt)] if nxt > taken + 1 else []
        for x in now3:
            if x > taken:
                A("GET", f"/api/livetv/live/{r['id']}/seg{x:05d}.{'m4s' if os.environ.get('LENTA_DEV_VP9') else 'ts'}?token={r['token']}")
        taken = max(now3)
        time.sleep(.3)
    check("a television's own player is shown three pieces at a time, and never has a hole to jump over", len(first) == 3 and len(every) > 8 and not holes and taken >= len(every) - 3, (first, len(every), holes, taken))
    js = (Path(shelf.ROOT) / "web/js/player.js").read_text()
    check("and every such player asks for it", js.count("video.src = P.live.back ? `${url}&step=1` : url;") == 2)
    leave(r)
    r, t = back("БНТ 1 HD", 0, at=time.time() - 5 * 86400)
    check("further back than a day is a day", A.status == 200 and 86400 - 120 < t - r["from"] < 86400, r)
    check("the other ways of asking are understood too", re.fullmatch(r"\d{10}", pr.asked[0][1].get("utc", "")) is not None, pr.asked)
    leave(r)
    pr.archive = "now"
    r, t = back("RING BG HD", 40)
    time.sleep(35)
    got, text = holds(r)
    check("forty seconds ago, from a provider that sends only what has been: it goes on", got > 55 and len(pr.asked) > 1, (got, pr.asked))
    leave(r)
    pr.archive = "none"
    r, t = back("Nova HD", 600)
    check("a moment the provider does not have is said in words, at once", A.status == 504 and "did not send this moment" in json.dumps(r) and time.time() - t < 6, (A.status, r))
    pr.archive = "whole"
    r, t = back("Travel TV", 600)
    check("and a channel that cannot", A.status == 409 and "cannot be watched back" in json.dumps(r), (A.status, r))

    print("3. One place at the provider")
    live = ask("POST", f"/api/livetv/channels/{ch['Nova HD']['id']}/watch", {"screen": "tv"})
    r, t = back("Nova HD", 600, screen="phone")
    check("somebody else watches it live: going back is refused, in words", A.status == 409 and "at a time" in json.dumps(r), (A.status, r))
    check("and what they watch goes on", holds(live)[0] > 1 and pr.on() == ["Nova HD"], pr.on())
    r, t = back("Nova HD", 600, screen="tv")
    check("the one who watches it can go back", A.status == 200, (A.status, r))
    log = A("GET", f"/api/admin/livetv/live/{r['id']}/log")
    check("the log says from when", any(" on" in x and "from " in x for x in log["lines"]), log["lines"])
    said.append(("log", json.dumps(log, ensure_ascii=False)))
    leave(r)
    ask("GET", "/api/admin/livetv")
    ask("GET", f"/api/livetv/epg?start={time.time() - 80000}&hours=24")
    theirs = re.compile("|".join([re.escape(pr.base.split("//")[1]), "AA:0[1-9]", r"/play/K\d", "catchup", r"utc=\d"]))
    leaks = [(p, theirs.search(x)[0]) for p, x in said if theirs.search(x)]
    check("no answer carries an address of the provider, nor how its past is asked for", not leaks, leaks[:3])

    print("4. The guide keeps the day behind")
    sid, uid = srv.sql("SELECT source_id, uid FROM tv_channels WHERE name = 'Nova HD'")[0]
    now = time.time()
    srv.sql("INSERT INTO tv_programmes (source_id, uid, event_id, start, stop, title, updated_at) VALUES (?,?,1,?,?,'Снощи',1)", (sid, uid, now - 20 * 3600, now - 19 * 3600))
    A("POST", f"/api/admin/livetv/sources/{sid}/scan")
    time.sleep(4)
    rows = [x[0] for x in srv.sql("SELECT title FROM tv_programmes WHERE uid = ? ORDER BY start", (uid,))]
    check("a new guide does not take last night away", rows[:1] == ["Снощи"] and len(rows) > 3, rows)

    async def main():
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            b = await p.chromium.launch(args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required", "--mute-audio"])
            now = int(time.time())
            srv.sql("DELETE FROM tv_programmes WHERE uid = ?", (uid,))
            for i, (a, z, what) in enumerate(((-7200, -3600, "Филм"), (-3600, -1500, "Новини"), (-1500, 2100, "Сериал"), (2100, 5700, "Мач"))):
                srv.sql("INSERT INTO tv_programmes (source_id, uid, event_id, start, stop, title, updated_at) VALUES (?,?,?,?,?,?,1)", (sid, uid, i + 1, now + a, now + z, what))
            errors = []

            async def device(year=None, **k):
                c = await b.new_context(**({"viewport": {"width": 1280, "height": 720}} | k))
                q = await engine2017.become(c, year) if year in engine2017.GONE else ""
                await c.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
                g = await c.new_page()
                g.on("pageerror", lambda e: errors.append(f"{e} {getattr(e, 'stack', '')}"[:500]))
                await g.goto(f"{srv.base}/{'?tv=1' + q if year else ''}#/library/9")
                await g.wait_for_selector(".tv-card")
                return g

            see = """() => { const v = document.querySelector('#pv'), q = (s) => document.querySelector('.dock-full ' + s); return { badge: q('.dk-live')?.textContent || '', what: q('.dk-s')?.textContent || '',
                bar: parseFloat(q('.dk-done')?.style.width || '-1'), t: v ? v.currentTime : -1, w: v ? v.videoWidth : 0, paused: v ? v.paused : null, said: document.querySelector('.message')?.innerText || '' } }"""

            async def on(g, secs=15):
                """Wait for a picture that moves, and say what the bar says."""
                last = -1
                for _ in range(int(secs * 4)):
                    s = await g.evaluate(see)
                    if s["w"] and not s["paused"] and s["t"] > last >= 0:
                        await g.wait_for_timeout(400)
                        return await g.evaluate(see) | {"moves": True}
                    last = s["t"]
                    await g.wait_for_timeout(250)
                return await g.evaluate(see) | {"moves": False}

            press = lambda g, n: g.evaluate("n => document.querySelector(`.dock-full [data-dk=${n}]`).click()", n)
            gap = lambda: int(pr.asked[-1][1]["lutc"]) - int(pr.asked[-1][1]["utc"]) if pr.asked else None

            async def end(g):
                if await g.evaluate("!!document.querySelector('#player')"):
                    await g.evaluate("dispatchEvent(new CustomEvent('lenta:back', { cancelable: true, detail: {} }))")
                    await g.wait_for_timeout(900)

            async def shot(g, name):
                if SHOTS:
                    Path(SHOTS).mkdir(exist_ok=True)
                    await g.screenshot(path=f"{SHOTS}/{name}.png")

            print("5. On a computer")
            g = await device()
            marks = await g.evaluate("() => [...document.querySelectorAll('.tv-card')].filter(c => c.querySelector('.tv-back')).map(c => c.querySelector('.tv-card-name').textContent)")
            check("the clock is on the channels that can, and on no other", sorted(marks) == sorted(["Nova HD", "БНТ 1 HD", "RING BG HD"]), marks)
            await shot(g, "cards")
            await g.evaluate("id => { location.hash = '#/play/live/' + id }", ch["Eurosport"]["id"])
            s = await on(g)
            plain = await g.evaluate("() => [!!document.querySelector('.dock-full .dk-seek'), !!document.querySelector('.dock-full .dk-live-rail'), document.querySelector('.dock-full .dk-time').innerText.trim(), !!document.querySelector('.dock-full [data-dk=back]')]")
            check("a channel that cannot is as it was: LIVE, no bar, nothing to skip", s["moves"] and plain == [False, True, "LIVE", False], (s, plain))
            await g.keyboard.press("ArrowLeft")
            await g.wait_for_timeout(800)
            check("and ◀ does nothing there", (await on(g))["moves"] and not pr.asked[-1:] or pr.asked[-1][0] != "Eurosport")
            await end(g)
            await g.evaluate("id => { location.hash = '#/play/live/' + id }", ch["Nova HD"]["id"])
            s = await on(g)
            check("one that can has a bar for the programme that is on, and stands at now", s["moves"] and s["badge"] == "LIVE" and "Сериал" in s["what"] and 40 < s["bar"] < 46, s)
            await shot(g, "live")
            pr.asked.clear()
            for _ in range(6):
                await press(g, "back")
            s = await on(g)
            check("six presses of ten seconds are a minute back, asked for once", s["moves"] and len(pr.asked) == 1 and 60 <= gap() <= 90 and s["badge"].startswith("−1:"), (s, pr.asked, gap()))
            await press(g, "prev")
            s = await on(g)
            check("From the beginning goes to where the programme began", s["moves"] and abs(int(pr.asked[-1][1]["utc"]) - (now - 1500)) < 3 and s["bar"] < 1 and "Сериал" in s["what"], (s, pr.asked[-1:]))
            await shot(g, "beginning")
            await press(g, "prev")
            s = await on(g)
            check("pressed again, to the one before, and the bar is now that one's", s["moves"] and "Новини" in s["what"] and abs(int(pr.asked[-1][1]["utc"]) - (now - 3600)) < 3, s)
            n = len(pr.asked)
            await g.wait_for_timeout(1500)
            await press(g, "fwd")
            s = await on(g)
            check("30 seconds on", s["moves"] and s["bar"] * 21 > 25 and s["bar"] < 5, s)
            box = await g.evaluate("() => { const r = document.querySelector('.dock-full .dk-seek').getBoundingClientRect(); return [r.left, r.top, r.width, r.height] }")
            tip = ""
            for n in range(6):                                          # the bar may be drawn anew right after a start
                await g.mouse.move(box[0] + box[2] * (0.4 + n / 50), box[1] + box[3] / 2)
                await g.wait_for_timeout(150)
                tip = tip or await g.evaluate("document.querySelector('.dock-full .dk-tipt').textContent")
            check("the bar says the time of day under the mouse", re.fullmatch(r"\d\d?:\d\d( [AP]M)?", tip) is not None, tip)
            await g.mouse.click(box[0] + box[2] * 0.5, box[1] + box[3] / 2)
            s = await on(g)
            check("and a press on it goes there", s["moves"] and 48 < s["bar"] < 53, s)
            await press(g, "toggle")
            await g.wait_for_timeout(1500)
            held = (await g.evaluate(see))["t"]
            await press(g, "toggle")
            s = await on(g)
            check("a short pause goes on where it stood", s["moves"] and held <= s["t"] < held + 4, (held, s))
            await press(g, "next")
            s = await on(g)
            check("Next programme", s["moves"] and "Сериал" in s["what"] and s["bar"] < 1, s)
            await g.wait_for_timeout(32000)
            s = await on(g)
            check("it goes on past the end of a piece", s["moves"] and s["t"] > 33 and not s["said"], s)
            await press(g, "golive")
            s = await on(g)
            check("Back to live", s["moves"] and s["badge"] == "LIVE" and pr.on() == ["Nova HD"], (s, pr.on()))

            print("6. A long pause")
            await press(g, "toggle")
            at = time.time()
            await g.wait_for_timeout(78000)
            check("after a minute the provider is let go", not pr.on(), pr.on())
            s = await g.evaluate(see)
            check("the bar says how long it has been, and the picture stays", s["badge"].startswith("−1:") and s["w"] and s["paused"], s)
            pr.asked.clear()
            await press(g, "toggle")
            s = await on(g)
            check("and it goes on from where it was paused", s["moves"] and pr.asked and -12 < int(pr.asked[0][1]["utc"]) - at < 1, (s, pr.asked, at))

            print("7. When it is not to be had")
            await press(g, "golive")
            await on(g)
            pr.archive = "none"
            for _ in range(8):
                await press(g, "back")
            await g.wait_for_timeout(1500)
            words = await g.evaluate("() => document.querySelector('.toast')?.innerText || ''")
            s = await on(g)
            check("it says so, and the channel is on again, live", "did not send this moment" in words and s["moves"] and s["badge"] == "LIVE" and not s["said"], (words, s))
            pr.archive = "whole"
            await end(g)

            print("8. From the guide")
            await g.evaluate(f"() => {{ location.hash = '#/guide?t={int(now - 7200)}' }}")
            await g.wait_for_selector(".guide-prog")
            await shot(g, "guide")
            await g.click(".guide-prog:has-text('Филм')")
            await g.wait_for_selector(".modal .btn.primary")
            check("a programme that is over offers its beginning first", (await g.inner_text(".modal .btn.primary")).strip() == "From the beginning")
            await g.click(".modal .btn.primary")
            s = await on(g)
            check("and plays from there", s["moves"] and "Филм" in s["what"] and abs(int(pr.asked[-1][1]["utc"]) - (now - 7200)) < 3 and s["bar"] < 1, (s, pr.asked[-1:]))
            check("the address says the channel only, so a page loaded again starts with now", "?at=" not in g.url, g.url)
            await end(g)
            check("Back leads to the guide, at the hour it was", "#/guide" in g.url and await g.evaluate("!!document.querySelector('.guide-prog')"), g.url)
            await g.evaluate(f"() => {{ location.hash = '#/play/live/{ch['Nova HD']['id']}?at={now - 3000}' }}")
            await on(g)
            await g.evaluate("location.hash = '#/library/1'")
            await g.wait_for_timeout(2500)
            small = """() => { const v = document.querySelector('#pv'), b = document.querySelector('.musicbar .dk-live'); return { mini: !!document.querySelector('.player.mini'), t: v ? v.currentTime : -1, paused: v?.paused, badge: b?.textContent || '' } }"""
            one = await g.evaluate(small)
            await g.wait_for_timeout(1000)
            two = await g.evaluate(small)
            check("another page: it goes on small, still in the past", two["mini"] and not two["paused"] and two["t"] > one["t"] and two["badge"].startswith("−5"), (one, two))
            await g.evaluate("document.querySelector('.musicbar [data-dk=golive]').click()")
            await g.wait_for_timeout(4000)
            two = await g.evaluate(small)
            check("and Back to live is there too", two["mini"] and not two["paused"] and two["badge"] == "LIVE", two)
            await g.evaluate("document.querySelector('.musicbar [data-dk=stop]').click()")
            await g.wait_for_timeout(800)
            await g.context.close()

            print("9. On the other screens")
            for name, year, k in (("the TV of 2017", 2017, {}), ("a TV of 2020", 2020, {}), ("a TV of 2024", 2024, {})):
                g = await device(year, viewport={"width": 1920, "height": 1080})
                await g.evaluate("id => { location.hash = '#/play/live/' + id }", ch["Nova HD"]["id"])
                s = await on(g, 25)
                check(f"{name}: live, with the bar", s["moves"] and s["badge"] == "LIVE" and s["bar"] > 40, s)
                pr.asked.clear()
                await g.evaluate("document.activeElement.blur()")
                for _ in range(5):
                    await g.keyboard.press("ArrowLeft")
                    await g.wait_for_timeout(60)
                s = await on(g, 25)
                check(f"{name}: ◀ five times is fifty seconds back", s["moves"] and len(pr.asked) == 1 and 45 <= gap() <= 80 and s["badge"].startswith("−"), (s, pr.asked, gap()))
                await g.keyboard.press("ArrowDown")
                await g.wait_for_timeout(500)
                await g.keyboard.press("ArrowLeft")
                await g.wait_for_timeout(250)                       # the ring moves with the next frame; nobody presses OK sooner
                await g.keyboard.press("Enter")
                s = await on(g, 25)
                check(f"{name}: the ring stays on the button it pressed", await g.evaluate("document.activeElement?.dataset?.dk") == "back" and s["moves"], (await g.evaluate("document.activeElement?.dataset?.dk"), s, pr.asked))
                for _ in range(8):
                    if await g.evaluate("document.activeElement?.dataset?.dk") == "golive":
                        break
                    await g.keyboard.press("ArrowLeft")
                    await g.wait_for_timeout(200)
                there = await g.evaluate("document.activeElement?.dataset?.dk")
                await shot(g, name.replace(" ", "-"))
                await g.keyboard.press("Enter")
                s = await on(g, 25)
                check(f"{name}: the remote gets to Back to live", there == "golive" and s["moves"] and s["badge"] == "LIVE", (there, s))
                await end(g)
                await g.context.close()
            g = await device(viewport={"width": 412, "height": 900}, has_touch=True, is_mobile=True)
            await g.evaluate("id => { location.hash = '#/play/live/' + id }", ch["Nova HD"]["id"])
            await on(g)
            pr.asked.clear()
            await g.wait_for_selector(".transport [data-a=back10]:not([hidden])", timeout=5000)
            for _ in range(4):
                await g.evaluate("document.querySelector('.transport [data-a=back10]').click()")
            s = await on(g)
            check("a phone: the round button goes back", s["moves"] and pr.asked and 35 <= gap() <= 70, (s, pr.asked))
            wide = await g.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
            await shot(g, "phone")
            check("a phone: nothing is wider than the screen", wide[0] <= wide[1], wide)
            await end(g)
            check("no error on any page", not errors, errors[:3])
            await b.close()

    asyncio.run(main())
finally:
    srv.stop()
print(f"\n{'ALL PASS' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
