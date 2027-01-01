"""A film taken up in the middle begins where it was asked to, picture and sound together (1.38.5).

FFmpeg began one keyframe too early in MKV films with B-frames (nearly all of them): picture first, sound up to ten seconds
later. Chrome often showed nothing at all then. Films with open groups lost their settings (SPS, PPS) on the way as well.

    python3 tests/test_resume.py        LENTA_ROOT=<tree> runs it against another version
    LENTA_H264_CHROMIUM=<path>          a Chromium that plays H.264, for the part in a browser (npm: @sparticuz/chromium)
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("LENTA_ROOT", str(Path(__file__).resolve().parents[1]))
ROOT = Path(os.environ["LENTA_ROOT"])
FF, FP = os.environ.get("LENTA_FFMPEG", "ffmpeg"), os.environ.get("LENTA_FFPROBE", "ffprobe")
CHROME = os.environ.get("LENTA_H264_CHROMIUM") or "/tmp/chromium"
ok = bad = 0


def check(what, good, more=""):
    global ok, bad
    ok, bad = ok + bool(good), bad + (not good)
    print(("  ok  " if good else "FAIL  ") + what + (f"  [{more}]" if more and not good else ""), flush=True)


work = Path(tempfile.mkdtemp(prefix="lenta-resume-"))
FILMS = {"closed": "keyint=240:min-keyint=240:scenecut=0:bframes=3",
         "open": "keyint=240:min-keyint=24:scenecut=0:bframes=3:open-gop=1:bluray-compat=1",
         "often": "keyint=24:min-keyint=1:bframes=3:open-gop=1:bluray-compat=1:ref=4"}
for name, x in FILMS.items():
    subprocess.run([FF, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=24000/1001:d=100,noise=alls=12:allf=t",
                    "-f", "lavfi", "-i", "sine=f=300:d=100", "-c:v", "libx264", "-preset", "medium", "-crf", "30", "-pix_fmt", "yuv420p",
                    "-x264-params", x, "-c:a", "ac3", "-ac", "6", str(work / f"{name}.mkv")], check=True)
for kind in ("mp4", "ts"):
    subprocess.run([FF, "-v", "error", "-y", "-i", str(work / "closed.mkv"), "-map", "0", "-c", "copy", str(work / f"closed.{kind}")], check=True)

import shelf                                                                    # noqa: E402
s = shelf.Server()
ids = [r[0] for r in s.sql("SELECT i.id FROM items i JOIN files f ON f.item_id=i.id WHERE i.kind='movie' AND i.library_id=1 LIMIT 5")]
item = {}
for iid, f in zip(ids, [work / "closed.mkv", work / "open.mkv", work / "often.mkv", work / "closed.mp4", work / "closed.ts"]):
    item[f.name] = iid
    s.sql("UPDATE files SET path=?,size=?,duration=100,container=?,video_codec='h264',width=320,height=180,pix_fmt='yuv420p',bitrate=500000,"
          "audio=?,subtitles='[]' WHERE item_id=?", (str(f), f.stat().st_size, {".mkv": "matroska", ".mp4": "mp4", ".ts": "mpegts"}[f.suffix],
                                                     json.dumps([{"index": 1, "codec": "ac3", "channels": 6, "lang": "en"}]), iid))
CAPS = {"containers": ["mp4"], "video": ["h264"], "audio": ["aac"]}


def start(name, at, **more):
    info = s.admin("POST", "/api/playback", {"item_id": item[name], "start": at, "caps": CAPS, **more})
    base = info["url"].rsplit("/", 1)[0]
    text = s.admin("GET", info["url"])
    text = text.decode() if isinstance(text, bytes) else str(text)
    first = re.search(r"^[^#\s].*\.ts.*$", text, re.M).group(0)
    piece = work / "piece.ts"
    piece.write_bytes(s.admin("GET", base + "/" + first))
    s.admin("DELETE", f"/api/hls/{info['session_id']}")
    pk = json.loads(subprocess.run([FP, "-v", "quiet", "-show_entries", "packet=codec_type,pts_time", "-of", "json", str(piece)],
                                   capture_output=True).stdout or b"{}").get("packets", [])
    at = {k: min((float(p["pts_time"]) for p in pk if p["codec_type"] == k and "pts_time" in p), default=None) for k in ("video", "audio")}
    raw = subprocess.run([FF, "-v", "quiet", "-i", str(piece), "-map", "0:v", "-c", "copy", "-f", "data", "-"], capture_output=True).stdout
    kinds = [raw[m.end()] & 31 for m in re.finditer(b"\x00\x00\x01", raw)][:12]
    return info, at["video"], at["audio"], kinds


async def browser():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required", "--mute-audio"])

        async def play(name, at, spoil=False, secs=12):
            c = await b.new_context(viewport=dict(width=1280, height=720))
            await c.request.post(s.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
            g = await c.new_page()
            asked, first = [], []
            g.on("request", lambda r: asked.append(r.post_data_json) if r.url.endswith("/api/playback") else None)
            if spoil:                             # the first stream's pieces cannot be read; the ones after it can
                async def spoiled(route):
                    sid = route.request.url.split("/hls/")[1].split("/")[0]
                    first[:] = first or [sid]
                    if sid != first[0]:
                        return await route.continue_()
                    r = await route.fetch()
                    body = await r.body()
                    for t in (b"\x00\x00\x01\x67", b"\x00\x00\x01\x68"):
                        body = body.replace(t, b"\x00\x00\x01\x0c")
                    await route.fulfill(response=r, body=body)
                await g.route(re.compile(r"/hls/.*\.ts"), spoiled)
            await g.goto(s.base + "/#/")
            await g.wait_for_timeout(600)
            t0, moved, last = time.time(), None, None
            await g.evaluate("h => { location.hash = h }", f"#/play/{item[name]}?t={at}")
            while time.time() - t0 < secs and not moved:
                v = await g.evaluate("() => { const v = document.querySelector('#pv'); return v && [v.currentTime, v.readyState, v.getVideoPlaybackQuality().totalVideoFrames] }")
                if v and last and v[0] > last[0] + .05 and v[1] >= 3 and v[2] > 3:
                    moved = time.time() - t0
                last = v
                await g.wait_for_timeout(200)
            await c.close()
            return moved, asked
        for name in ("closed.mkv", "open.mkv", "often.mkv"):
            for at in (0, 33.3, 61, 77.7):
                moved, asked = await play(name, at)
                check(f"{name} at {at} s shows a moving picture, asked for once", moved and len(asked) == 1, (moved, len(asked)))
        moved, asked = await play("closed.mkv", 33.3, spoil=True, secs=20)
        check("a stream the browser cannot read is not asked for again the same way", len(asked) >= 2 and asked[1].get("convert"), [a.get("convert") for a in asked])
        check("it is converted, and plays", bool(moved), moved)
        check("from the place that was asked for", len(asked) >= 2 and abs(asked[1]["start"] - 33.3) < 1.5, [a["start"] for a in asked])
        await b.close()

try:
    print("1. The first piece: picture and sound begin together, on the keyframe LENTA told the player about")
    for name in item:
        for at in (33.3, 61.0, 77.7):
            info, v, a, kinds = start(name, at)
            o = info.get("origin") or 0
            key = info["offset"] + o
            check(f"{name} at {at}: {info['mode']}", v is not None and a is not None and abs(v - key) < .2 and abs(a - v) < .4 and info["offset"] <= at + .01,
                  dict(key=key, video=v, audio=a))
            if name.startswith("closed"):
                check(f"{name} at {at}: nothing is wrong with it, so it is not converted", info["mode"] == "remux", info["mode"])
            check(f"{name} at {at}: the picture's settings come first", 7 in kinds and 8 in kinds and kinds.index(7) < 5, kinds)
    print("2. A keyframe no browser can begin on is found out beforehand")
    sys.path.insert(0, str(ROOT / "server"))
    from lenta import api_playback as A                                         # noqa: E402
    f = str(work / "often.mkv")
    keys = [float(x.split(",")[0]) for x in subprocess.run([FP, "-v", "error", "-select_streams", "v", "-show_entries", "packet=pts_time,flags", "-of",
            "csv=p=0", f], capture_output=True, text=True).stdout.split() if ",K" in x]
    begins = float(subprocess.run([FP, "-v", "error", "-show_entries", "format=start_time", "-of", "csv=p=0", f], capture_output=True, text=True).stdout or 0)
    keys = [k - begins for k in keys]                       # the film's own time, which is what the server counts in
    clean = getattr(A, "_starts_cleanly", None)
    verdict, slowest = [], 0.0
    for k in keys[1:60] if clean else []:
        t0 = time.time()
        verdict.append((k, clean(f, k)))
        slowest = max(slowest, time.time() - t0)
    no = [k for k, good in verdict if not good]
    check("the test film has such keyframes, and good ones", no and len(no) < len(verdict), (len(no), len(verdict)))
    check("each answer comes at once, a no as well", verdict and slowest < 2, f"{slowest:.1f} s")
    if no:
        info, *_ = start("often.mkv", no[0] + .1)
        check("such a start is converted", info["mode"] == "transcode", info["mode"])
        info, *_ = start("often.mkv", next(k for k, good in verdict if good) + .1)
        check("a good one is not", info["mode"] == "remux", info["mode"])
    info, *_ = start("closed.mkv", 33.3, convert=True)
    check("the page can ask for a converted one", info["mode"] == "transcode", info["mode"])
    print("3. In a browser that plays H.264")
    if Path(CHROME).exists():
        asyncio.run(browser())
    else:
        print("  --  left out: no Chromium with H.264 here (LENTA_H264_CHROMIUM)")
finally:
    s.stop()
    shutil.rmtree(work, ignore_errors=True)
print(f"\n{ok} ok, {bad} failed")
sys.exit(1 if bad else 0)
