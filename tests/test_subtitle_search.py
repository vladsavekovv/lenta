"""Subtitles found online for a language the film has not got, by a player command (1.26.6).

Jarvis, 14 Nov 2026 23:36: "set Bulgarian subtitles" on Alien: Earth S01E01, which had only English. The
player could fetch them itself (Subtitles › Search online… › Download), but the remote `subtitles` command
only chose among the tracks already there, so it answered "no bg subtitles". Vlad: "if Bulgarian subtitles
are not offered immediately in LENTA, Jarvis can search for them and set them."

`subtitles` now takes `search: "online"`. This test runs a stand-in for OpenSubtitles (LENTA reads its
address from LENTA_OPENSUBTITLES_API, which exists for this alone) and a real page playing a real episode:
  1. bg missing, three bg results online → the best is downloaded (an exact match for the file beats one
     downloaded far more often; a machine translation is passed over), switched on, and the command ends
     `done` with source "online", its download count and the exact-match flag — the release name only for
     a key allowed titles;
  2. nothing in that language online → `failed`, reason "not_found";
  3. the day's download limit → "limit"; the service answering an error → "unreachable"; no OpenSubtitles
     key in Settings → "online_off";
  4. a language already on offer is simply chosen (source "track") and nothing is fetched;
  5. nothing that worked before changes: without `search` a missing language fails as it did and nothing
     is fetched; `search` is refused anywhere but on subtitles in a language; capabilities say so.
"""
import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get("LENTA_TEST_BASE", "http://127.0.0.1:8597")
DB = Path(os.environ.get("LENTA_TEST_DB", "/tmp/claude-0/intro/data/lenta.db"))
MEDIA = Path("/tmp/claude-0/intro/media-subsearch")
UPLIVE = "/tmp/claude-0/intro/uplive.sh"
LIB = "Subtitle search test"

fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


# ---- the stand-in for OpenSubtitles -------------------------------------------------------------------
# What it answers is set per (language, episode); every request it receives is written down, so the test
# can say "nothing was fetched" as well as "the right one was".
ANSWERS = {}            # (lang, episode) -> list of results, or "error"
DOWNLOAD = {"mode": "ok"}
SEEN = []


def result(file_id, release, downloads, exact=False, machine=False):
    return {"id": str(file_id), "type": "subtitle", "attributes": {
        "release": release, "language": "bg", "download_count": downloads, "hearing_impaired": False,
        "moviehash_match": exact, "machine_translated": machine, "ai_translated": False, "fps": 25,
        "uploader": {"name": "test"}, "upload_date": "2026-11-01T00:00:00Z", "ratings": 0,
        "files": [{"file_id": file_id, "file_name": f"{release}.srt"}]}}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        SEEN.append(("GET", u.path, q))
        if u.path.endswith("/subtitles"):
            got = ANSWERS.get((q.get("languages"), q.get("episode_number")), [])
            if got == "error":
                return self._send(500, {"message": "Internal error"})
            return self._send(200, {"data": got, "total_count": len(got)})
        if u.path.startswith("/file/"):
            fid = u.path.rsplit("/", 1)[-1]
            return self._send(200, f"1\n00:00:01,000 --> 00:01:50,000\nЗдравей от {fid}\n".encode(), "text/plain")
        self._send(404, {"message": "no"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        SEEN.append(("POST", self.path, body))
        if self.path.endswith("/download"):
            if DOWNLOAD["mode"] == "limit":
                return self._send(406, {"message": "You have downloaded your allowed 5 subtitles for 24h"})
            fid = body.get("file_id")
            port = self.server.server_address[1]
            return self._send(200, {"link": f"http://127.0.0.1:{port}/file/{fid}", "file_name": f"{fid}.srt",
                                    "remaining": 99})
        self._send(404, {"message": "no"})


fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=fake.serve_forever, daemon=True).start()
FAKE = f"http://127.0.0.1:{fake.server_address[1]}/api/v1"


def restart(env_api=None):
    """The test server reads LENTA_OPENSUBTITLES_API when it starts, so it is restarted to point at the fake."""
    subprocess.run(["pkill", "-f", "runliv[e].py"])
    time.sleep(1.5)
    env = dict(os.environ)
    env.pop("LENTA_OPENSUBTITLES_API", None)
    if env_api:
        env["LENTA_OPENSUBTITLES_API"] = env_api
    subprocess.run(["bash", UPLIVE], timeout=180, stdout=subprocess.DEVNULL, env=env)


def http(method, path, body=None, headers=None, opener=None, timeout=30):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with (opener or urllib.request.build_opener()).open(req, timeout=timeout) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except ValueError:
            return e.code, {}
    except Exception:                                   # noqa: BLE001 — a dead server is a red check
        return 0, {}


if not BASE.endswith(":8597"):
    print("This test restarts the local test server; run it against :8597.")
    raise SystemExit(1)
restart(FAKE)

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
KEY_NAME = "opensubtitles_api_key"
old_key = con.execute("SELECT value FROM settings WHERE key = ?", (KEY_NAME,)).fetchone()


def set_key(value):
    if value is None:
        con.execute("DELETE FROM settings WHERE key = ?", (KEY_NAME,))
    else:
        con.execute("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (KEY_NAME, value))
    con.commit()


set_key("test-key-for-the-fake")

op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
signed = http("POST", "/api/auth/login", {"username": "admin", "password": "secret123"}, opener=op)[0] == 200
check("the administrator signs in (the server restarted against the stand-in)", signed)
admin = lambda m, p, b=None: http(m, p, b, opener=op)                   # noqa: E731

keys = {}
for name, scopes in (("watch", ["watch"]), ("titles", ["watch", "titles"])):
    code, made = admin("POST", "/api/admin/assistant-keys", {"name": f"subtitle search {name}", "scopes": scopes})
    keys[name] = made
check("two keys: watch only, and watch with titles", all(k.get("key") for k in keys.values()))
jarvis = lambda m, p, b=None, k="watch": http(m, p, b, headers={"Authorization": f"Bearer {keys[k].get('key')}"})  # noqa: E731

# ---- a two-episode show with English subtitles only, made here and removed at the end
FF = shutil.which("ffmpeg")
shutil.rmtree(MEDIA, ignore_errors=True)
season = MEDIA / "Subsearch Show/Season 1"
season.mkdir(parents=True)
for e in (1, 2):
    name = f"Subsearch Show S01E0{e}"
    subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=240", "-f", "lavfi",
                    "-i", f"sine=f={400 + e * 40}:d=240", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                    "-movflags", "+faststart", str(season / f"{name}.mp4")], check=True)
    (season / f"{name}.en.srt").write_text("1\n00:00:01,000 --> 00:03:50,000\nHello\n", encoding="utf-8")
for old in con.execute("SELECT id FROM libraries WHERE name = ?", (LIB,)).fetchall():
    admin("DELETE", f"/api/admin/libraries/{old['id']}")
code, lib = admin("POST", "/api/admin/libraries", {"name": LIB, "kind": "shows", "paths": [str(MEDIA)]})
lib_id = lib.get("id")
if lib_id:
    admin("POST", f"/api/admin/libraries/{lib_id}/scan")
eps = {}
for _ in range(90):
    rows = con.execute("SELECT i.id, i.index_number FROM items i JOIN files f ON f.item_id = i.id "
                       "WHERE i.library_id = ? AND i.kind = 'episode'", (lib_id or 0,)).fetchall()
    if len(rows) == 2:
        eps = {r["index_number"]: r["id"] for r in rows}
        break
    time.sleep(1)
check(f"the two test episodes are scanned ({eps})", len(eps) == 2)

ANSWERS[("bg", "1")] = [
    result(1001, "Subsearch.Show.S01E01.WEB-DL.most-downloaded", 9000),
    result(1002, "Subsearch.Show.S01E01.1080p.exact-for-this-file", 120, exact=True),
    result(1003, "Subsearch.Show.S01E01.machine", 50000, machine=True),
]
ANSWERS[("bg", "2")] = []
ANSWERS[("de", "2")] = [result(2001, "Subsearch.Show.S01E02.de", 300)]
ANSWERS[("it", "2")] = "error"
ANSWERS[("fr", "2")] = [result(3001, "Subsearch.Show.S01E02.fr", 10)]

# ---- capabilities, and what is refused before anything is queued
print("capabilities and refusals")
code, cap = jarvis("GET", "/api/capabilities")
pl = ((cap or {}).get("features") or {}).get("players") or {}
check(f"players is version 4 or later and subtitles may search online ({pl.get('version')}, {pl.get('subtitles')})",
      (pl.get("version") or 0) >= 4 and "online" in ((pl.get("subtitles") or {}).get("search") or []))
check(f"capabilities list the reasons a command can fail ({pl.get('reasons')})",
      {"not_found", "online_off", "limit", "unreachable", "timeout"} <= set(pl.get("reasons") or []))
contract = json.loads((ROOT / "server/lenta/contract/assistant.json").read_text())
lc = contract["$defs"]["device"]["properties"]["last_command"]["anyOf"][1]["properties"]
check("the contract describes the result and the new reasons",
      "result" in lc and "not_found" in lc["reason"]["enum"])


async def run():
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        pg = await (await b.new_context(viewport={"width": 1280, "height": 720})).new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        await pg.goto(BASE + "/", wait_until="load")
        await pg.wait_for_timeout(500)
        await pg.click('[data-user="admin"]')
        if await pg.query_selector("#lp"):
            await pg.fill("#lp", "secret123")
            await pg.click("#login button.primary")
        await pg.wait_for_selector(".card", timeout=45000)
        await pg.wait_for_function("!!localStorage.getItem('lenta.device')", timeout=20000)
        did = await pg.evaluate("localStorage.getItem('lenta.device')")

        async def play(ep):
            await pg.evaluate(f"location.hash = '#/play/{eps[ep]}'")
            await pg.wait_for_function("(() => { const v = document.querySelector('.player video');"
                                       " return v && !v.paused && v.currentTime > 1; })()", timeout=45000)
            for _ in range(30):                     # the server knows what the device is playing
                me = device()
                if me.get("item_id") == eps[ep] and me.get("subtitle_options"):   # a list, not the first empty report
                    return True
                await asyncio.sleep(0.5)
            return False

        def device(k="watch"):
            for p in jarvis("GET", "/api/now-playing", k=k)[1].get("players") or []:
                if p.get("device_id") == did:
                    return p
            return {}

        async def send(body, k="watch"):
            code, r = jarvis("POST", f"/api/players/{did}/command", body)
            cid = r.get("command_id")
            seen = set()
            for _ in range(140):
                lc = device(k).get("last_command") or {}
                if lc.get("id") == cid:
                    seen.add(lc.get("status"))
                    if lc.get("status") in ("done", "failed", "expired"):
                        return code, lc, seen
                await asyncio.sleep(0.5)
            return code, {}, seen

        # 1. bg missing, three results online
        print("1. a missing language is found online, downloaded and switched on")
        check("the first episode plays", await play(1))
        check(f"it offers English only ({device().get('subtitle_options')})", device().get("subtitle_options") == ["en"])
        SEEN.clear()
        code, lc, seen = await send({"action": "subtitles", "language": "bg", "search": "online"})
        res = lc.get("result") or {}
        check(f"the command ends done ({code}, {lc.get('status')}, {lc.get('reason')})", code == 200 and lc.get("status") == "done")
        check(f"…from online, an exact match, with its download count ({res})",
              res.get("source") == "online" and res.get("exact") is True and res.get("downloads") == 120)
        check(f"…and no release name for a watch-only key ({sorted(res)})", "release" not in res)
        posted = [b for m, p, b in SEEN if m == "POST" and p.endswith("/download")]
        check(f"the exact match was the one downloaded, not the most downloaded or the machine translation ({posted})",
              posted == [{"file_id": 1002}])
        await asyncio.sleep(2.5)
        me = device()
        check(f"Bulgarian is now on, and on offer ({me.get('subtitles')}, {me.get('subtitle_options')})",
              me.get("subtitles") == "bg" and "bg" in (me.get("subtitle_options") or []))
        cue = ""
        for _ in range(20):                         # the downloaded file's own line, drawn over the picture
            cue = await pg.evaluate("document.querySelector('#psub')?.innerText || ''")
            if cue:
                break
            await asyncio.sleep(0.5)
        check(f"the downloaded file's own line is on screen ({cue!r})", "Здравей от 1002" in cue)
        rel = (device("titles").get("last_command") or {}).get("result") or {}
        check(f"a titles key is also told the release ({rel.get('release')})",
              rel.get("release") == "Subsearch.Show.S01E01.1080p.exact-for-this-file")

        # 4. already on offer: chosen, nothing fetched
        print("4. a language already on offer is simply chosen")
        SEEN.clear()
        code, lc, _ = await send({"action": "subtitles", "language": "en", "search": "online"})
        check(f"en with search: done, source track ({lc.get('status')}, {lc.get('result')})",
              lc.get("status") == "done" and (lc.get("result") or {}).get("source") == "track")
        check(f"…and nothing was asked of the online service ({len(SEEN)})", not SEEN)
        SEEN.clear()
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "search": "online"})
        check(f"bg again, now that it is there: chosen, not fetched a second time ({lc.get('result')}, {len(SEEN)})",
              lc.get("status") == "done" and (lc.get("result") or {}).get("source") == "track" and not SEEN)

        # 2–3. the ways it can fail, on the second episode
        print("2–3. when it cannot be found or fetched")
        check("the second episode plays", await play(2))
        SEEN.clear()
        code, lc, _ = await send({"action": "subtitles", "language": "bg"})
        # Widened on purpose in 1.26.12: Jarvis asked that every failure say why, so this one now carries
        # not_listed (no such language among the tracks). It still fails, and still fetches nothing.
        check(f"without search, a missing language fails as before — now saying not_listed ({lc.get('status')}, {lc.get('reason')})",
              lc.get("status") == "failed" and lc.get("reason") in (None, "not_listed"))
        check(f"…and nothing was fetched ({len(SEEN)})", not SEEN)
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "search": "online"})
        check(f"nothing online in Bulgarian: failed, not_found ({lc.get('status')}, {lc.get('reason')})",
              lc.get("status") == "failed" and lc.get("reason") == "not_found")
        DOWNLOAD["mode"] = "limit"
        code, lc, _ = await send({"action": "subtitles", "language": "de", "search": "online"})
        check(f"the day's download limit: failed, limit ({lc.get('reason')})", lc.get("status") == "failed" and lc.get("reason") == "limit")
        DOWNLOAD["mode"] = "ok"
        code, lc, _ = await send({"action": "subtitles", "language": "it", "search": "online"})
        check(f"the service answering an error: failed, unreachable ({lc.get('reason')})",
              lc.get("status") == "failed" and lc.get("reason") == "unreachable")
        set_key(None)
        code, lc, _ = await send({"action": "subtitles", "language": "fr", "search": "online"})
        check(f"no OpenSubtitles key in Settings: failed, online_off ({lc.get('reason')})",
              lc.get("status") == "failed" and lc.get("reason") == "online_off")
        set_key("test-key-for-the-fake")
        code, lc, seen = await send({"action": "subtitles", "language": "fr", "search": "online"})
        check(f"with the key back, French is found ({lc.get('status')}, {lc.get('result')})",
              lc.get("status") == "done" and (lc.get("result") or {}).get("source") == "online")
        # 6. Jarvis, 15 Nov 01:05: a track downloaded by hand earlier, a fresh page, then the command.
        print("6. a Bulgarian track downloaded by hand earlier, then a fresh page")
        ANSWERS[("bg", "2")] = [result(4001, "Subsearch.Show.S01E02.by-hand", 77)]
        code, dl = admin("POST", "/api/subtitles/download", {"item_id": eps[2], "provider_id": "4001",
                                                            "language": "bg", "release": "Subsearch.Show.S01E02.by-hand"})
        check(f"downloaded by hand, as Search online… › Download does ({code})", code == 200 and (dl.get("subtitle") or {}).get("key"))
        await pg.reload(wait_until="load")
        await pg.wait_for_timeout(1500)
        check("the second episode plays again on a fresh page", await play(2))
        check(f"the device offers it ({device().get('subtitle_options')})", "bg" in (device().get("subtitle_options") or []))
        SEEN.clear()
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "search": "online"})
        check(f"subtitles bg + search: done, the track it already has ({lc.get('status')}, {lc.get('reason')}, {lc.get('result')})",
              lc.get("status") == "done" and (lc.get("result") or {}).get("source") == "track")
        check(f"…and nothing was fetched again ({len(SEEN)})", not SEEN)
        for spelt in ("BG", "bul", "bg-BG"):
            await send({"action": "subtitles", "language": "off"})
            code, lc, _ = await send({"action": "subtitles", "language": spelt, "search": "online"})
            check(f"written {spelt!r}: done, the same track ({lc.get('status')}, {lc.get('reason')}, {lc.get('result')})",
                  lc.get("status") == "done" and (lc.get("result") or {}).get("source") == "track")
            await asyncio.sleep(1.5)
            check(f"…and Bulgarian is on ({device().get('subtitles')})", device().get("subtitles") == "bg")
        await send({"action": "subtitles", "language": "off"})
        code, lc, _ = await send({"action": "subtitles", "language": "BG"})
        check(f"without search, 'BG' finds the Bulgarian track too ({lc.get('status')})", lc.get("status") == "done")

        # 7. the page's list is behind the server's: a track added after this page loaded the title.
        print("7. a track the server has but this page's list does not")
        await send({"action": "subtitles", "language": "off"})
        ANSWERS[("de", "2")] = [result(5001, "Subsearch.Show.S01E02.de-elsewhere", 12)]
        DOWNLOAD["mode"] = "ok"
        code, dl = admin("POST", "/api/subtitles/download", {"item_id": eps[2], "provider_id": "5001", "language": "de",
                                                            "release": "Subsearch.Show.S01E02.de-elsewhere"})
        check(f"German downloaded elsewhere, after this page loaded ({code})", code == 200)
        SEEN.clear()
        code, lc, _ = await send({"action": "subtitles", "language": "de", "search": "online"})
        check(f"subtitles de + search: done, the page catches up with the server ({lc.get('status')}, {lc.get('reason')}, {lc.get('result')})",
              lc.get("status") == "done" and (lc.get("result") or {}).get("source") == "track")
        await asyncio.sleep(1.5)
        check(f"…German is on ({device().get('subtitles')})", device().get("subtitles") == "de")
        check(f"…and nothing was fetched online for it ({[x for x in SEEN if 'download' in x[1]]})",
              not [x for x in SEEN if "download" in x[1]])

        # 8. 1.26.8 — "try other subtitles": next, until none are left; then back to earlier ones.
        print("8. the next subtitles online, until none are left, then back")
        code, cap5 = jarvis("GET", "/api/capabilities")
        p5 = ((cap5 or {}).get("features") or {}).get("players") or {}
        check(f"capabilities: players 5, search lists next and previous, choose up to 50 ({p5.get('version')}, {p5.get('subtitles')})",
              (p5.get("version") or 0) >= 5 and {"online", "next", "previous"} <= set((p5.get("subtitles") or {}).get("search") or [])
              and (p5.get("subtitles") or {}).get("choose") == 50 and "none_left" in (p5.get("reasons") or []))
        ANSWERS[("bg", "1")] = [
            result(1001, "Subsearch.Show.S01E01.WEB-DL.most-downloaded", 9000),
            result(1002, "Subsearch.Show.S01E01.1080p.exact-for-this-file", 120, exact=True),
            result(1003, "Subsearch.Show.S01E01.machine", 50000, machine=True),
            result(1004, "Subsearch.Show.S01E01.picked-by-hand", 500),
            result(1005, "Subsearch.Show.S01E01.least", 200),
        ]
        code, _ = admin("POST", "/api/subtitles/download", {"item_id": eps[1], "provider_id": "1004", "language": "bg",
                                                           "release": "Subsearch.Show.S01E01.picked-by-hand"})
        check(f"one picked by hand first, as Search online… › Download does ({code})", code == 200)
        check("the first episode plays again", await play(1))
        await send({"action": "subtitles", "language": "bg"})
        SEEN.clear()
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "search": "next"}, k="titles")
        res = lc.get("result") or {}
        posted = [b for m, p, b in SEEN if m == "POST" and p.endswith("/download")]
        check(f"next: done, the most downloaded of those not yet tried ({lc.get('status')}, {posted})",
              lc.get("status") == "done" and posted == [{"file_id": 1001}])
        check(f"…'the 3rd of 4': the exact one and the hand-picked one count as tried, the machine translation is not offered ({res.get('tried')} of {res.get('of')})",
              res.get("tried") == 3 and res.get("of") == 4 and res.get("source") == "online" and res.get("exact") is False)
        check(f"…its release, to a titles key ({res.get('release')})", res.get("release") == "Subsearch.Show.S01E01.WEB-DL.most-downloaded")

        async def line():
            for _ in range(20):
                t = await pg.evaluate("document.querySelector('#psub')?.innerText || ''")
                if t:
                    return t
                await asyncio.sleep(0.5)
            return ""
        check(f"…and it is the one on screen ({await line()!r})", "Здравей от 1001" in await line())
        SEEN.clear()
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "search": "next"})
        res = lc.get("result") or {}
        posted = [b for m, p, b in SEEN if m == "POST" and p.endswith("/download")]
        check(f"next again: the last one left, 4 of 4 ({lc.get('status')}, {res.get('tried')} of {res.get('of')}, {posted})",
              lc.get("status") == "done" and res.get("tried") == 4 and res.get("of") == 4 and posted == [{"file_id": 1005}])
        check(f"…on screen ({await line()!r})", "Здравей от 1005" in await line())
        SEEN.clear()
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "search": "next"})
        check(f"next once more: failed, none_left, 4 of 4 tried ({lc.get('status')}, {lc.get('reason')}, {lc.get('result')})",
              lc.get("status") == "failed" and lc.get("reason") == "none_left"
              and (lc.get("result") or {}).get("tried") == 4 and (lc.get("result") or {}).get("of") == 4)
        check(f"…nothing downloaded ({[x for x in SEEN if 'download' in x[1]]})", not [x for x in SEEN if "download" in x[1]])
        await asyncio.sleep(1.5)
        check(f"…and the last one stays on ({device().get('subtitles')}; {await line()!r})",
              device().get("subtitles") == "bg" and "Здравей от 1005" in await line())

        # back to earlier ones: downloaded in the order 1002 (auto), 1004 (by hand), 1001, 1005
        SEEN.clear()
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "search": "previous"})
        res = lc.get("result") or {}
        check(f"previous: the one before, 3rd of 4 downloaded ({lc.get('status')}, {res})",
              lc.get("status") == "done" and res.get("source") == "track" and res.get("position") == 3 and res.get("of") == 4)
        check(f"…on screen ({await line()!r})", "Здравей от 1001" in await line())
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "choose": 1})
        res = lc.get("result") or {}
        check(f"choose 1, 'the first one was better': done, 1st of 4 ({lc.get('status')}, {res})",
              lc.get("status") == "done" and res.get("position") == 1 and res.get("of") == 4)
        check(f"…the first downloaded is on screen ({await line()!r})", "Здравей от 1002" in await line())
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "search": "previous"})
        check(f"previous at the first: failed, none_before ({lc.get('status')}, {lc.get('reason')})",
              lc.get("status") == "failed" and lc.get("reason") == "none_before")
        code, lc, _ = await send({"action": "subtitles", "language": "bg", "choose": 9})
        check(f"choose 9: failed, no_such ({lc.get('status')}, {lc.get('reason')})",
              lc.get("status") == "failed" and lc.get("reason") == "no_such")
        check(f"none of that fetched anything ({len(SEEN)})", not SEEN)

        await pg.evaluate("document.querySelector('.player video')?.pause()")
        check(f"no script errors ({errors[:2]})", not errors)
        await b.close()


# ---- 5. refused before it is queued (needs a device; a check-in is enough)
print("5. what is refused")
DEV = "subsearchcheck01"
admin("POST", "/api/players/beat", {"device_id": DEV, "name": "Check", "state": "idle"})
for body, why in (({"action": "subtitles", "language": "bg", "search": "offline"}, "an unknown search"),
                  ({"action": "audio", "language": "bg", "search": "online"}, "search on audio"),
                  ({"action": "subtitles", "language": "off", "search": "online"}, "search with off"),
                  ({"action": "pause", "search": "online"}, "search on pause"),
                  ({"action": "subtitles", "language": "off", "search": "next"}, "next with off"),
                  ({"action": "subtitles", "language": "bg", "choose": 0}, "choose 0"),
                  ({"action": "subtitles", "language": "bg", "choose": 51}, "choose 51"),
                  ({"action": "subtitles", "language": "bg", "choose": 1, "search": "next"}, "choose with search"),
                  ({"action": "audio", "language": "bg", "choose": 1}, "choose on audio")):
    code, _ = jarvis("POST", f"/api/players/{DEV}/command", body)
    check(f"refused: {why} ({code})", code == 400)
code, _ = jarvis("POST", f"/api/players/{DEV}/command", {"action": "subtitles", "language": "bg"})
check(f"subtitles without search is accepted as before ({code})", code == 200)
code, _ = jarvis("POST", f"/api/players/{DEV}/command", {"action": "subtitles", "language": "off"})
check(f"subtitles off is accepted as before ({code})", code == 200)

if len(eps) == 2:
    try:
        asyncio.run(run())
    except ImportError:
        check("Playwright is available", False)
    except Exception as e:                              # noqa: BLE001 — reported, and still tidied up
        check(f"the browser part ran to the end ({type(e).__name__}: {str(e)[:100]})", False)

# ---- tidy up: the library, its downloaded subtitles, the keys, the setting, the stand-in
if lib_id:
    file_ids = [r["id"] for r in con.execute("SELECT id FROM files WHERE library_id = ?", (lib_id,))]
    admin("DELETE", f"/api/admin/libraries/{lib_id}")
    for fid in file_ids:
        shutil.rmtree(DB.parent / "subtitles" / str(fid), ignore_errors=True)
for k in keys.values():
    if k.get("id"):
        admin("DELETE", f"/api/admin/assistant-keys/{k['id']}")
set_key(old_key["value"] if old_key else None)
shutil.rmtree(MEDIA, ignore_errors=True)
check("the test library is removed again",
      con.execute("SELECT COUNT(*) FROM libraries WHERE name = ?", (LIB,)).fetchone()[0] == 0)
restart(None)
fake.shutdown()

print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
raise SystemExit(1 if fails else 0)
