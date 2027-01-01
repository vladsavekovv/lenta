"""1.36.0 — television from an internet provider in place of the tuner's, and nobody in the house known to the provider.

Vlad, 26 Dec: "drop Unics (back it up) and in its place put the one from NetTV", one Live TV in the menu, easy to go back;
and "we need to make 100% sure no internal device leaks". So the provider here (provider.py) writes down everybody who
speaks to it, the browsers write down everywhere they go, and every answer LENTA gives a device is searched for anything
of the provider's.
"""
import asyncio
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine2017                                                             # noqa: E402
import provider                                                               # noqa: E402
import shelf                                                                  # noqa: E402

fails = []


def check(name, ok, more=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({str(more)[:300]})' if more != '' and not ok else ''}")
    if not ok:
        fails.append(name)


async def until(what, secs=20):
    end = time.time() + secs
    while time.time() < end:
        got = what()
        if got:
            return got
        await asyncio.sleep(0.25)
    return what()


# The data folder is a NAS here, as it is at Vlad's: a Windows share that refuses SQLite every lock on a new file. 1.36.0
# passed all of this on a local disk and stopped at the first press on his server: "database is locked", and an empty backup.
NAS = tempfile.mkdtemp(prefix="nas-")
Path(NAS, "sitecustomize.py").write_text("""
import sqlite3
real = sqlite3.connect
def connect(path, *a, **k):
    if "/backups/" in str(path):
        raise sqlite3.OperationalError("database is locked")
    return real(path, *a, **k)
sqlite3.connect = connect
""")
os.environ["SHELF_PATH"] = NAS
pr = provider.Provider()
srv = shelf.Server()
A = srv.admin
DB = Path(shelf.DATA) / "lenta.db"
con = sqlite3.connect(DB, timeout=20)
with con:
    con.execute("INSERT INTO libraries (id, name, kind, paths, position, created_at) VALUES (9, 'Live TV', 'livetv', '[]', 9, 1)")
    con.execute("INSERT INTO tv_sources (id, kind, name, config, enabled, status, last_scan, found, created_at) VALUES (1, 'tuner', 'Unics', '{\"device\": \"usb:x\", \"families\": [\"cable\"]}', 1, 'ok', 1, 2, 1)")
    for n, name in ((5, "bTV Unics"), (6, "Nova Unics")):
        con.execute("INSERT INTO tv_channels (id, source_id, uid, name, number, provider, kind, tune, last_seen) VALUES (?,1,?,?,?,'Unics TV','tv','{\"frequency\": 626000000, \"service_id\": 7}',1)", (n * 10, f"1:1:{n}", name, n))
        con.execute("INSERT INTO tv_programmes (source_id, uid, event_id, start, stop, title, updated_at) VALUES (1, ?, 1, ?, ?, 'Unics news', 1)", (f"1:1:{n}", time.time() - 600, time.time() + 3000))
con.close()
A("PUT", "/api/me/prefs", {"home_sections": json.dumps({"custom": [{"id": "c-1", "title": "Channels", "rule": "channels", "channels": [50], "libs": []}]})})
was_home = "bTV Unics" in json.dumps(A("GET", "/api/home"), ensure_ascii=False)
OURS = f"127.0.0.1:{srv.port}"
THEIRS = re.compile("|".join([re.escape(pr.base.split("//")[1]), re.escape(pr.ip), "AA:0[1-9]", r"/play/K\d", "secret"]))


def names(include_admin=False):
    return [c["name"] for c in (A("GET", "/api/admin/livetv") if include_admin else A("GET", "/api/livetv/channels"))["channels"]]


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        went, said, bad = [], [], []

        async def device(year=None, **k):
            ctx = await b.new_context(**({"viewport": {"width": 1440, "height": 900}} | k))
            q = await engine2017.become(ctx, year) if year else ""
            await ctx.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
            page = await ctx.new_page()
            page.q = q
            page.on("request", lambda r: went.append(r.url))
            page.on("pageerror", lambda e: bad.append(str(e)))

            async def read(r):
                try:
                    if "/api/" in r.url and "video" not in (r.headers.get("content-type") or ""):
                        said.append((r.url, json.dumps(dict(r.headers)) + (await r.body()).decode("utf-8", "replace")))
                    elif 300 <= r.status < 400:
                        said.append((r.url, json.dumps(dict(r.headers))))
                except Exception:                      # noqa: BLE001 - an answer to a page that has gone
                    pass
            page.on("response", lambda r: asyncio.ensure_future(read(r)))
            return page

        async def go(page, path, wait):
            """The first time by its address; after that the way a person moves about, inside the page."""
            if page.url == "about:blank":
                await page.goto(f"{srv.base}/{'?tv=1' + page.q if page.q else ''}#/{path}")
            else:
                # Back is what closes a channel; going to another page only makes it small, and it plays on
                if await page.evaluate("(() => { const on = !!document.querySelector('#player'); if (on) dispatchEvent(new CustomEvent('lenta:back', { cancelable: true, detail: {} })); return on; })()"):
                    await page.wait_for_timeout(700)
                await page.evaluate("p => { location.hash = '#/' + p; }", path)
                await page.wait_for_timeout(400)
            await page.wait_for_selector(wait, timeout=30000)

        async def moving(page, secs=12):
            """The picture is there and goes on: its clock, and that there is one."""
            for _ in range(int(secs * 4)):
                t = await page.evaluate("(() => { const v = document.querySelector('#pv'); return v && v.videoWidth ? v.currentTime : 0; })()")
                if t:
                    await page.wait_for_timeout(1500)
                    if await page.evaluate("document.querySelector('#pv')?.currentTime || 0") > t + 0.7:
                        return True
                await page.wait_for_timeout(250)
            return False

        empty = Path(shelf.DATA) / "backups" / "livetv-20261226-224658.db"
        empty.parent.mkdir(exist_ok=True)
        empty.write_bytes(b"")
        async def one_seat():
            """One address, as Vlad has. The page says nothing when it moves on, as when its goodbye is lost."""
            src = next(x for x in A("GET", "/api/admin/livetv")["sources"] if x["kind"] == "m3u")["id"]
            await go(pc, "library/9", ".tv-card")
            await until(lambda: not pr.on(), 25)
            A("PATCH", f"/api/admin/livetv/sources/{src}", {"urls": [pr.address()]})
            await asyncio.sleep(3)
            for k in ("Nova HD", "RING BG HD", "Travel TV", "RING BG HD"):
                got = A("POST", f"/api/livetv/channels/{ids[k]}/watch", {"screen": "one"})
                if A.status != 200:
                    print("   ", k, got)
                    return False
            other = A("POST", f"/api/livetv/channels/{ids['Nova HD']}/watch", {"screen": "two"})
            busy = A.status == 409 and "RING BG HD is on" in json.dumps(other)
            A("POST", f"/api/livetv/channels/{ids['RING BG HD']}/watch", {"screen": "one"})         # Try again: still one viewer
            still = A("GET", "/api/admin/livetv/live")["feeds"][0]["viewers"] == 1
            A("PATCH", f"/api/admin/livetv/sources/{src}", {"urls": [pr.address(), pr.address("AA:02")]})
            await asyncio.sleep(3)
            return busy and still

        print("1. NetTV in place of Unics, as it is done in Settings")
        pc = await device()
        await go(pc, "settings/livetv", "#tv-add")
        await pc.click("#tv-add")
        await pc.fill("#p-name", "NetTV")
        await pc.fill("#p-url", pr.address() + "\n" + pr.address("AA:02"))
        check("it offers to take Unics' place, and says Unics is kept", "Unics" in await pc.inner_text("#pform") and await pc.is_checked("#p-only"))
        await pc.click("#pform button.primary")
        await until(lambda: any("shown" in (s["status"] or "") for s in A("GET", "/api/admin/livetv")["sources"]))
        now = names()
        check("the channels are NetTV's, and none of Unics'", len(now) == 12 and not any("Unics" in n for n in now), now)
        libs = [x for x in A("GET", "/api/libraries") if x["kind"] == "livetv"]
        check("one Live TV in the menu, counting only what is on", len(libs) == 1 and libs[0]["count"] == 12, libs)
        check("Unics is not found by name either", A("GET", "/api/find?q=bTV%20Unics&kind=channel").get("channel_id") is None
              and not any("Unics" in c["title"] for c in A("GET", "/api/search?q=Unics").get("channels", [])))
        check("nor drawn on Home, where it was", was_home and "bTV Unics" not in json.dumps(A("GET", "/api/home"), ensure_ascii=False))
        back = A("GET", "/api/admin/livetv")["backups"]
        check("a backup was made first, with Unics whole in it", back and back[0]["sources"] == [{"name": "Unics", "channels": 2, "on": True}], back)
        check("a backup that failed on 1.36.0 and stayed behind empty is not offered", empty.exists() and empty.name not in [x["name"] for x in back], back)
        f = Path(shelf.DATA) / "backups" / back[0]["name"] if back else Path("/none")
        check("which only the server's own account can read", f.exists() and oct(f.stat().st_mode & 0o777) == "0o600")

        print("\n2. each channel once, in its best quality, in the provider's order")
        got = {c["name"]: c for c in A("GET", "/api/livetv/channels")["channels"]}
        check("HD in place of the ordinary one, under one number", [n for n, c in sorted(got.items(), key=lambda x: x[1]["number"])][:3] == ["БНТ 1 HD", "Nova HD", "RING BG HD"], list(got))
        check("Нова and Nova HD are one channel; Travel TV and Travel Channel are two", "Нова" not in got and "Travel TV" in got and "Travel Channel HD" in got)
        check("Discovery Channel and Discovery HD are one", "Discovery HD" in got and "Discovery Channel" not in got)
        check("4K gives way to what every television can show", "Diema Sport 2 HD" in got and "Diema Sport 2 4K" not in got)
        check("copies for slow lines, adult channels and tests are out of sight", not {"bTV LQ", "Night HD", "Nova HD 50p test"} & set(got))
        check("a name with commas and quotes is read whole", 'Кино, "Арена"' in got)
        check("and all of it can be shown from Settings", len(names(True)) == 20, len(names(True)))
        ids = {n: c["id"] for n, c in got.items()}
        A("PATCH", f"/api/admin/livetv/channels/{ids['RING BG HD']}", {"number": 1})
        hidden = next(c for c in A("GET", "/api/admin/livetv")["channels"] if c["name"] == "Diema Sport 2 4K")
        A("PATCH", f"/api/admin/livetv/channels/{hidden['id']}", {"hidden": False})
        pr.extra = [("Спорт", "BOXING 50p", "box", "h264")]
        tivi = next(s for s in A("GET", "/api/admin/livetv")["sources"] if s["kind"] == "m3u")["id"]
        A("POST", f"/api/admin/livetv/sources/{tivi}/scan", {})
        await until(lambda: "BOXING 50p" in names())
        got = {c["name"]: c for c in A("GET", "/api/livetv/channels")["channels"]}
        check("read again: what you changed stays, and a new channel comes after the rest", got["RING BG HD"]["number"] == 1 and "Diema Sport 2 4K" in got and got.get("BOXING 50p", {}).get("number") == 13,
              {n: c["number"] for n, c in got.items()})

        print("\n3. the logos and the guide come through LENTA")
        guide = await until(lambda: A("GET", "/api/livetv/epg/now")["channels"])
        check("what is on, in Bulgarian", "Предаване bnt1" in json.dumps(guide, ensure_ascii=False), guide)
        check("on the right channels", str(ids["БНТ 1 HD"]) in guide and str(ids["Eurosport"]) not in guide)
        logo = lambda: con_logo(ids["БНТ 1 HD"])
        await until(lambda: logo()[:4] == b"\x89PNG")
        check("the logo is a picture LENTA has itself", logo()[:4] == b"\x89PNG", logo()[:40])

        print("\n4. watching, on a computer, a phone and a television of 2017")
        phone = await device(viewport={"width": 412, "height": 900}, is_mobile=True, has_touch=True)
        tv = await device(2017, viewport={"width": 1920, "height": 1080})
        await go(pc, "library/9", ".tv-card")
        check("the page has a button for each kind of channel", await pc.locator("[data-tvg]").count() >= 5)
        await pc.click('[data-tvg="Спорт"]')
        check("and shows only that kind", set(await pc.locator(".tv-card:visible").evaluate_all("e => e.map(x => x.dataset.of)")) == {"Спорт"})
        await go(phone, "library/9", ".tv-card")
        await go(tv, "library/9", ".tv-card")
        for _ in range(4):
            if await tv.evaluate("document.activeElement.dataset.tvg !== undefined"):
                break
            await tv.keyboard.press("ArrowDown")
            await tv.wait_for_timeout(250)
        await tv.keyboard.press("ArrowRight")
        await tv.wait_for_timeout(250)
        await tv.keyboard.press("Enter")
        await tv.wait_for_timeout(300)
        seen = set(await tv.locator(".tv-card:visible").evaluate_all("e => e.map(x => x.dataset.of)"))
        await tv.keyboard.press("ArrowDown")
        await tv.wait_for_timeout(300)
        check("the remote reaches the kinds, chooses one, and goes on to its channels", len(seen) == 1 and await tv.evaluate("!!document.activeElement.dataset.ch"), seen)
        if "--look" in sys.argv:
            await go(pc, "library/9", ".tv-card")
            for n, page in (("pc", pc), ("phone", phone), ("tv", tv)):
                await page.wait_for_timeout(1200)
                await page.screenshot(path=f"/tmp/look-{n}.png")
            await go(pc, "settings/livetv", "#tv-add")
            await pc.set_viewport_size({"width": 1440, "height": 1700})
            await pc.wait_for_timeout(900)
            await pc.screenshot(path="/tmp/look-set.png")
            await pc.set_viewport_size({"width": 1440, "height": 900})
        for name, page in (("computer", pc), ("phone", phone), ("television", tv)):
            await go(page, f"play/live/{ids['БНТ 1 HD']}", "#pv")
            check(f"{name}: the channel plays", await moving(page))
            bar = await page.evaluate("(document.querySelector('.dk-s') || {}).textContent || ''")
            check(f"{name}: its bar says what is on, until when, and what comes next", "Предаване bnt1 0 (" in bar and "Next: Предаване bnt1 1" in bar and bar.startswith("Channel "), bar)
        if "--look" in sys.argv:
            await tv.keyboard.press("ArrowDown")
            await tv.wait_for_timeout(500)
            await tv.screenshot(path="/tmp/look-bar.png")
        await pc.evaluate("(() => { const d = Date.now; Date.now = () => d() + 3600e3; })()")
        await asyncio.sleep(17)
        bar = await pc.evaluate("document.querySelector('.dk-s').textContent")
        check("and follows when the next one begins", "Предаване bnt1 1 (" in bar and "Next: Предаване bnt1 2" in bar, bar)
        await pc.reload()
        await pc.wait_for_selector("#pv")
        await moving(pc)
        check("three devices, and the provider sees one", await until(lambda: pr.on() == ["БНТ 1 HD"], 15), pr.on())
        await go(phone, f"play/live/{ids['Eurosport']}", "#pv")
        check("a second channel beside it, with the second address; an old format is converted by itself", await moving(phone, 20) and pr.on() == ["Eurosport", "БНТ 1 HD"], pr.on())
        check("the first is not disturbed", await moving(pc))
        await go(tv, f"play/live/{ids['RING BG HD']}", "body")
        await tv.wait_for_timeout(5500)
        words = await tv.inner_text("body")
        check("a third is refused in words that say what is on", "2 channels at a time" in words and "Eurosport" in words, words[:200])
        await go(phone, "settings/livetv", "#tv-add")
        await phone.wait_for_timeout(700)
        await go(phone, "guide", ".guide-row, .empty")
        await phone.wait_for_timeout(500)
        await go(phone, "library/9", ".tv-card")
        check("left, and the provider is let go within seconds", await until(lambda: pr.on() == ["БНТ 1 HD"], 25), pr.on())
        for k in ("RING BG HD", "Nova HD", "Travel TV"):
            await go(tv, f"play/live/{ids[k]}", "#pv")
            check(f"changing channel: {k}", await moving(tv))

        print("\n5. when the provider fails")
        await go(phone, "", "body")
        for name, page in (("television", tv), ("computer", pc)):
            pr.mended = False
            await go(page, f"play/live/{ids['Breaks']}", "#pv")
            await moving(page)
            await until(lambda: getattr(pr, "mended", False), 20)
            await page.wait_for_timeout(9000)
            check(f"{name}: the channel broke off in the middle of a picture, was asked for again, and goes on", pr.mended and "Breaks" in pr.on() and await moving(page, 15), pr.on())
            check(f"{name}: nobody had to be told, and nobody had to press play", "stopped" not in (await page.inner_text("body")).lower()
                  and not await page.evaluate("document.querySelector('#pv').paused"))
            await go(page, "library/9", ".tv-card")
            await until(lambda: "Breaks" not in pr.on(), 25)
        for name, word in (("Closed", "403"), ("Inside", "will not open")):
            said_no = json.dumps(A("POST", f"/api/livetv/channels/{ids[name]}/watch", {}), ensure_ascii=False)
            check(f"{name}: said in words, without an address", word in said_no and not THEIRS.search(said_no), said_no)

        print("\n5b. a picture that comes in and that a screen cannot show (1.36.2: Max Sport 1 HD, 26 Dec)")
        pr.extra.append(("Спорт", "Picky HD", "picky", "picky"))
        await go(pc, "library/9", ".tv-card")
        await until(lambda: not pr.on(), 25)
        A("POST", f"/api/admin/livetv/sources/{tivi}/scan", {})
        await until(lambda: "Picky HD" in names())
        ids["Picky HD"] = {c["name"]: c["id"] for c in A("GET", "/api/livetv/channels")["channels"]}["Picky HD"]
        await go(pc, f"play/live/{ids['Picky HD']}", "#pv")
        check("the computer says so, LENTA converts it, and it plays, with nothing pressed", await moving(pc, 45), (await pc.inner_text("body"))[-300:])
        # The picture as it comes can move for two seconds before the browser refuses it: the check is for what comes after that.
        await until(lambda: (A("GET", "/api/admin/livetv/live")["feeds"] or [{}])[0].get("mode") == "transcode", 20)
        check("and it plays on after that", await moving(pc, 20))
        feed = A("GET", "/api/admin/livetv/live")["feeds"][0]
        check("it is converted, once", feed["name"] == "Picky HD" and feed["mode"] == "transcode", feed)
        await go(pc, "guide", "body")
        A("POST", f"/api/livetv/channels/{ids['Picky HD']}/watch", {"screen": "log"})
        await go(pc, "settings/livetv", "[data-flog]")
        await pc.click("[data-flog]")
        await pc.wait_for_timeout(1500)
        text = await pc.inner_text(".tv-trace:not([hidden])")
        check("its log opens from Settings, and says what the screen said", "cannot show the picture" in text and "converting it" in text, text[-400:])
        A("POST", f"/api/livetv/channels/{ids['Picky HD']}/watch", {"screen": "log"})
        await go(tv, f"play/live/{ids['Picky HD']}", "#pv")
        check("the television plays it too", await moving(tv, 30))
        await go(tv, "library/9", ".tv-card")
        await until(lambda: not pr.on(), 25)
        await go(pc, f"play/live/{ids['Picky HD']}", "#pv")
        check("and next time it is converted from the start", await moving(pc, 15) and A("GET", "/api/admin/livetv/live")["feeds"][0]["mode"] == "transcode")
        check("the next channel is never refused because of the last: one address, and four channels one after another", await one_seat(), "")

        print("\n6. NOBODY IN THE HOUSE IS KNOWN TO THE PROVIDER")
        await pc.wait_for_timeout(500)
        out = {re.sub(r"^\w+://", "", u).split("/")[0] for u in went if u.startswith(("http", "ws"))}
        check(f"{len(went)} requests from a computer, a phone and a television, and every one went to LENTA", out == {OURS}, out)
        leaks = [(u, THEIRS.search(t)[0]) for u, t in said if THEIRS.search(re.sub(r'"(host|url)": ?"' + re.escape(pr.ip) + r'[^"]*"|"servers": ?\[[^\]]*\]', "", t))]
        check(f"{len(said)} answers LENTA gave them, and no address of the provider's in any", not leaks, leaks[:3])
        who = {m.get("user-agent") for m in pr.met}
        check(f"the provider was spoken to {len(pr.met)} times, always by one player under one name", len(who) == 1 and all(w.startswith("Lavf/") for w in who), who)
        heads = {k for m in pr.met for k in m} - {"path"}
        check("which said nothing but what it wanted", heads <= {"user-agent", "accept", "accept-encoding", "range", "connection", "host", "icy-metadata"}, heads)
        # A request must name the host it goes to. Here that is this very machine, whose address may look like ours (192.168…):
        # only that one value is left out, and only where it is exactly the provider's own. Anywhere else it is still a leak.
        everything = json.dumps([{k: v for k, v in m.items() if not (k == "host" and v == pr.base.split("//")[1])} for m in pr.met])
        check("no LENTA, no address of ours, no name of a device", not re.search(r"lenta|127\.0\.0\.1|192\.168|mozilla|chrome|tizen|cookie|referer", everything, re.I), re.findall(r"lenta|127\.0\.0\.1|192\.168|mozilla|chrome|tizen|cookie|referer", everything, re.I)[:3])
        logs = json.dumps([A("GET", "/api/admin/livetv/live"), A("GET", "/api/admin/livetv/live-failures"), A("GET", "/api/admin/livetv")]
                          + [A("GET", f"/api/admin/livetv/live/{x['id']}/log") for x in A("GET", "/api/admin/livetv/live")["feeds"]])
        check("and no address in the logs of a channel", not re.search(r"AA:0\d|/play/K", logs), re.findall(r".{40}(?:AA:0\d|/play/K).{20}", logs)[:2])
        check("no error on any page", not bad, bad[:3])

        print("\n7. a new address, and going back to Unics")
        await go(pc, "settings/livetv", "#tv-add")
        page = await pc.content()
        check("Settings shows whose it is and never the address", pr.ip in page and "AA:01" not in page)
        A("PATCH", f"/api/admin/livetv/sources/{tivi}", {"urls": [pr.address("AA:02")]})
        src = await until(lambda: next((s for s in A("GET", "/api/admin/livetv")["sources"] if s["id"] == tivi and s["config"]["seats"] == 1), None))
        check("the address can be changed, and the channels keep their places", src and {c["name"]: c["id"] for c in A("GET", "/api/livetv/channels")["channels"]}["БНТ 1 HD"] == ids["БНТ 1 HD"])
        await go(pc, "settings/livetv", "[data-only]")
        await pc.click('[data-only="1"]')
        await pc.locator(".modal button", has_text="Use this one").click()
        await until(lambda: "bTV Unics" in names())
        u = A("GET", "/api/livetv/channels")["channels"]
        check("one press, and Live TV is Unics again as it was", [(c["id"], c["number"], c["name"]) for c in u] == [(50, 5, "bTV Unics"), (60, 6, "Nova Unics")], u)
        check("with its guide", "Unics news" in json.dumps(A("GET", "/api/livetv/epg/now")))
        check("and its row on Home", "bTV Unics" in json.dumps(A("GET", "/api/home"), ensure_ascii=False))
        check("and nothing of NetTV is asked for or on", await until(lambda: not pr.on(), 5) is True, pr.on())
        A("POST", f"/api/livetv/channels/{ids['БНТ 1 HD']}/watch", {})
        check("a channel of the one that is off cannot be opened by an old link", A.status == 409 and not pr.on(), A.status)
        first = back[0]["name"]
        broken = empty.with_name("livetv-20261226-224659.db")
        broken.write_bytes(b"not a database at all, whatever its name says" * 40)
        said_no = json.dumps(A("POST", f"/api/admin/livetv/backups/{broken.name}/restore", {}))
        check("a backup that cannot be read changes nothing, and says so", A.status == 507 and "nothing was changed" in said_no and "bTV Unics" in names(), said_no)
        broken.unlink()
        home = empty.parent
        home.rename(home.with_name("away"))
        home.write_text("a file where the folder should be")
        n = len(A("GET", "/api/admin/livetv")["sources"])
        said_no = json.dumps(A("POST", "/api/admin/livetv/playlists", {"name": "X", "url": pr.address(), "only": True}))
        check("no backup, no change: Live TV is left as it is, in words", A.status == 507 and "nothing was changed" in said_no
              and len(A("GET", "/api/admin/livetv")["sources"]) == n and "bTV Unics" in names(), said_no)
        home.unlink()
        home.with_name("away").rename(home)
        A("POST", f"/api/admin/livetv/backups/{first}/restore", {})
        o = A("GET", "/api/admin/livetv")
        check("the backup puts back exactly what there was", [s["name"] for s in o["sources"]] == ["Unics"] and len(o["channels"]) == 2 and "Unics news" in json.dumps(A("GET", "/api/livetv/epg/now")), o["sources"])
        check("having backed up what it replaced", len(o["backups"]) >= 3 and any(any(s["name"] == "NetTV" for s in x["sources"]) for x in o["backups"]))
        await b.close()

    print("\n8. what the provider sends is not trusted")
    sys.path.insert(0, str(shelf.ROOT / "server"))
    os.environ["LENTA_DATA_DIR"] = shelf.DATA
    from lenta import iptv
    bomb = b'<?xml version="1.0"?><!DOCTYPE tv [<!ENTITY a SYSTEM "file:///etc/passwd">]><tv><programme start="20300101000000" channel="x"><title>&a;</title></programme></tv>'
    try:
        iptv.parse_guide(bomb, {"x"})
        check("a guide that reaches for a file is refused", False)
    except iptv.ProviderError:
        check("a guide that reaches for a file is refused", True)
    check("times are read with their zone", iptv._when("20261226210000 +0200") == iptv._when("20261226190000") == iptv._when("20261226190000 +0000"))
    from lenta import livestream, livetv
    sid = livetv.add_source("m3u", "Another", {"url": "http://192.0.2.9/m/x"})
    new = livetv.source(livetv.add_source("tuner", "Unics in another port", {"device": "usb:y"}))
    check("a tuner moved to another port does not push itself back in", new["enabled"] == 0 and livetv.source(sid)["enabled"] == 1)
    f = livestream.Feed(id="x", channel_id=1, name="x", number=1, device="", adapter=-1, index=-1, frequency=0, service_id=0, directory=Path("/tmp/x"), net={"video": "", "source": {}})
    def way(accel, video="h264", **cfg):
        f.net = {"video": video, "source": {"config": cfg}}
        livestream.hw["accel"] = accel
        return "as it comes" if livestream._passes(f) else "converted"
    check("with a graphics card every channel is converted, so every screen gets the same plain picture", way("nvenc") == way("nvenc", "") == "converted")
    check("unless the provider's own picture is asked for; without a card it is sent on, and converted when a screen refuses it",
          way("nvenc", passthrough=True) == way("none") == way("none", "") == "as it comes" and way("none", "mpeg2video") == way("nvenc", "mpeg2video", passthrough=True) == "converted")
    livestream.hw["accel"] = "nvenc"
    cmd = livestream.build_net_command(f, "http://192.0.2.9/x", False)
    check("on the card, at the rate HD is sent", "h264_nvenc" in cmd and cmd[cmd.index("-b:v") + 1] == "8000000" and "copy" not in cmd, cmd)
    livestream.hw["accel"] = "none"
    f.net = {"video": "", "source": {}}
    cmd = livestream.build_net_command(f, "file:///etc/passwd", True)
    check("the converter may open the web and nothing else", cmd[cmd.index("-protocol_whitelist") + 1] == "http,https,tcp,tls,crypto,hls")


def con_logo(cid):
    got = A("GET", f"/api/livetv/channels/{cid}/logo")
    return got if isinstance(got, bytes) else b""


try:
    asyncio.run(main())
finally:
    srv.stop()
print(f"\n{'ALL PASSED' if not fails else f'{len(fails)} FAILED: ' + '; '.join(fails)}")
sys.exit(bool(fails))
