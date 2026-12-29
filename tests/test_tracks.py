"""Video and Audio beside Subtitles on a title's page, and the soundtrack picked there (1.39.0).

    python3 tests/test_tracks.py        LENTA_ROOT=<tree> runs it against another version; SHOTS=<folder> keeps pictures
"""
import array
import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("LENTA_ROOT", str(Path(__file__).resolve().parents[1]))
FF, FP = os.environ.get("LENTA_FFMPEG", "ffmpeg"), os.environ.get("LENTA_FFPROBE", "ffprobe")
SHOTS = os.environ.get("SHOTS")
ok = bad = 0


def check(what, good, more=""):
    global ok, bad
    ok, bad = ok + bool(good), bad + (not good)
    print(("  ok  " if good else "FAIL  ") + what + (f"  [{more}]" if more != "" and not good else ""), flush=True)


work = Path(tempfile.mkdtemp(prefix="lenta-tracks-"))
BG, EN = ("bul", "ac3", 2, 400, "Дублаж"), ("eng", "aac", 6, 1200, "")


def film(name, tracks, size="320x180", secs=40):
    cmd = [FF, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=24000/1001:d={secs}"]
    for t in tracks:
        cmd += ["-f", "lavfi", "-i", f"sine=f={t[3]}:r=48000:d={secs}"]
    cmd += ["-map", "0:v", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-x264-params", "keyint=48"]
    for i, t in enumerate(tracks):
        cmd += ["-map", f"{i + 1}:a", f"-c:a:{i}", t[1], f"-ac:a:{i}", str(t[2]), f"-metadata:s:a:{i}", f"language={t[0]}", f"-metadata:s:a:{i}", f"title={t[4]}"]
    subprocess.run(cmd + [str(work / name)], check=True)
    return work / name


two, big, one = film("two.mkv", [BG, EN]), film("two big.mkv", [EN, BG], "640x360"), film("one.mkv", [EN])
e1, e2 = film("e1.mkv", [BG, EN]), film("e2.mkv", [EN, BG])

import shelf                                                                    # noqa: E402
s = shelf.Server()
sys.path.insert(0, str(shelf.ROOT / "server"))
from lenta import probe                                                         # noqa: E402


def put(iid, f, new=False, **say):
    i = {**probe.summarize(str(f)), **say}
    row = {k: i.get(k) for k in ("container", "duration", "bitrate", "video_codec", "width", "height", "pix_fmt", "profile", "level", "refs", "fps", "hdr")}
    row.update(path=str(f), size=f.stat().st_size, audio=json.dumps(i["audio"]), subtitles="[]")
    if new:
        lib = s.sql("SELECT library_id FROM items WHERE id=?", (iid,))[0][0]
        row.update(item_id=iid, library_id=lib, mtime=1, added_at=1)
        s.sql(f"INSERT INTO files({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))
    else:
        s.sql(f"UPDATE files SET {','.join(k + '=?' for k in row)} WHERE item_id=?", (*row.values(), iid))
    return s.sql("SELECT id FROM files WHERE path=?", (str(f),))[0][0]


T2, HEVC, ONE = (s.sql("SELECT id FROM items WHERE title=?", (t,))[0][0] for t in ("Terminator 2: Judgment Day", "Interstellar", "Elf"))
small_id = put(T2, two)
put(ONE, one)
# as an HEVC film scanned long ago is stored: no profile
f3 = film("three.mkv", [EN])
put(HEVC, f3, video_codec="hevc", profile=None, pix_fmt="yuv420p10le", width=1920, height=1080, hdr=1)
E1 = s.sql("SELECT id FROM items WHERE kind='episode'")[0][0]
season, show = s.sql("SELECT parent_id FROM items WHERE id=?", (E1,))[0][0], s.sql("SELECT id FROM items WHERE kind='show'")[0][0]
put(E1, e1)
s.sql("INSERT INTO items(library_id,kind,key,title,sort_title,parent_id,parent_index,index_number,added_at,updated_at,matched) "
      "VALUES(3,'episode','e2','The Fuzzy Boots','The Fuzzy Boots',?,1,2,1,1,1)", (season,))
E2 = s.sql("SELECT id FROM items WHERE key='e2'")[0][0]
put(E2, e2, new=True)
CAPS = {"containers": ["mp4"], "video": ["h264"], "audio": ["aac"]}


def tone(item, index):
    """The pitch of what is really sent for this soundtrack."""
    info = s.admin("POST", "/api/playback", {"item_id": item, "start": 5, "caps": CAPS, "audio_index": index})
    s.admin("GET", info["url"])
    (work / "p.ts").write_bytes(s.admin("GET", info["url"].rsplit("/", 1)[0] + "/seg00000.ts"))
    s.admin("DELETE", f"/api/hls/{info['session_id']}")
    raw = array.array("h", subprocess.run([FF, "-v", "quiet", "-i", str(work / "p.ts"), "-map", "0:a", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                                          capture_output=True).stdout)[8000:16000]
    return max((400, 1200), key=lambda f: abs(sum(v * math.e ** (-2j * math.pi * f * n / 8000) for n, v in enumerate(raw))))


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required", "--mute-audio"])

        async def page(who="admin", q="", w=1280, h=800, **k):
            c = await b.new_context(viewport=dict(width=w, height=h), **k)
            await c.request.post(s.base + "/api/auth/login", data={"username": who, "password": shelf.PASSWORD})
            g = await c.new_page()
            g.asked, g.errors = [], []
            g.on("request", lambda r: g.asked.append(r.post_data_json) if r.url.endswith("/api/playback") else None)
            g.on("pageerror", lambda e: g.errors.append(str(e)[:200]))
            g.q = q
            return g

        async def go(g, h, wait="#audio-btn"):
            await g.goto("about:blank")
            await g.goto(f"{s.base}/{g.q}#{h}")
            if wait:
                await g.wait_for_selector(wait, timeout=15000)
            await g.wait_for_timeout(400)

        async def shot(g, name):
            if SHOTS:
                Path(SHOTS).mkdir(exist_ok=True)
                await g.screenshot(path=f"{SHOTS}/{name}.png")
        text = lambda g, q=".modal": g.inner_text(q)
        rows = lambda g: g.evaluate("() => [...document.querySelectorAll('.modal .tk')].map(b => [b.innerText.trim().replace(/\\s+/g, ' '), b.classList.contains('on')])")

        async def plays(g, item):
            """Which soundtrack the film asks for when Play is pressed."""
            g.asked.clear()
            await go(g, f"/play/{item}", wait="#pv")
            for _ in range(40):
                if g.asked:
                    break
                await g.wait_for_timeout(100)
            return (g.asked or [{}])[0]

        print("1. The buttons")
        g = await page()
        await go(g, f"/item/{T2}")
        order = await g.evaluate("() => [...document.querySelectorAll('.d-actions > *')].filter(b => !b.hidden).map(b => b.id).filter(Boolean).slice(-4)")
        check("Subtitles, Video, Audio, and then the three dots", order == ["subs-btn", "video-btn", "audio-btn", "more-btn"], order)
        pic = await g.evaluate("""() => ['subs', 'video', 'audio'].map(n => { const e = document.querySelector(`#${n}-btn`), r = e.getBoundingClientRect();
            return [Math.round(r.width), Math.round(r.height), Math.round(r.top), e.getAttribute('aria-label'), e.querySelector('svg').innerHTML] })""")
        check("of one size, in one line", len({tuple(x[:3]) for x in pic}) == 1, [x[:3] for x in pic])
        check("each with a picture and a name of its own", len({x[4] for x in pic}) == 3 and [x[3] for x in pic] == ["Subtitles", "Video", "Audio"])
        await shot(g, "buttons")
        for w in (1920, 1366, 1181, 1100, 900, 721, 412, 360):
            await g.set_viewport_size(dict(width=w, height=800))
            await g.wait_for_timeout(150)
            r = await g.evaluate("() => { const a = [...document.querySelectorAll('.d-actions > *')].filter(b => !b.hidden).map(b => b.getBoundingClientRect()); return [Math.max(...a.map(r => r.right)), document.documentElement.clientWidth, new Set(a.map(r => Math.round(r.top))).size] }")
            check(f"all of them on the screen at {w} px" + ("" if w <= 720 else ", in one row"), r[0] <= r[1] and (w <= 720 or r[2] == 1), r)
        await g.set_viewport_size(dict(width=1280, height=800))

        print("2. Video")
        await g.click("#video-btn")
        t = await text(g)
        check("says what the picture is", "SD (H.264 High)" in t and "320 × 180" in t and "SDR" in t and "MKV" in t and "two.mkv" in t, t)
        check("and offers nothing to pick with one version", not await rows(g))
        await shot(g, "video-one")
        await go(g, f"/item/{HEVC}")
        await g.click("#video-btn")
        t = await text(g)
        check("an HEVC film scanned long ago: 1080p (HEVC Main 10), HDR", "1080p (HEVC Main 10)" in t and "HDR" in t, t)

        print("3. Audio")
        await go(g, f"/item/{ONE}")
        await g.click("#audio-btn")
        t = await text(g)
        check("one soundtrack is just named: English (AAC 5.1)", "English (AAC 5.1)" in t and not await rows(g), t)
        await go(g, f"/item/{T2}")
        await g.click("#audio-btn")
        r = await rows(g)
        check("two are listed, with a tick at the one that plays", [x[1] for x in r] == [True, False] and "(AC3 Stereo)" in r[0][0] and "Дублаж" in r[0][0] and "English (AAC 5.1)" in r[1][0], r)
        check("which says it was chosen automatically", "Chosen automatically" in await text(g))
        await shot(g, "audio-two")
        await g.click(".modal .tk >> nth=1")
        await g.wait_for_timeout(400)
        r = await rows(g)
        check("a press on the other moves the tick", [x[1] for x in r] == [False, True], r)
        check("and says it is remembered for this film", "Remembered for this film" in await text(g))
        await shot(g, "audio-picked")
        first = json.loads(s.sql("SELECT audio FROM files WHERE item_id=?", (T2,))[0][0])
        bg, en = first[0]["index"], first[1]["index"]
        a = await plays(g, T2)
        check("Play asks for it", a.get("audio_index") == en, a.get("audio_index"))
        check("and that is what is sent", tone(T2, en) == 1200 and tone(T2, bg) == 400)
        a = await plays(await page(), T2)
        check("another browser of the same account knows it too", a.get("audio_index") == en, a.get("audio_index"))
        a = await plays(await page("guest"), T2)
        check("somebody else's account does not", a.get("audio_index") in (None, bg), a.get("audio_index"))
        await go(g, f"/item/{T2}")
        await g.click("#audio-btn")
        check("the page shows it again later", [x[1] for x in await rows(g)] == [False, True])
        await g.click(".modal .tk-auto")
        await g.wait_for_timeout(400)
        check("Choose automatically again puts it back", [x[1] for x in await rows(g)] == [True, False] and "Chosen automatically" in await text(g))
        a = await plays(g, T2)
        check("and Play follows", a.get("audio_index") in (None, bg), a.get("audio_index"))

        print("4. Settings, and a pick over them")
        s.admin("PUT", "/api/me/prefs", {"audio_lang": "en"})
        g = await page()
        await go(g, f"/item/{T2}")
        await g.click("#audio-btn")
        check("with English in Settings the tick is at English", [x[1] for x in await rows(g)] == [False, True])
        await g.click(".modal .tk >> nth=0")
        await g.wait_for_timeout(400)
        a = await plays(g, T2)
        check("Bulgarian picked for this film wins", a.get("audio_index") in (None, bg), a.get("audio_index"))
        s.admin("PUT", "/api/me/prefs", {"audio_lang": ""})

        print("5. Picked while the film plays")
        await go(g, f"/play/{T2}", wait="#pv")
        await g.wait_for_timeout(1500)
        await g.mouse.move(600, 300)
        await g.wait_for_timeout(200)
        await g.evaluate("() => document.querySelector('[data-dk=settings]').click()")
        await g.click('[data-ps="audio"]')
        await g.click('.menu button:has-text("English")')
        await g.wait_for_timeout(900)
        a = await plays(g, T2)
        check("the player's own menu is remembered as well", a.get("audio_index") == en, a.get("audio_index"))

        print("6. A film in two versions")
        big_id = put(T2, big, new=True)
        g = await page()
        await go(g, f"/item/{T2}")
        await g.click("#video-btn")
        r = await rows(g)
        now = next((i for i, x in enumerate(r) if x[1]), None)
        check("both are listed, one ticked", len(r) == 2 and now is not None, r)
        await shot(g, "video-two")
        files = [f["id"] for f in s.admin("GET", f"/api/items/{T2}")["files"]]
        other = files[1 - (now or 0)]
        await g.click(f".modal .tk >> nth={1 - (now or 0)}")
        await g.wait_for_timeout(400)
        check("the facts below follow", ("640 × 360" if other == big_id else "320 × 180") in await text(g), await text(g))
        await g.keyboard.press("Escape")
        check("and the list further down the page", await g.evaluate("() => document.querySelector('#version').value") == str(other))
        await g.click("#audio-btn")
        r = await rows(g)
        check("Audio finds the picked language in the other version, where it lies elsewhere", next((x[0] for x in r if x[1]), "").startswith("English"), r)
        a = await plays(g, T2)
        where = {f["id"]: {t["lang"]: t["index"] for t in f["audio"]} for f in s.admin("GET", f"/api/items/{T2}")["files"]}
        got = a.get("audio_index") or min(where[other].values())
        check("Play starts that version, in that language", a.get("file_id") == other and got == where[other]["en"], a)

        print("7. A show")
        g = await page()
        await go(g, f"/item/{show}")
        await g.click("#audio-btn")
        await g.wait_for_selector(".modal .tk")
        t = await text(g)
        check("the buttons are about the episode Play starts, and say which", "S1 E1" in t and "Luminous" in t, t)
        await g.click(".modal .tk:has-text('English')")
        await g.wait_for_timeout(400)
        check("a pick holds for the show", "Remembered for this show" in await text(g))
        await shot(g, "audio-show")
        w2 = {t["lang"]: t["index"] for t in s.admin("GET", f"/api/items/{E2}")["files"][0]["audio"]}
        w1 = {t["lang"]: t["index"] for t in s.admin("GET", f"/api/items/{E1}")["files"][0]["audio"]}
        a1, a2 = await plays(g, E1), await plays(g, E2)
        check("the next episode has it too, though it keeps it in another place", w1["en"] != w2["en"] and (a1.get("audio_index") or min(w1.values())) == w1["en"]
              and (a2.get("audio_index") or min(w2.values())) == w2["en"], (a1.get("audio_index"), a2.get("audio_index"), w1, w2))

        print("8. Every screen")
        for name, q, k in (("a phone", "", dict(w=412, h=900, has_touch=True, is_mobile=True)), ("a TV of 2023", "?tv=1", dict(w=1920, h=1080)),
                           ("a TV of 2019-22", "?tv=1&legacy=2", dict(w=1920, h=1080)), ("a TV of 2017-18", "?tv=1&legacy=1", dict(w=1920, h=1080))):
            g = await page(q=q, **k)
            await go(g, f"/item/{T2}")
            s.admin("PUT", f"/api/items/{T2}/tracks", {"audio_index": None})
            await go(g, f"/item/{T2}")
            if "TV" in name:
                await g.evaluate("() => document.querySelector('#play-btn').focus()")
                for _ in range(9):
                    if await g.evaluate("() => document.activeElement.id") == "audio-btn":
                        break
                    await g.keyboard.press("ArrowRight")
                    await g.wait_for_timeout(250)
                check(f"{name}: the remote gets to Audio", await g.evaluate("() => document.activeElement.id") == "audio-btn", await g.evaluate("() => document.activeElement.id"))
                await g.keyboard.press("Enter")
                await g.wait_for_selector(".modal .tk")
                await g.wait_for_timeout(300)
                want = await g.evaluate("() => [...document.querySelectorAll('.modal .tk')].findIndex(b => !b.classList.contains('on'))")
                for key in ("ArrowUp", "ArrowUp", "ArrowUp") + ("ArrowDown",) * want:
                    await g.keyboard.press(key)
                    await g.wait_for_timeout(250)
                await g.keyboard.press("Enter")
            else:
                await g.tap("#audio-btn")
                await g.wait_for_selector(".modal .tk")
                want = await g.evaluate("() => [...document.querySelectorAll('.modal .tk')].findIndex(b => !b.classList.contains('on'))")
                await g.tap(f".modal .tk >> nth={want}")
            await g.wait_for_timeout(600)
            r = await rows(g)
            check(f"{name}: another soundtrack can be picked", [i for i, x in enumerate(r) if x[1]] == [want], (want, r))
            box = await g.evaluate("() => { const r = document.querySelector('.modal').getBoundingClientRect(); return [r.left, r.right, innerWidth, Math.min(...[...document.querySelectorAll('.modal .tk')].map(b => b.getBoundingClientRect().height))] }")
            check(f"{name}: the window fits and its rows are rows", box[0] >= 0 and box[1] <= box[2] and box[3] > 36, box)
            await shot(g, re.sub(r"\W+", "-", name))
            check(f"{name}: no error on the page", not g.errors, g.errors)
        await b.close()

    print("9. The server")
    s.guest("PUT", f"/api/items/{T2}/tracks", {"audio_index": 99})
    check("a soundtrack that is not there is refused", s.guest.status == 404, s.guest.status)
    s.guest("PUT", f"/api/items/{T2}/tracks", {"file_id": 99999})
    check("a file of something else too", s.guest.status == 404, s.guest.status)
    private = s.sql("SELECT id FROM items WHERE library_id=4")[0][0]
    s.guest("PUT", f"/api/items/{private}/tracks", {"audio_index": None})
    check("and a film the account may not see", s.guest.status in (403, 404), s.guest.status)
    s.guest("PUT", f"/api/items/{show}/tracks", {"audio_index": None})
    check("a show itself has no soundtrack", s.guest.status == 400, s.guest.status)

try:
    asyncio.run(main())
finally:
    s.stop()
    shutil.rmtree(work, ignore_errors=True)
print(f"\n{ok} ok, {bad} failed")
sys.exit(1 if bad else 0)
