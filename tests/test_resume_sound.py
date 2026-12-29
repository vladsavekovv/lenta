"""A film goes on whatever state its soundtrack is in (1.38.6).

The Terminator, with a soundtrack somebody had added, stopped with "Attempting to append to the audio SourceBuffer, but it
does not exist": the first piece of the stream had no sound in it and a later one did. Holes in a soundtrack do that, and
sound lying far behind its picture in the file, and one that ends before the film.

    python3 tests/test_resume_sound.py    LENTA_ROOT=<tree> runs it against another version
    LENTA_H264_CHROMIUM=<path>            a Chromium that plays H.264, for the part in a browser
"""
import array
import asyncio
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("LENTA_ROOT", str(Path(__file__).resolve().parents[1]))
FF, FP = os.environ.get("LENTA_FFMPEG", "ffmpeg"), os.environ.get("LENTA_FFPROBE", "ffprobe")
CHROME = os.environ.get("LENTA_H264_CHROMIUM") or "/tmp/chromium"
LONG = 300
ok = bad = 0


def check(what, good, more=""):
    global ok, bad
    ok, bad = ok + bool(good), bad + (not good)
    print(("  ok  " if good else "FAIL  ") + what + (f"  [{more}]" if more and not good else ""), flush=True)


work = Path(tempfile.mkdtemp(prefix="lenta-sound-"))
ff = lambda *a: subprocess.run([FF, "-v", "error", "-y", *map(str, a)], check=True)


def lay_behind(src: Path, dst: Path, secs: int) -> None:
    """Sound that lies `secs` further back in the file than its own time says. No tool writes that, but such files exist:
    here every sound block of a film whose sound was moved on is given its old time back where it lies."""
    d = bytearray(src.read_bytes())

    def vint(p, whole=False):
        n, m = 1, 0x80
        while not d[p] & m:
            m, n = m >> 1, n + 1
        v = d[p] if whole else d[p] & (m - 1)
        for i in range(1, n):
            v = v << 8 | d[p + i]
        return v, n

    def walk(p, end):
        while p < end:
            i, a = vint(p, True)
            size, b = vint(p + a)
            q = p + a + b
            if size == (1 << (7 * b)) - 1:
                size = end - q
            if i in (0x18538067, 0x1F43B675, 0xA0):
                walk(q, min(q + size, end))
            elif i in (0xA3, 0xA1):
                track, n = vint(q)
                if track == 2:
                    struct.pack_into(">h", d, q + n, struct.unpack_from(">h", d, q + n)[0] - secs * 1000)
            p = q + size
    walk(0, len(d))
    dst.write_bytes(d)


# a beep of half a second at every full ten seconds, over a quiet hum
ff("-f", "lavfi", "-i", f"testsrc2=s=320x180:r=24000/1001:d={LONG}", "-f", "lavfi", "-i",
   f"aevalsrc='0.02*sin(200*PI*t)+0.6*sin(2000*PI*t)*lt(mod(t,10),0.5)':s=48000:d={LONG}", "-c:v", "libx264", "-preset", "veryfast",
   "-crf", "32", "-pix_fmt", "yuv420p", "-x264-params", "keyint=48:bframes=2", "-c:a", "ac3", "-ac", "2", work / "plain.mkv")
P = work / "plain.mkv"
for name, drop in (("hole", "between(pts*tb,95,125)"), ("long hole", "between(pts*tb,95,205)"), ("ends early", "gt(pts*tb,100)")):
    ff("-i", P, "-map", "0:v", "-map", "0:a", "-c", "copy", "-bsf:a", f"noise=drop='{drop}'", work / f"{name}.mkv")
for secs in (14, 25):
    ff("-itsoffset", secs, "-i", P, "-i", P, "-map", "1:v", "-map", "0:a", "-c", "copy", work / "moved.mkv")
    lay_behind(work / "moved.mkv", work / f"{secs} s behind.mkv", secs)
ff("-i", P, "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-c:a", "aac", "-ac", "2", work / "aac.mkv")
ff("-i", work / "aac.mkv", "-map", "0:v", "-map", "0:a", "-c", "copy", "-bsf:a", "noise=drop='between(pts*tb,95,125)'", work / "aac hole.mkv")
ff("-i", P, "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-c:a", "ac3", "-ar", "44100", "-ac", "2", work / "44 kHz.mkv")
FILMS = ["plain", "44 kHz", "hole", "long hole", "ends early", "14 s behind", "25 s behind", "aac hole"]

import shelf                                                                    # noqa: E402
s = shelf.Server()
ids = [r[0] for r in s.sql("SELECT i.id FROM items i JOIN files f ON f.item_id=i.id WHERE i.kind='movie' AND i.library_id=1 LIMIT 8")]
item = dict(zip(FILMS, ids))
for name, iid in item.items():
    f = work / f"{name}.mkv"
    s.sql("UPDATE files SET path=?,size=?,duration=?,container='matroska',video_codec='h264',width=320,height=180,pix_fmt='yuv420p',"
          "bitrate=500000,audio=?,subtitles='[]' WHERE item_id=?", (str(f), f.stat().st_size, LONG,
          json.dumps([{"index": 1, "codec": "aac" if "aac" in name else "ac3", "channels": 2, "lang": "bg"}]), iid))
CAPS = {"containers": ["mp4"], "video": ["h264"], "audio": ["aac"]}


def pieces(name, at, n=4, **more):
    """What is in the first n pieces: [(picture from, to, sound from, to)], and the pieces as one file."""
    t0 = time.time()
    info = s.admin("POST", "/api/playback", {"item_id": item[name], "start": at, "caps": CAPS, **more})
    base, got, whole = info["url"].rsplit("/", 1)[0], [], b""
    try:
        for i in range(n):
            if i == 0:
                s.admin("GET", info["url"])
                took = time.time() - t0
            body = s.admin("GET", f"{base}/seg{i:05}.ts")
            if not isinstance(body, bytes):
                break
            whole += body
            (work / "p.ts").write_bytes(body)
            pk = json.loads(subprocess.run([FP, "-v", "quiet", "-show_entries", "packet=codec_type,pts_time", "-of", "json", str(work / "p.ts")],
                                           capture_output=True).stdout or b"{}").get("packets", [])
            row = []
            for kind in ("video", "audio"):
                x = [float(p["pts_time"]) for p in pk if p["codec_type"] == kind and "pts_time" in p]
                row += [round(min(x), 2), round(max(x), 2)] if x else [None, None]
            got.append(tuple(row))
    finally:
        s.admin("DELETE", f"/api/hls/{info['session_id']}")
    (work / "all.ts").write_bytes(whole)
    return info, got, took


def beeps() -> list[float]:
    """When a beep begins in all.ts, on the film's own clock."""
    first = min((float(x) for x in subprocess.run([FP, "-v", "quiet", "-select_streams", "a", "-show_entries", "packet=pts_time", "-of", "csv=p=0",
                str(work / "all.ts")], capture_output=True, text=True).stdout.replace(",", " ").split()[:3] if x != "N/A"), default=0.0)
    raw = array.array("h", subprocess.run([FF, "-v", "quiet", "-i", str(work / "all.ts"), "-map", "0:a", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                                          capture_output=True).stdout)
    loud = [max(map(abs, raw[i:i + 80]), default=0) > 6000 for i in range(0, len(raw) - 80, 80)]
    return [round(first + i / 100, 2) for i in range(1, len(loud)) if loud[i] and not any(loud[max(0, i - 20):i])]


def even(got):
    return len(got) >= 3 and all(None not in r and abs(r[0] - r[2]) < .3 and abs(r[1] - r[3]) < .3 for r in got)


async def browser():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required", "--mute-audio"])
        for name in FILMS:
            for at in (101.3, 88.0):
                c = await b.new_context(viewport=dict(width=1280, height=720))
                await c.request.post(s.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
                g = await c.new_page()
                asked, said = [], []
                g.on("request", lambda r: asked.append(1) if r.url.endswith("/api/playback") else None)
                g.on("console", lambda m: said.append(m.text[:160]) if "fatal" in m.text else None)
                await g.goto(s.base + "/#/")
                await g.wait_for_timeout(500)
                await g.evaluate("h => { location.hash = h }", f"#/play/{item[name]}?t={at}")
                t0, first, last, still = time.time(), None, None, 0
                while time.time() - t0 < 15:
                    v = await g.evaluate("() => { const v = document.querySelector('#pv'); return v && [v.currentTime, v.readyState] }")
                    if v and last and v[0] > last + .05 and v[1] >= 3:
                        first = first or time.time() - t0
                    elif first and v:
                        still += .25
                    last = v and v[0]
                    await g.wait_for_timeout(250)
                await c.close()
                check(f"{name}, from {at} s: it plays, asked for once and without standing still", first and first < 8 and len(asked) == 1 and still < 1.5 and not said,
                      dict(first=first, asked=len(asked), still=still, said=said[:2]))
        await b.close()

try:
    print("1. Every piece has sound from its first moment to its last")
    for name in FILMS:
        for at in (101.3, 60.0):
            info, got, took = pieces(name, at)
            check(f"{name}, from {at} s", even(got), got)
        check(f"{name}: and it is there quickly", took < 6, took)
    info, got, _ = pieces("hole", 101.3, convert=True)
    check("the same when the film is converted", info["mode"] == "transcode" and even(got), (info["mode"], got))
    print("2. And the sound is where it belongs")
    for name, at, want in (("plain", 58, [60, 70]), ("44 kHz", 58, [60, 70]), ("14 s behind", 58, [60, 70]), ("25 s behind", 58, [60, 70]), ("hole", 116, [130, 140]),
                           ("aac hole", 116, [130, 140]), ("ends early", 84, [90]), ("ends early", 150, [])):
        pieces(name, at, n=7)
        got = beeps()
        check(f"{name}, from {at} s: beeps at {want}", len(got) >= len(want) and all(abs(a - b) < .12 for a, b in zip(got, want)) and (want or not got)
              and (name != "ends early" or len(got) == len(want)), got)
    print("3. The first list is long enough to get going with")
    ff("-i", P, "-t", "130", "-map", "0", "-c:v", "libx264", "-preset", "veryfast", "-x264-params", "keyint=240:min-keyint=240:scenecut=0", "-c:a", "copy", work / "ten.mkv")
    s.sql("UPDATE files SET path=?,duration=130 WHERE item_id=?", (str(work / "ten.mkv"), item["plain"]))
    for at in (57.5, 38.9, 68.0):
        info = s.admin("POST", "/api/playback", {"item_id": item["plain"], "start": at, "caps": CAPS})
        text = s.admin("GET", info["url"])
        text = text.decode() if isinstance(text, bytes) else str(text)
        s.admin("DELETE", f"/api/hls/{info['session_id']}")
        have = sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text))
        check(f"from {at} s, {info['lead']} s into the first piece: at least 8 s beyond", have - info["lead"] >= 8, (have, info["lead"]))
    print("3b. A film the size of a film: nothing is read through before it starts (1.38.6 did: twenty seconds each time)")
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=24000/1001:d=60,noise=alls=40:allf=t", "-f", "lavfi", "-i", "sine=f=300:d=60", "-c:v", "libx264",
       "-preset", "ultrafast", "-qp", "14", "-pix_fmt", "yuv420p", "-x264-params", "keyint=48", "-c:a", "ac3", "-ac", "2", work / "minute.mkv")
    (work / "l.txt").write_text(f"file '{work}/minute.mkv'\n" * 12)
    ff("-f", "concat", "-safe", "0", "-i", work / "l.txt", "-map", "0", "-c", "copy", work / "large.mkv")
    size = (work / "large.mkv").stat().st_size
    # an ffprobe that notes how much of the film each question made it read
    (work / "probe.py").write_text(f"""#!{sys.executable}
import subprocess, sys, time
p = subprocess.Popen([{FP!r}, *sys.argv[1:]]); most = 0
while p.poll() is None:
    try: most = max(most, int(open(f"/proc/{{p.pid}}/io").read().split()[1]))
    except (OSError, IndexError): pass
    time.sleep(.001)
open({str(work / "read.txt")!r}, "a").write(f"{{most}}\\n"); sys.exit(p.returncode)
""")
    (work / "slow.py").write_text(f"#!{sys.executable}\nimport subprocess, sys, time\ntime.sleep(6 if 'stream_index' in ' '.join(sys.argv) else 0)\nsys.exit(subprocess.call([{FP!r}, *sys.argv[1:]]))\n")
    for x in ("probe.py", "slow.py"):
        (work / x).chmod(0o755)
    ask = ("import os, sys, time; sys.path.insert(0, os.environ['LENTA_ROOT'] + '/server'); from lenta import api_playback as A, transcode as T; t = time.time(); "
           "f = sys.argv[1]; k, o = A._stream_start(f, 400.0); T.sound_end(f, 1, 720.0); print(time.time() - t); t = time.time(); T.sound_end(f, 1, 720.0); print(time.time() - t)")

    def questions(probe):
        out = subprocess.run([sys.executable, "-c", ask, str(work / "large.mkv")], capture_output=True, text=True,
                             env={**os.environ, "LENTA_FFPROBE": str(work / probe), "LENTA_DATA_DIR": str(work / "d")}).stdout.split()
        return [float(x) for x in out] or [99, 99]
    questions("probe.py")
    read = sum(int(x) for x in (work / "read.txt").read_text().split())
    check(f"of {size / 1e6:.0f} MB, all questions together read less than a twentieth", 0 < read < size / 20, f"{read / 1e6:.0f} MB")
    first, again = questions("slow.py")
    check("a disk that does not answer costs three seconds at most", first < 4, first)
    check("and only once", again < 0.1, again)
    print("4. In a browser that plays H.264")
    if Path(CHROME).exists():
        s.sql("UPDATE files SET path=?,duration=? WHERE item_id=?", (str(P), LONG, item["plain"]))
        asyncio.run(browser())
    else:
        print("  --  left out: no Chromium with H.264 here (LENTA_H264_CHROMIUM)")
finally:
    s.stop()
    shutil.rmtree(work, ignore_errors=True)
print(f"\n{ok} ok, {bad} failed")
sys.exit(1 if bad else 0)
