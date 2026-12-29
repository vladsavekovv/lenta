"""1.37.0 — Live TV for a program that is spoken to: channels by their sound, the guide by a word, the seats, and an answer
that is true.

Vlad, 27 Dec: "start build all of them", after Jarvis's trial of 1.36.3: 18 of 29 channel names said in Bulgarian found
nothing or could not be chosen, a refused channel was reported as done, and one question about the evening meant reading
megabytes. LENTA_ROOT points it at another version's tree, to see it fail there.
"""
import asyncio
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine2017                                                             # noqa: E402
import provider                                                               # noqa: E402
import shelf                                                                  # noqa: E402

fails = []


def check(name, ok, more=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({str(more)[:400]})' if more != '' and not ok else ''}", flush=True)
    if not ok:
        fails.append(name)


pr = provider.Provider(tokens=("AA:01",))
srv = shelf.Server()
A = srv.admin
said = []
used = []


def key(scopes, user_id=None):
    k = A("POST", "/api/admin/assistant-keys", {"name": "J", "scopes": scopes, **({"user_id": user_id} if user_id else {})})["key"]

    def ask(method, path, body=None):
        r = urllib.request.Request(srv.base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                   headers={"authorization": f"Bearer {k}", "content-type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=30) as x:
                raw, ask.status = x.read(), x.status
        except urllib.error.HTTPError as e:
            raw, ask.status = e.read(), e.code
        said.append(raw.decode("utf-8", "replace"))
        try:
            got = json.loads(raw)
        except ValueError:
            got = {}
        if ask.status == 200:
            used.append((method, path.split("?")[0], got))
        return got
    return ask


srv.sql("INSERT INTO libraries (id, name, kind, paths, position, created_at) VALUES (9, 'Live TV', 'livetv', '[]', 9, 1)")
J, bare = key(["watch", "titles"]), key(["watch"])
guest_id = next(u["id"] for u in A("GET", "/api/admin/users")["users"] if u["username"] == "guest") if isinstance(A("GET", "/api/admin/users"), dict) \
    else next(u["id"] for u in A("GET", "/api/admin/users") if u["username"] == "guest")
G = key(["watch"], guest_id)                    # an account without a live TV library

# ---------------------------------------------------------------- 1. names
print("\n1. a channel by the name somebody says")
NAMES = ["БНТ 1 HD", "bTV HD", "Нова HD", "bTV Comedy HD", "bTV Cinema HD", "bTV Action HD", "Nova News HD", "KinoNova HD", "Diema HD", "Diema Family HD",
         "Star Life HD", "Star Crime HD", "Star Channel HD", "БНТ 2 HD", "БНТ 3 HD", "AXN", "AXN Black", "AXN White", "Animal Planet HD", "NatGeo HD", "NatGeo Wild HD",
         "History HD", "Viasat History HD", "Viasat Nature HD", "Discovery HD", "Travel Channel HD", "Travel TV", "24 Kitchen HD", "HBO HD", "HBO 2 HD", "Cinemax HD",
         "Eurosport HD", "Eurosport 2 HD", "Nova Sport HD", "RING BG HD", "Diema Sport HD", "Diema Sport 2 HD", "Diema Sport 3 HD", "Max Sport 1 HD", "Max Sport 2 HD",
         "Max Sport 4 HD", "CNN International", "Euronews BG HD", "Канал 3 HD", "BG DNES HD", "KCN 1", "MTV", "Планета HD", "Планета Фолк", "Rock TV", "Super Toons HD"]
srv.sql("INSERT INTO tv_sources (id, kind, name, config, enabled, status, last_scan, found, created_at) VALUES (1, 'm3u', 'List', '{\"url\": \"http://192.0.2.2/m/x\"}', 1, 'ok', ?, 2, 1)", (time.time(),))
for n, name in enumerate(NAMES, 1):
    srv.sql("INSERT INTO tv_channels (id, source_id, uid, name, number, provider, kind, tune, last_seen) VALUES (?,1,?,?,?,?,'tv','{}',1)",
            (n, f"u{n}", name, n, "Спорт" if "port" in name or "RING" in name else "Кино"))


def find(q, ask=J):
    return ask("GET", "/api/find?kind=channel&q=" + urllib.parse.quote(q))


# As 1.36.3 answered them, and must go on answering
for q, name in {"Нова": "Нова HD", "btv": "bTV HD", "bTV Action": "bTV Action HD", "БНТ 1": "БНТ 1 HD", "бнт едно": "БНТ 1 HD", "Diema Sport 2": "Diema Sport 2 HD",
                "Ring": "RING BG HD", "NatGeo": "NatGeo HD", "HBO": "HBO HD", "Nova Sport": "Nova Sport HD", "33": NAMES[32]}.items():
    r = find(q)
    check(f"„{q}“ → {name}, as before", r.get("channel_name") == name and r.get("by_sound") is False, r)
for q, name in {"Nova": "Нова HD", "бтв": "bTV HD", "би ти ви": "bTV HD", "бТВ екшън": "bTV Action HD", "БНТ": "БНТ 1 HD", "Диема": "Diema HD", "Диема спорт": "Diema Sport HD",
                "Диема спорт 2": "Diema Sport 2 HD", "диема спорт три": "Diema Sport 3 HD", "Макс спорт 1": "Max Sport 1 HD", "макс спорт едно": "Max Sport 1 HD",
                "макс спорт четири": "Max Sport 4 HD", "Ринг": "RING BG HD", "Евроспорт": "Eurosport HD", "Eurosport 1": "Eurosport HD", "евроспорт две": "Eurosport 2 HD",
                "Дискавъри": "Discovery HD", "ХБО": "HBO HD", "ейч би о": "HBO HD", "National Geographic": "NatGeo HD", "Нешънъл Джиографик": "NatGeo HD",
                "нат джео уайлд": "NatGeo Wild HD", "Нова спорт": "Nova Sport HD", "Нова Нюз": "Nova News HD", "кино нова": "KinoNova HD", "канал 33": NAMES[32],
                "виасат нейчър": "Viasat Nature HD", "травъл ченъл": "Travel Channel HD", "ей екс ен блек": "AXN Black", "си ен ен": "CNN International",
                "евронюз": "Euronews BG HD", "стар крайм": "Star Crime HD"}.items():
    r = find(q)
    check(f"„{q}“ → {name}", r.get("channel_name") == name and r.get("by_sound") is True and r.get("action") == "open", {k: r.get(k) for k in ("channel_name", "matches", "candidates")})
r = find("Макс спорт 3")
check("a number that is not there is not answered with another", r.get("channel_id") is None, r)
for q in ("Терминатор", "тенис", "канал", "а", "лампа", "кино"):
    r = find(q)
    check(f"„{q}“ is no channel", r.get("channel_id") is None, r.get("channel_name"))
r = find("травъл")
check("two that fit are both offered, and neither is chosen", r.get("channel_id") is None and r.get("ambiguous") is True
      and {c["channel_name"] for c in r.get("candidates", [])} == {"Travel Channel HD", "Travel TV"}, r)
srv.sql("UPDATE tv_channels SET hidden = 1 WHERE name = 'RING BG HD'")
check("a hidden channel is not found", find("Ринг").get("channel_id") is None)
srv.sql("UPDATE tv_channels SET hidden = 0")
r = find("макс спорт едно", bare)
check("without „titles“ the answer is the id alone", r.get("channel_id") == NAMES.index("Max Sport 1 HD") + 1 and "Max" not in json.dumps(r), r)
check("an account without Live TV finds nothing", find("макс спорт едно", G).get("matches") == 0)

# ---------------------------------------------------------------- 2. the guide
print("\n2. a word in the guide")
now = time.time()


def show(name, ev, start, title, summary="", description="", hours=1.0):
    srv.sql("INSERT INTO tv_programmes (source_id, uid, event_id, start, stop, title, summary, description, updated_at) VALUES (1,?,?,?,?,?,?,?,1)",
            (f"u{NAMES.index(name) + 1}", ev, start, start + hours * 3600, title, summary, description))


show("Max Sport 1 HD", 1, now - 600, "Футбол: Лига 1")
show("Max Sport 1 HD", 2, now + 7200, "Боксът тази вечер", "Усик срещу Фюри")
show("Diema Sport HD", 1, now + 3600, "Спортни новини", description="Най-доброто от Boxing Night и още")
show("RING BG HD", 1, now - 600, "UFC: Лас Вегас")
show("RING BG HD", 2, now + 20 * 3600, "БОКС: реванш")
show("HBO HD", 1, now + 1800, "Кибоксьор", "Филм за един кикбокс")
show("HBO HD", 2, now + 5400, "Суфци", "ufcx")


def guide(q="", **k):
    return J("GET", "/api/livetv/guide/search?" + urllib.parse.urlencode({"q": q, **k}))


def got(r):
    return [(p["channel_name"], p["title"], p["found_in"]) for p in r.get("programmes", [])]


r = guide("бокс")
check("„бокс“ finds „Боксът“, in the next twelve hours only, and not „кикбокс“", got(r) == [("Max Sport 1 HD", "Боксът тази вечер", "title")], got(r))
r = guide("бокс, boxing", hours=24)
check("either word, any case; in the title first, then in the text", got(r) == [("Max Sport 1 HD", "Боксът тази вечер", "title"), ("RING BG HD", "БОКС: реванш", "title"),
                                                                             ("Diema Sport HD", "Спортни новини", "text")], got(r))
check("what it says about itself is there to be read out", (r.get("programmes") or [{}])[0].get("text") == "Усик срещу Фюри", r)
r = guide("ufc")
check("three letters are a whole word", got(r) == [("RING BG HD", "UFC: Лас Вегас", "title")] and r["programmes"][0]["on_now"] is True, got(r))
check("it says how far the guide goes", abs((r.get("guide_until") or 0) - (now + 21 * 3600)) < 5, r.get("guide_until"))
r = guide(group="спорт", hours=0.1)
check("without a word: everything on now in a group", {g[0] for g in got(r)} == {"Max Sport 1 HD", "RING BG HD"}, got(r))
r = guide(channel=NAMES.index("HBO HD") + 1)
check("or on one channel", [g[1] for g in got(r)] == ["Кибоксьор", "Суфци"], got(r))
r = guide("бокс, boxing", hours=24, limit=1)
check("a short list says how many there were", len(r.get("programmes", [])) == 1 and r.get("matches") == 3, r)
guide()
check("nothing asked is refused", J.status == 400, J.status)
r = guide("бокс", group="Спортт")
check("a group that is not there is refused, and the groups are named", J.status == 400 and "Спорт" in str(r.get("detail")) and "Кино" in str(r.get("detail")), r)
check("signs and brackets are only letters to look for", guide("бокс(.*").get("matches") == 0 and J.status == 200, J.status)
G("GET", "/api/livetv/guide/search?q=x")
check("an account without Live TV may not ask", G.status in (403, 404), G.status)
t = time.time()
con = sqlite3.connect(Path(shelf.DATA) / "lenta.db", timeout=20)
with con:
    con.executemany("INSERT INTO tv_programmes (source_id, uid, event_id, start, stop, title, summary, updated_at) VALUES (1,?,?,?,?,'Предаване за всички','кратко описание на предаването за сто знака горе долу и още малко',1)",
                    [(f"u{n}", 1000 + e, now + e * 900, now + e * 900 + 900) for n in range(1, len(NAMES) + 1) for e in range(670)])
con.close()
t = time.time()
r = guide("бокс, boxing, усик, usyk", hours=168)
took = time.time() - t
check(f"a week of {len(NAMES) * 670:,} programmes is searched in {took:.2f} s", took < 2 and r.get("matches") == 3, r.get("matches"))
srv.sql("DELETE FROM tv_sources WHERE id = 1")

# ---------------------------------------------------------------- 3. the seats, and an answer that is true
A("POST", "/api/admin/livetv/playlists", {"name": "Provider", "url": pr.address(), "only": True})
for _ in range(80):
    ids = {c["name"]: c["id"] for c in A("GET", "/api/livetv/channels")["channels"]}
    if "Eurosport" in ids and not any((s.get("scan") or {}).get("running") for s in A("GET", "/api/admin/livetv")["sources"]):
        break
    time.sleep(.25)


async def main():
    from playwright.async_api import async_playwright
    print("\n3. opening a channel, and what is said about it")
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        bad = []

        async def device(name, year=None):
            ctx = await b.new_context(viewport={"width": 1280, "height": 720})
            q = await engine2017.become(ctx, year) if year else ""
            await ctx.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
            await ctx.add_init_script(f"localStorage.setItem('lenta.deviceName', '{name}'); localStorage.setItem('lenta.device', '{name}-device-1');")
            page = await ctx.new_page()
            page.on("pageerror", lambda e: bad.append(str(e)))
            await page.goto(f"{srv.base}/{'?tv=1' + q if q else ''}#/")
            for _ in range(60):
                if any(d["name"] == name for d in (await asyncio.to_thread(J, "GET", "/api/now-playing"))["players"]):
                    break
                await asyncio.sleep(.25)
            return page

        async def see(name):
            return next((d for d in (await asyncio.to_thread(J, "GET", "/api/now-playing"))["players"] if d["name"] == name), {})

        async def order(name, body, wait=60):
            """Send it; the outcome, how long it took, and everything it was on the way."""
            r = await asyncio.to_thread(J, "POST", f"/api/players/{name}-device-1/command", body)
            if J.status != 200:
                return {"status": f"refused {J.status}", "detail": r}
            t0, seen = time.time(), []
            while time.time() - t0 < wait:
                d = await see(name)
                c = d.get("last_command") or {}
                if c.get("id") == r["command_id"]:
                    if c["status"] not in seen:
                        seen.append(c["status"])
                    if c["status"] in ("done", "failed", "expired"):
                        return {**c, "took": round(time.time() - t0, 1), "seen": seen, "device": d}
                await asyncio.sleep(.2)
            return {"status": "nothing", "seen": seen}

        async def picture(page):
            a = await page.evaluate("(() => { const v = document.querySelector('#pv'); return v ? v.currentTime : -1; })()")
            await page.wait_for_timeout(1500)
            return a >= 0 and await page.evaluate("document.querySelector('#pv')?.currentTime ?? -1") > a + .7

        async def picture_within(page, secs=20):
            for _ in range(secs):
                if await picture(page):
                    return True
            return False

        def seats():
            r = J("GET", "/api/livetv/seats")
            return tuple(r.get(k) for k in ("seats", "in_use", "free")), [c["channel_id"] for s in r.get("sources", []) for c in s["channels_on"]]

        pc, tv = await device("PC"), await device("TV", 2017)
        check("one address, nothing on: one seat, free", seats() == ((1, 0, 1), []), seats())
        NOVA, RING = ids["Nova HD"], ids["RING BG HD"]

        r = await order("PC", {"action": "open", "channel_id": NOVA, "confirm": True})
        check(f"it plays: done, once the picture moves ({r.get('took')} s), and running until then", r["status"] == "done" and "running" in r["seen"] and await picture(pc), r)
        check("and the device says it is playing at that moment", (r.get("device") or {}).get("state") == "playing", r.get("device"))
        check("the seat is taken, by that channel", seats() == ((1, 1, 0), [NOVA]), seats())

        r = await order("TV", {"action": "open", "channel_id": RING, "confirm": True})
        res = r.get("result") or {}
        check(f"no seat left: failed, seats_full ({r.get('took')} s)", (r["status"], r.get("reason")) == ("failed", "seats_full"), r)
        check("and it says what is on", res.get("channels_on") == [{"channel_id": NOVA, "screens": 1, "channel_name": "Nova HD"}], res)
        mine = await asyncio.to_thread(bare, "GET", "/api/now-playing")
        res = next(((d["last_command"] or {}).get("result") for d in mine["players"] if d["name"] == "TV"), None)
        check("a key without „titles“ hears the id only", (res or {}).get("channels_on") == [{"channel_id": NOVA, "screens": 1}], res)
        check("what was on goes on", await picture(pc))
        check("the screen still says it in words", "at a time" in await tv.inner_text("#player-root"))

        r = await order("TV", {"action": "open", "channel_id": NOVA, "confirm": True})
        check(f"the channel that is on, on a second screen (2017): done ({r.get('took')} s)", r["status"] == "done" and await picture(tv), r)
        check("and it takes no seat", seats() == ((1, 1, 0), [NOVA]) and pr.on() == ["Nova HD"], (seats(), pr.on()))
        r = await order("TV", {"action": "open", "channel_id": NOVA, "confirm": True})
        check("asked again for what is on already: done, and nothing starts again", r["status"] == "done" and r["took"] < 6 and await picture(tv), r)

        r = await order("TV", {"action": "open", "channel_id": RING, "confirm": True})
        check("still no seat while the computer watches", r.get("reason") == "seats_full", r)
        await order("PC", {"action": "stop"})
        r = await order("TV", {"action": "open", "channel_id": RING, "confirm": True})
        check(f"the seat is given up, and the same refused channel is asked for again: done ({r.get('took')} s)", r["status"] == "done" and await picture(tv), r)
        check("with nothing of the refusal left on the screen", "at a time" not in await tv.inner_text("#player-root"))
        await order("TV", {"action": "stop"})
        await asyncio.sleep(2)

        check("and stop is stop: it does not put on the channel from before", "Nova HD" not in pr.on() and seats()[0] == (1, 0, 1) and await tv.evaluate("!document.querySelector('#pv')"), (pr.on(), seats()))

        r = await order("PC", {"action": "open", "channel_id": ids["Closed"], "confirm": True}, 90)
        check(f"a channel the provider does not send: failed, not_started ({r.get('took')} s)", (r["status"], r.get("reason")) == ("failed", "not_started"), r)
        await order("PC", {"action": "stop"})
        await asyncio.sleep(1)

        first = asyncio.ensure_future(order("PC", {"action": "open", "channel_id": NOVA, "confirm": True}))
        await pc.wait_for_function("document.querySelector('#pv')", timeout=15000)
        await pc.evaluate("location.hash = '#/play/live/%d'" % RING)
        r = await first
        # last_command is only this command's as long as no other was sent, and none was
        check("another channel chosen by hand meanwhile: failed, moved_on", (r["status"], r.get("reason")) == ("failed", "moved_on"), r)

        await order("PC", {"action": "stop"})
        await asyncio.sleep(1)
        r = await order("PC", {"action": "open", "channel_id": RING})
        check(f"without confirm it answers as soon as it is asked, as before ({r.get('took')} s)", r["status"] == "done" and r["took"] < 3 and r.get("result") is None, r)
        for body in ({"action": "open", "item_id": 1, "confirm": True}, {"action": "play", "confirm": True}):
            r = await order("PC", body)
            check(f"confirm is for a channel: {body} is refused", r["status"] == "refused 400", r)
        await tv.evaluate("location.hash = '#/library/9'")
        await tv.wait_for_selector(".tv-card", timeout=20000)
        await order("PC", {"action": "stop"})
        await asyncio.sleep(1)
        await tv.evaluate("location.hash = '#/play/live/%d'" % NOVA)
        ok = await picture_within(tv)
        await tv.evaluate("dispatchEvent(new KeyboardEvent('keydown', { keyCode: 427, bubbles: true }))")
        await tv.wait_for_timeout(1500)
        flipped = await tv.evaluate("location.hash")
        await picture_within(tv)
        await tv.evaluate("dispatchEvent(new CustomEvent('lenta:back', { cancelable: true, detail: {} }))")
        await tv.wait_for_timeout(1500)
        at = await tv.evaluate("location.hash")
        check("on a television, Back after changing channel goes to the page and not through the channels", ok and re.match(r"#/play/live/", flipped) and str(NOVA) not in flipped
              and at == "#/library/9" and await tv.evaluate("!document.querySelector('#pv')"), (ok, flipped, at))
        check("no page met an error", not bad, bad)
        await b.close()

asyncio.run(main())

# ---------------------------------------------------------------- 4. what a program is told
print("\n4. capabilities, the contract, and nothing of the provider's")
f = J("GET", "/api/capabilities")["features"]
check("the additions are announced", f.get("find", {}).get("channel_sound") == ["bg"] and f.get("players", {}).get("confirm") == ["channel_id"] and f.get("live_seats") == 1
      and f.get("guide_search", {}).get("version") == 1, {k: f.get(k) for k in ("guide_search", "live_seats")})
check("and the numbers a program may compare are what they were", (f["find"]["version"], f["players"]["version"], f.get("live_tv")) == (5, 7, 1))
g = G("GET", "/api/capabilities")["features"]
check("an account without Live TV is not offered them", not ({"live_seats", "guide_search"} & set(g)) and "confirm" not in g["players"] and "channel_sound" not in g["find"])
try:
    import jsonschema
    c = J("GET", "/api/contract")
    n, wrong = 0, []
    for e in c["endpoints"]:
        rx = re.compile(re.sub(r"\\\{\w+\\\}", "[^/]+", re.escape(e["path"])))
        for method, path, body in used:
            if method == e["method"] and rx.fullmatch(path) and isinstance(e.get("response"), dict) and e["id"] != "contract":
                n += 1
                try:
                    jsonschema.validate(body, {**e["response"], "$defs": c["$defs"]})
                except jsonschema.ValidationError as ex:
                    wrong.append(f"{e['id']}: {ex.message[:150]}")
    check(f"all {n} answers are as the contract says", n > 50 and not wrong, wrong[:2])
    check("and both calls are in it", {"guide_search", "live_seats"} <= {e["id"] for e in c["endpoints"]})
except ImportError:
    print("  skip  jsonschema is not installed")
theirs = re.compile("|".join([re.escape(pr.base.split("//")[1]), re.escape(pr.ip), "AA:0[1-9]", r"/play/K\d", r"192\.0\.2\.2"]))
leaks = [s[:200] for s in said if theirs.search(s)]
check(f"none of {len(said)} answers has an address of the provider's in it", not leaks, leaks[:1])
srv.stop()
print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED:\n  - " + "\n  - ".join(fails)))
sys.exit(1 if fails else 0)
