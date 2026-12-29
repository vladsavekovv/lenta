"""Activity (1.38.0): what every account and every assistant key does, written down and shown.

Vlad, 27 Dec 2026: "I want Lenta to keep history and monitoring for the activities of each user … visible only to an Admin user. Admin user
activity must also be included … hours of watch, what the user watched most … API users like Jarvis", "Keep history forever. Allow other
users to see their own statistics", and "Jarvis must be able to take advantage of these statistics … for all users including his own usage".

  1. the counting, with a clock of its own: time watched is the time the picture moved, by the hour it moved in; pauses, waiting, flipping
     past, a server that restarts, a film taken to another screen, a page that says what it should not;
  2. who may see what: the administrator everybody, everybody else themselves, a key only with the right, and only read;
  3. for Jarvis: every answer against the contract, his own usage, teaching him a name, the page on a screen;
  4. the pages, in a browser: a real film played, its pause and its end in the history, on the PC, the phone and the 2017 television.
Runs on servers of its own (tests/shelf.py). LENTA_ROOT=<tree> runs it against another version.
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shelf  # noqa: E402

ok = bad = 0
FULL = []


def check(what, good):
    global ok, bad
    ok, bad = ok + bool(good), bad + (not good)
    print(("  ok    " if good else "  FAIL  ") + what, flush=True)


# ------------------------------------------------------------------------------------------------ 1. the counting
CLOCK = r'''
import json, sys, time
from lenta import db, activity, auth
from lenta.config import ensure_dirs
ensure_dirs(); db.init_db(); activity.prepare()
now = time.time()
T = (now // 86400 - 2) * 86400 + 18 * 3600                    # two days ago, on a full hour
with db.db() as c:
    c.execute("INSERT INTO users(id, username, password_hash, is_admin, all_libraries, color, created_at) VALUES(1,'vlad','x',1,1,'#fff',?)", (now,))
    c.execute("INSERT INTO users(id, username, password_hash, is_admin, all_libraries, color, created_at) VALUES(2,'guest','x',0,0,'#fff',?)", (now,))
    c.execute("INSERT INTO libraries(id,name,kind,paths,created_at) VALUES(1,'Films','movies','[]',0),(2,'Private','movies','[]',0),(3,'Live','livetv','[]',0)")
    c.execute("INSERT INTO user_libraries(user_id, library_id) VALUES(2,1)")
    for i, lib, key, title in ((1, 1, 'movie:heat', 'Heat'), (2, 1, 'movie:elf', 'Elf'), (3, 2, 'movie:secret', 'Secret')):
        c.execute("INSERT INTO items(id,library_id,kind,key,title,extra,added_at,updated_at) VALUES(?,?,'movie',?,?,?,0,0)", (i, lib, key, title, json.dumps({"parsed_title": title + " (file)"})))
    c.execute("INSERT INTO assistant_keys(id,user_id,name,hash,hint,scopes,created_at) VALUES(7,1,'Jarvis','h','lk_','[]',0)")
    c.execute("INSERT INTO tv_sources(id,kind,name,enabled,config,created_at) VALUES(1,'m3u','NetTV',1,'{}',0)")
    c.execute("INSERT INTO tv_channels(id,source_id,uid,name) VALUES(5,1,'c5','Nova')")
    for n, (a, b, t) in enumerate(((0, 600, 'News'), (600, 6000, 'Boxing'))):
        c.execute("INSERT INTO tv_programmes(source_id,uid,event_id,start,stop,title,updated_at) VALUES(1,'c5',?,?,?,?,0)", (n, T + a, T + b, t))
def watch(user, device, start, seconds, item=None, channel=None, state="playing", pos=0, dur=6000, step=2, logs=None):
    t = start
    while t <= start + seconds + 1e-6:
        activity._DO["beat"](t, user_id=user, device_id=device, name=device.upper(), item_id=item, channel_id=channel, state=state, position=pos + (t - start if state == "playing" else 0), duration=dur, logs=activity.clean_logs(logs)); logs = None
        activity._sweep(t)
        t += step
    return start + seconds
def rows(q, *a):
    with db.db() as c: return [dict(r) for r in c.execute(q, a)]
out = {}
# half an hour, ten minutes of pause, half an hour more: across two hours of the clock
t = watch(1, "tv", T + 2400, 1800, item=1)
t = watch(1, "tv", t + 2, 600, item=1, state="paused", pos=1800)
t = watch(1, "tv", t + 2, 1800, item=1, pos=1800)
activity._sweep(t + 60)
p = rows("SELECT * FROM plays")[-1]
out["pause"] = [round(p["watched_s"]), round(p["paused_s"]), p["is_open"], p["to_s"], p["title"], p["completed"], p["ended_at"] == t]
out["slots"] = {str(int(r["slot"] * activity.SLOT - T)): round(r["s"]) for r in rows("SELECT slot, s FROM play_slots WHERE play_id = ?", p["id"])}
# to the end
t = watch(1, "pc", T + 20000, 120, item=2, pos=5700); activity._sweep(t + 60)
out["finished"] = rows("SELECT completed FROM plays WHERE item_id = 2")[0]["completed"]
# flipped past in six seconds; and one that never came
t = watch(1, "a", T + 30000, 6, item=2); activity._sweep(t + 60)
out["flipped"] = len(rows("SELECT 1 FROM plays WHERE device_id = 'a'"))
t = watch(1, "b", T + 31000, 40, item=2, state="buffering"); activity._sweep(t + 60)
out["never"] = [r["failed"] for r in rows("SELECT failed FROM plays WHERE device_id = 'b'")]
t = watch(1, "c", T + 32000, 8, channel=5, state="buffering", logs=[{"play": "x", "failed": "seats_full"}]); activity._sweep(t + 60)
out["refused"] = [r["failed"] for r in rows("SELECT failed FROM plays WHERE device_id = 'c'")]
# a channel: called by what most of it was
t = watch(1, "d", T + 300, 2400, channel=5); activity._sweep(t + 60)
p = rows("SELECT * FROM plays WHERE device_id = 'd'")[0]
out["channel"] = [p["kind"], p["title"], p["sub"], round(p["watched_s"]), p["completed"]]
out["programmes"] = [r["detail"] for r in rows("SELECT detail FROM play_events WHERE play_id = ? AND what = 'programme' ORDER BY at", p["id"])]
# the server goes down in the middle, and the page goes on counting its own stops from the beginning
t = watch(1, "e", T + 40000, 300, item=1, logs=[{"play": "p1", "stalls": 2, "stall_ms": 5000, "start_ms": 1200, "mode": "direct"}])
with db.db() as c: pass
activity._settle(t, None) if False else [activity._write(o, t) for o in activity._open.values()]
activity._open.clear(); activity.prepare()
t = watch(1, "e", t + 60, 300, item=1, pos=360, logs=[{"play": "p1", "stalls": 3, "stall_ms": 7000}]); activity._sweep(t + 60)
r = rows("SELECT * FROM plays WHERE device_id = 'e'")
out["restart"] = [len(r), round(r[0]["watched_s"]), r[0]["stalls"], r[0]["start_ms"]]
# the same film an hour later is another time
t = watch(1, "e", t + 3600, 60, item=1, pos=700); activity._sweep(t + 60)
out["later"] = len(rows("SELECT 1 FROM plays WHERE device_id = 'e'"))
# Jarvis opened it; the next one somebody chose
activity._DO["asks"](T + 50000, user_id=1, device_id="f", target=(1, None), key={"id": 7, "name": "Jarvis"})
t = watch(1, "f", T + 50008, 60, item=1); t = watch(1, "f", t + 2, 60, item=2); activity._sweep(t + 60)
out["by"] = [r["key_name"] for r in rows("SELECT key_name FROM plays WHERE device_id = 'f' ORDER BY id")]
activity._DO["asks"](T + 60000, user_id=1, device_id="g", target=(1, None), key={"id": 7, "name": "Jarvis"})
t = watch(1, "g", T + 60400, 60, item=1); activity._sweep(t + 60)
out["by_late"] = [r["key_name"] for r in rows("SELECT key_name FROM plays WHERE device_id = 'g'")]
# a page that says it plays what this account may not see
t = watch(2, "h", T + 70000, 60, item=3); t = watch(2, "h", t + 2, 60, channel=5); activity._sweep(t + 60)
out["forbidden"] = len(rows("SELECT 1 FROM plays WHERE user_id = 2"))
t = watch(2, "h", T + 71000, 60, item=1); activity._sweep(t + 60)
out["allowed"] = len(rows("SELECT 1 FROM plays WHERE user_id = 2"))
# a page that counts for itself is believed, within reason: three quarters of a minute, then a claim of an hour
for n, ran in enumerate((0, 15000, 30000, 45000, 3645000)):
    activity._DO["beat"](T + 80000 + n * 15, user_id=1, device_id="i", name="I", item_id=1, state="playing", position=n * 15, duration=6000, logs=activity.clean_logs([{"play": "r", "ran_ms": ran}]))
activity._sweep(T + 81000)
out["ran"] = round(rows("SELECT watched_s FROM plays WHERE device_id = 'i'")[0]["watched_s"])
# LENTA in two tabs of one browser: a film in one, a library in the other
for n in range(31):
    activity._DO["beat"](T + 90000 + n * 2, user_id=1, device_id="j", name="J", item_id=1, state="playing", position=n * 2, duration=6000, logs=activity.clean_logs([{"play": "t", "ran_ms": n * 2000}]))
    activity._DO["beat"](T + 90001 + n * 2, user_id=1, device_id="j", name="J")
activity._DO["beat"](T + 90062, user_id=1, device_id="j", name="J", logs=activity.clean_logs([{"play": "t", "ran_ms": 61000, "over": True}]))
r = rows("SELECT id, watched_s, is_open FROM plays WHERE device_id = 'j'")
out["tabs"] = [len(r), round(r[0]["watched_s"]), r[0]["is_open"], len(rows("SELECT 1 FROM play_events WHERE play_id = ?", r[0]["id"]))]
# a record of two tracks, and an audiobook to its end
with db.db() as c:
    c.execute("INSERT INTO items(id,library_id,kind,key,title) VALUES(20,1,'album','al','Kind of Blue'),(23,1,'book','bk','Dune')")
    c.execute("INSERT INTO items(id,library_id,kind,parent_id,key,title) VALUES(21,1,'track',20,'t1','So What'),(22,1,'track',20,'t2','Blue in Green')")
for n in range(9):
    activity._DO["listen"](T + 95000 + n * 15, user_id=1, device="PC", item_id=21 if n < 5 else 22, state="playing", position=n, duration=300)
activity._sweep(T + 95300)
for n in range(5):
    activity._DO["listen"](T + 96000 + n * 10, user_id=1, device="PC", item_id=23, state="playing", position=5950 + n * 10, duration=6000)
activity._sweep(T + 96300)
out["heard"] = [[r["kind"], r["title"], round(r["watched_s"]), r["completed"]] for r in rows("SELECT * FROM plays WHERE kind IN ('music','book') ORDER BY id")]
out["clean"] = activity.clean_logs([{"play": "x" * 99, "mode": "<b>", "failed": "a" * 99, "start_ms": -5, "stalls": 1e99, "events": [[0, "picture", "1"], [0, "<script>", "x"], "junk"]}, 5])
out["models"] = [activity.model_of(a) for a in ("Mozilla/5.0 (SMART-TV; LINUX; Tizen 3.0) AppleWebKit/538.1 Version/3.0 TV Safari/538.1", "Mozilla/5.0 (SMART-TV; LINUX; Tizen 7.0) Chrome/94", "Mozilla/5.0 (Linux; Android 16; SM-S928B Build/X; wv) AppleWebKit/537.36 Chrome/149 Mobile Safari/537.36 LENTA-Android/1.2.0", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/156.0.0.0 Safari/537.36", "")]
out["kinds"] = [activity.kind_of(p) for p in ("/api/items/4711/playable", "/api/players/a1b2c3d4e5f6a7b8/command", "/api/livetv/guide/search")]
# marks that were wrong are taken off once; what he opened, or searched for just before, stays his
if hasattr(activity, "_not_his"):
    with db.db() as c:
        c.execute("DELETE FROM plays"); c.execute("DELETE FROM activity_log")
        for i, at in ((1, T), (2, T + 5000), (3, T + 9000)):
            c.execute("INSERT INTO plays(id,user_id,kind,title,started_at,ended_at,watched_s,key_id,key_name,is_open) VALUES(?,1,'movie','x',?,?,60,7,'Jarvis',0)", (i, at, at + 60))
            c.execute("INSERT INTO play_events(play_id,at,what,detail) VALUES(?,?,'open','Jarvis')", (i, at))
        c.execute("INSERT INTO activity_log(at,user_id,key_id,key_name,what) VALUES(?,1,7,'Jarvis','open'),(?,1,7,'Jarvis','find'),(?,1,7,'Jarvis','volume')", (T - 5, T + 4950, T + 8995))
    activity._not_his()
    out["put_right"] = [[r["key_name"], r["detail"]] for r in rows("SELECT p.key_name, e.detail FROM plays p JOIN play_events e ON e.play_id = p.id ORDER BY p.id")]
print("RESULT" + json.dumps(out))
'''


def counting():
    print("\n1. the counting")
    data = tempfile.mkdtemp(prefix="lenta-clock-")
    r = subprocess.run([sys.executable, "-c", CLOCK], env={**os.environ, "LENTA_DATA_DIR": data, "PYTHONPATH": str(shelf.ROOT / "server"), "TZ": "UTC"}, capture_output=True, text=True)
    line = next((x for x in r.stdout.splitlines() if x.startswith("RESULT")), None)
    if not line:
        print(r.stderr[-1500:])
    o = json.loads(line[6:]) if line else {}
    pause = o.get("pause") or [0] * 7
    check(f"an hour watched with ten minutes of pause is an hour, and ten minutes of pause ({pause[:2]})", abs(pause[0] - 3600) < 15 and abs(pause[1] - 600) < 15)
    check(f"it ended where and when the picture stopped ({pause[2:4]}, {pause[6]})", pause[2] == 0 and abs(pause[3] - 3600) < 5 and pause[6] is True)
    check(f"called by its file, for the day it is gone ({pause[4]})", pause[4] == "Heat (file)")
    slots = o.get("slots") or {}
    check(f"counted in the half hours it was watched in, none in the pause ({slots})", abs(sum(slots.values()) - 3600) < 20 and abs(slots.get("1800", 0) - 1200) < 10 and abs(slots.get("3600", 0) - 1200) < 20 and len(slots) == 3)
    check("the last minutes of a film finish it", o.get("finished") == 1)
    check("six seconds is not something watched", o.get("flipped") == 0)
    check(f"a picture that never came is written down ({o.get('never')})", o.get("never") == ["gave_up"])
    check(f"and so is a channel that was refused, with the reason ({o.get('refused')})", o.get("refused") == ["seats_full"])
    check(f"a channel is called by what most of it was ({o.get('channel')})", (o.get("channel") or [0] * 5)[:3] == ["channel", "Nova", "Boxing"] and abs(o["channel"][3] - 2400) < 10 and not o["channel"][4])
    check(f"with both programmes in it ({o.get('programmes')})", o.get("programmes") == ["News", "Boxing"])
    check(f"a server that restarts in the middle: one play, nothing counted twice ({o.get('restart')})", (o.get("restart") or [0])[0] == 1 and abs(o["restart"][1] - 600) < 10 and o["restart"][2:] == [3, 1200])
    check("the same film an hour later is another time", o.get("later") == 2)
    check(f"what Jarvis opened is his; what was chosen after it is not ({o.get('by')})", o.get("by") == ["Jarvis", None])
    check("something started long after he asked is not his either", o.get("by_late") == [None])
    check("what an account may not see does not come into its history", o.get("forbidden") == 0 and o.get("allowed") == 1)
    check(f"a page that counts its own running time is believed, within reason ({o.get('ran')})", 60 <= (o.get("ran") or 0) <= 80)
    check(f"a second tab does not end the film in the first ({o.get('tabs')})", (o.get("tabs") or [])[:3] == [1, 61, 0] and o["tabs"][3] == 2)
    check(f"music and audiobooks too: a record is one thing, a book has an end ({o.get('heard')})", o.get("heard") == [["music", "Kind of Blue", 120, 0], ["book", "Dune", 40, 1]])
    c = o.get("clean") or [{}]
    check(f"wrong marks are taken off, right ones stay ({o.get('put_right')})", o.get("put_right") == [["Jarvis", "Jarvis"], ["Jarvis", "Jarvis"], [None, ""]])
    check("a page's own notes are held to what they may be", len(c) == 1 and len(c[0].get("play", "")) == 24 and c[0].get("mode") is None and len(c[0].get("failed", "")) == 40 and c[0].get("events") == [[0.0, "picture", "1"]])
    check(f"devices by what a person calls them ({o.get('models')})", o.get("models") == ["Samsung TV 2017", "Samsung TV 2023", "Android app, SM-S928B", "Chrome on Windows", ""])
    check(f"requests are counted by what is asked, not about what ({o.get('kinds')})", o.get("kinds") == ["/api/items/…/playable", "/api/players/…/command", "/api/livetv/guide/search"])


# ------------------------------------------------------------------------------------------------ 2 and 3. who may see what, and Jarvis
def beat(who, device, name, **k):
    return who("POST", "/api/players/beat", {"device_id": device, "device_kind": "pc", "device_name": name, **k})


def with_key(s, key, method="GET"):
    def ask(path, body=None):
        req = urllib.request.Request(s.base + path, method="POST" if body is not None else method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"authorization": f"Bearer {key}", "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                ask.status = r.status
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            ask.status = e.code
            return {}
    ask.status = 0
    return ask


def who_and_jarvis(s):
    print("\n2. who may see what")
    adm, guest = s.admin, s.guest
    now = time.time()
    s.sql("INSERT INTO libraries(id,name,kind,paths,created_at) VALUES(9,'Live TV','livetv','[]',?)", (now,))
    s.sql("INSERT INTO tv_sources(id,name,kind,enabled,config,created_at) VALUES(1,'NetTV','m3u',1,?,?)", (json.dumps({"url": "http://192.0.2.2/m/AA:BB:CC:DD:EE:FF"}), now))
    s.sql("INSERT INTO tv_channels(id,source_id,uid,name,number) VALUES(1,1,'c1','Max Sport 1 HD',1)")
    s.sql("INSERT INTO tv_programmes(source_id,uid,event_id,start,stop,title,updated_at) VALUES(1,'c1',1,?,?,'Boxing night',0)", (now - 100, now + 7200))
    (Path(shelf.DATA) / "rocky.mkv").write_bytes(b"x")                  # it is asked whether the file is there before it is opened
    s.sql("UPDATE files SET path = ? WHERE item_id = (SELECT id FROM items WHERE title = 'Rocky')", (str(Path(shelf.DATA) / "rocky.mkv"),))
    ids = {t: i for i, t in s.sql("SELECT id, title FROM items WHERE kind = 'movie'")}
    for n in range(7):
        beat(adm, "admin-device-1", "Living room TV", state="playing", channel_id=1, log=[{"play": "a", "mode": "transcode", "start_ms": 2100}] if not n else [])
        beat(guest, "guest-device-1", "Tablet", state="playing", item_id=ids["Paddington"], position_s=100 + n * 2, duration_s=6000, log=[{"play": "g", "mode": "direct", "start_ms": 900}] if not n else [])
        time.sleep(2)
    o = adm("GET", "/api/admin/activity/overview?range=day&tz=Europe/Sofia")
    o = o if isinstance(o, dict) else {}
    live = {p["user_id"]: p for p in o.get("live", [])}
    check(f"the administrator sees what is on now, his own included ({[(p['title'], p['device']) for p in live.values()]})", len(live) == 2 and live[1]["title"] == "Max Sport 1 HD" and live[2]["title"] == "Paddington")
    check("with the programme, the way it is sent and how quickly it came", bool(live) and (live[1]["programme"] or {}).get("title") == "Boxing night" and live[1]["mode"] == "transcode" and live[2]["start_ms"] == 900)
    tiles = {t["id"]: t for t in o.get("tiles", [])}
    check(f"a tile for each user with what they watched ({ {k: t['watched_s'] for k, t in tiles.items()} })", len(tiles) == 2 and all(9 <= t["watched_s"] <= 16 for t in tiles.values()))
    text = json.dumps(o)
    check("no address of a provider in it", "192.0.2.2" not in text and "AA:BB" not in text)
    paths = ["overview", "users/1", "history", "quality", "live", "export.csv", "keys/1", "plays/1"]
    codes = []
    for p in paths:
        guest("GET", f"/api/admin/activity/{p}")
        codes.append(guest.status)
    check(f"nobody but the administrator can open any of it ({codes})", set(codes) == {403})
    anon = s.client()
    anon("GET", "/api/activity/me")
    check("and nobody at all without signing in", anon.status == 401)
    me = guest("GET", "/api/activity/me?range=day")
    me = me if isinstance(me, dict) else {}
    check("everybody sees their own", (me.get("user") or {}).get("name") == "guest" and [p["title"] for p in me.get("latest", [])] == ["Paddington"])
    check("and nobody else's: not a name, not a title", "admin" not in json.dumps({**me, "user": None}).replace('"admin":', "") and "Max Sport" not in json.dumps(me) and len(me.get("users", [])) == 1)
    mine = {p["user_id"]: p["id"] for p in (adm("GET", "/api/admin/activity/history?range=day") or {}).get("plays", [])} if adm.status or True else {}
    got = []
    for uid in (2, 1):
        guest("GET", f"/api/activity/me/plays/{mine.get(uid, 0)}")
        got.append(guest.status)
    check(f"one's own sitting opens, another's is not there ({got})", got == [200, 404])
    h = guest("GET", "/api/activity/me/history?range=day&user=1")
    check("asking for another user's history gives one's own", isinstance(h, dict) and {p["user_id"] for p in h.get("plays", [])} == {2})
    for q in ("/api/activity/summary", "/api/activity/history", "/api/activity/now", "/api/activity/assistants"):
        guest("GET", q)
        if guest.status != 403:
            break
    check("the answers made for an assistant are not a way round it", guest.status == 403)
    x = s.client()
    for name, pw in (("admin", "wrong"), ("hunter2-typed-in-the-wrong-box", "x")):
        x("POST", "/api/auth/login", {"username": name, "password": pw})
    time.sleep(1)
    try:
        log = s.sql("SELECT what, ok, detail, device FROM activity_log WHERE what = 'signin' AND ok = 0")
    except sqlite3.OperationalError:
        log = []
    check(f"a wrong password is written down for the account it was tried on; a name nobody has is not kept ({log})", len(log) == 1 and "hunter2" not in json.dumps(log))

    # 1.38.0 broke on a film converted at its original quality, while it played: every way of playing, on every page that shows what is on
    s.sql("INSERT INTO libraries(id,name,kind,paths,created_at) VALUES(10,'Music','music','[]',0),(11,'Books','audiobooks','[]',0)")
    s.sql("INSERT INTO items(id,library_id,kind,key,title,added_at,updated_at) VALUES(900,10,'album','al','Kind of Blue',0,0),(902,11,'book','bk','Dune',0,0)")
    s.sql("INSERT INTO items(id,library_id,kind,parent_id,key,title,added_at,updated_at) VALUES(901,10,'track',900,'t1','So What',0,0)")
    broke, heard = [], set()
    ways = [(ids["Heat"] if "Heat" in ids else ids["Die Hard"], m, q) for m in ("direct", "remux", "transcode", None) for q in ("original", "1080p", "720p", "480p", "", "nonsense")]
    for n, (item, m, q) in enumerate(ways + [(901, "listen", ""), (902, "listen", "")]):
        if m == "listen":
            adm("POST", "/api/progress", {"item_id": item, "position": 10, "duration": 3000, "state": "playing", "device": "PC"})
        else:
            beat(adm, "admin-device-2", "PC", state="playing", item_id=item, position_s=50, duration_s=6000, log=[{"play": f"w{n}", "mode": m, "quality": q}])
        time.sleep(.15)
        for p in ("admin/activity/live", "admin/activity/overview", "admin/activity/users/1", "activity/me", "activity/me/live", "activity/now"):
            adm("GET", f"/api/{p}")
            if adm.status != 200:
                broke.append((m, q, p, adm.status))
        on = adm("GET", "/api/admin/activity/live")
        heard |= {p["title"] for p in (on.get("live", []) if isinstance(on, dict) else [])}
    check(f"every page opens while something plays, whichever way it is sent ({broke[:3]}{'…' if len(broke) > 3 else ''})", not broke)
    check("music and an audiobook are on now too", {"Kind of Blue", "Dune"} <= heard)
    beat(adm, "admin-device-2", "PC", log=[{"play": f"w{len(ways) - 1}", "over": True}])
    s.sql("DELETE FROM libraries WHERE id IN (10, 11)")

    print("\n3. for Jarvis")
    full = adm("POST", "/api/admin/assistant-keys", {"name": "Jarvis", "scopes": ["watch", "activity"], "user_id": 1})
    old = adm("POST", "/api/admin/assistant-keys", {"name": "Old", "scopes": ["watch", "titles", "library"], "user_id": 1})
    theirs = adm("POST", "/api/admin/assistant-keys", {"name": "Guests", "scopes": ["watch", "activity"], "user_id": 2})
    get = lambda k: (k or {}).get("key", "lk_none") if isinstance(k, dict) else "lk_none"                       # noqa: E731
    FULL.append(get(full))
    jarvis, other, guests = with_key(s, get(full)), with_key(s, get(old)), with_key(s, get(theirs))
    check("a key can be given the right to everybody's activity", (full or {}).get("scopes") == ["watch", "activity"])
    codes = []
    for ask in (other, guests):
        for p in ("summary", "history", "now", "assistants"):
            ask(f"/api/activity/{p}")
            codes.append(ask.status)
    check(f"a key without it, or on an account that is not the administrator's, reads nothing ({codes})", set(codes) == {403})
    codes = []
    for p in ("/api/admin/activity/overview", "/api/activity/me", "/api/activity/me/history"):
        jarvis(p)
        codes.append(jarvis.status)
    jarvis("/api/admin/activity/teach", {"user_id": 1, "words": "x"})
    codes.append(jarvis.status)
    check(f"and with it, only those four: no page of the administrator, nothing that changes anything ({codes})", set(codes) == {403})
    jarvis("/api/find?q=paddington&kind=film")
    jarvis("/api/find?q=" + urllib.request.quote("ел класико") + "&kind=film")
    jarvis("/api/players/admin-device-1/command", {"action": "open", "item_id": ids["Rocky"]})
    cmd = next(iter(beat(adm, "admin-device-1", "Living room TV", state="playing", channel_id=1).get("commands", [])), {})
    beat(adm, "admin-device-1", "Living room TV", state="playing", item_id=ids["Rocky"], position_s=1, duration_s=6000, done=[{"id": cmd.get("id", ""), "ok": True}])
    for n in range(7):
        beat(adm, "admin-device-1", "Living room TV", state="playing", item_id=ids["Rocky"], position_s=3 + n * 2, duration_s=6000)
        time.sleep(2)
    try:
        import jsonschema
        contract = jarvis("/api/contract")
        got = {}
        for e in [e for e in contract.get("endpoints", []) if e.get("scope") == "activity"]:
            for q in ("?range=day", "?range=all"):
                a = jarvis(e["path"] + q)
                try:
                    jsonschema.validate(a, {"$defs": contract["$defs"], **e["response"]})
                    got[e["id"]] = True
                except jsonschema.ValidationError as ex:
                    got[e["id"]] = f"{list(ex.absolute_path)}: {ex.message[:120]}"
                    break
        check(f"every answer is what the contract says ({got})", len(got) == 4 and set(got.values()) == {True})
    except ImportError:
        print("     (jsonschema is not here: the contract is checked in test_assistant.py)")
    a = jarvis("/api/activity/summary?range=day")
    people = {p["user"]: p for p in a.get("users", [])}
    check(f"he knows everybody's hours ({ {k: p['watched_s'] for k, p in people.items()} })", set(people) == {"admin", "guest"} and all(p["watched_s"] > 8 for p in people.values()))
    check("and what each watched most", bool(people) and people["guest"]["titles"][0]["title"] == "Paddington" and people["admin"]["channels"][0]["title"] == "Max Sport 1 HD")
    one = jarvis("/api/activity/summary?range=day&user=GUEST")
    check("one user, by the name he hears", [p["user"] for p in one.get("users", [])] == ["guest"])
    jarvis("/api/activity/summary?user=nobody")
    check("a user there is not is said to be none", jarvis.status == 404)
    h = jarvis("/api/activity/history?range=all&q=paddington&limit=1").get("plays", [])
    check("when did we last watch Paddington", len(h) == 1 and h[0]["user"] == "guest" and h[0]["device"] == "Tablet")
    n = jarvis("/api/activity/now").get("now", [])
    check(f"who is watching now ({[(p['user'], p['title']) for p in n]})", ("admin", "Rocky") in [(p["user"], p["title"]) for p in n])
    check("and that this one was him", any(p["title"] == "Rocky" and p["started_by"] == "Jarvis" for p in n))
    u = {k["name"]: k for k in jarvis("/api/activity/assistants?range=day").get("assistants", [])}
    j = u.get("Jarvis", {})
    check(f"his own usage: what he did, what worked ({j.get('done')}, {j.get('worked')}, {j.get('actions')})", j.get("self") is True and j.get("done") == 3 and j.get("worked") == 2 and j.get("plays_started") == 1)
    check(f"what he was asked for that LENTA has not got ({j.get('not_found')})", [x["words"] for x in j.get("not_found", [])] == ["ел класико"] and j["not_found"][0]["reason"] == "nothing")
    check("how much he asks, and how much was refused him", j.get("requests", 0) > 8 and j.get("refused", 0) >= 4 and u.get("Old", {}).get("self") is False)
    t = adm("POST", "/api/admin/activity/teach", {"user_id": 1, "words": "Ел Класико!", "item_id": ids["Rocky II"]})
    f = jarvis("/api/find?q=" + urllib.request.quote("ел класико") + "&kind=film")
    check(f"taught what is meant, he finds it ({f.get('item_id')}, {f.get('matches')})", isinstance(t, dict) and t.get("taught") is True and f.get("item_id") == ids["Rocky II"] and f.get("matches") == 1 and f.get("ambiguous") is False)
    adm("POST", "/api/admin/activity/teach", {"user_id": 1, "words": "спортният", "channel_id": 1})
    f = jarvis("/api/find?q=" + urllib.request.quote("спортният") + "&kind=channel")
    check("a channel too", f.get("channel_id") == 1 and f.get("matches") == 1)
    adm("POST", "/api/admin/activity/teach", {"user_id": 1, "words": "ел класико"})
    check("and forgotten again", jarvis("/api/find?q=" + urllib.request.quote("ел класико") + "&kind=film").get("matches") == 0)
    r = jarvis("/api/players/admin-device-1/command", {"action": "open", "page": "#/settings/activity?user=guest&range=7"})
    cmd = next(iter(beat(adm, "admin-device-1", "Living room TV", state="idle").get("commands", [])), {})
    check(f"he can put the page on a screen ({cmd.get('page')})", bool(r) and cmd.get("page") == "#/settings/activity?user=2&range=7")
    other("/api/players/admin-device-1/command", {"action": "open", "page": "#/settings/activity"})
    check("a key without the right cannot", other.status in (400, 403) and "activity" not in ((other("/api/capabilities").get("features") or {}).get("web_links") or {}))
    f = jarvis("/api/capabilities").get("features") or {}
    check("capabilities say so", (f.get("activity") or {}).get("version") == 1 and "activity" in (f.get("web_links") or {}))
    req = urllib.request.Request(s.base + "/api/activity/now", headers={"authorization": f"Bearer {get(full)}"})
    try:
        names = json.dumps(json.loads(urllib.request.urlopen(req).read()))
    except urllib.error.HTTPError:
        names = ""
    check("a key without titles gets no title of TMDB's: only what the file is called", '"title"' in names)
    csv = adm("GET", "/api/admin/activity/export.csv?range=day")
    csv = csv.decode("utf-8-sig") if isinstance(csv, bytes) else ""
    check("everything can be taken away as a table", "Paddington" in csv and "Max Sport 1 HD" in csv and csv.startswith("User,Title"))
    before = s.sql("SELECT COUNT(*) FROM plays WHERE user_id = 2")[0][0] if j else 0
    adm("DELETE", "/api/admin/activity/users/2")
    after = s.sql("SELECT (SELECT COUNT(*) FROM plays WHERE user_id = 2), (SELECT COUNT(*) FROM plays WHERE user_id = 1)")[0] if j else (1, 0)
    check(f"one user's history can be deleted, and only that one's ({before} → {after})", before > 0 and after[0] == 0 and after[1] > 0)


# ------------------------------------------------------------------------------------------------ 4. in a browser
async def pages(s):
    print("\n4. the pages")
    from playwright.async_api import async_playwright
    clip = Path(shelf.DATA) / "clip.webm"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=40", "-f", "lavfi", "-i", "sine=d=40", "-c:v", "libvpx-vp9", "-b:v", "200k", "-cpu-used", "8", "-deadline", "realtime", "-c:a", "libopus", str(clip)], check=True)
    film = s.sql("SELECT id FROM items WHERE title = 'Die Hard'")[0][0]
    s.sql("UPDATE files SET path = ?, size = ?, duration = 40, container = 'webm', video_codec = 'vp9', width = 320, height = 180, bitrate = 300000, audio = ? WHERE item_id = ?",
          (str(clip), clip.stat().st_size, json.dumps([{"index": 1, "codec": "opus", "language": "en", "channels": 1}]), film))
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])

        async def page(user, w=1500, h=950, q=""):
            c = await b.new_context(viewport={"width": w, "height": h}, timezone_id="Europe/Sofia")
            pg = await c.new_page()
            pg.wrong = []
            pg.on("pageerror", lambda e: pg.wrong.append(str(e)))
            await pg.goto(s.base + "/" + q)
            await pg.evaluate("""async (u) => { await fetch('/api/auth/login', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ username: u, password: 'secret123' }) }); localStorage.setItem('lenta.deviceName', 'Test PC'); }""", user)
            await pg.reload()
            await pg.wait_for_timeout(1200)
            return pg

        async def go(pg, h, want, ms=8000):
            await pg.evaluate("h => { location.hash = h; }", h)
            try:
                await pg.wait_for_selector(want, timeout=ms)
                return True
            except Exception:
                return False
        pg = await page("admin")
        await pg.evaluate("h => { location.hash = h; }", f"#/play/{film}")
        try:
            await pg.wait_for_function("document.querySelector('#pv') && document.querySelector('#pv').currentTime > 6", timeout=20000)
        except Exception:
            pass
        await pg.keyboard.press("Space")
        await pg.wait_for_timeout(5000)
        await pg.keyboard.press("Space")
        await pg.wait_for_timeout(7000)
        if os.environ.get("DBG"): print(await pg.evaluate("[document.querySelector('#pv').currentTime, document.querySelector('#pv').paused, location.hash]"), s.sql("SELECT * FROM plays ORDER BY id DESC LIMIT 2"))
        live = s.admin("GET", "/api/admin/activity/live")
        live = [p for p in live.get("live", []) if p["kind"] == "film"] if isinstance(live, dict) else []        # the audiobook from before is let go of in a moment
        check(f"a film played on a real page is on now ({[(p['title'], p['device'], p['state'], p['mode']) for p in live]})", len(live) == 1 and live[0]["title"] == "Die Hard" and live[0]["device"] == "Test PC" and live[0]["mode"] == "direct")
        check(f"with the time until its picture came ({live[0]['start_ms'] if live else None} ms)", bool(live) and 0 < (live[0]["start_ms"] or 0) < 15000)
        await pg.evaluate("history.back()")
        await pg.wait_for_timeout(6000)
        h = s.admin("GET", "/api/admin/activity/history?range=day&q=die+hard")
        h = h.get("plays", []) if isinstance(h, dict) else []
        one = s.admin("GET", f"/api/admin/activity/plays/{h[0]['id'] if h else 0}")
        what = [e["what"] for e in one.get("events", [])] if isinstance(one, dict) else []
        check(f"afterwards: the picture, the pause, and that it went on ({what})", [w for w in what if w in ("open", "picture", "pause", "resume", "end")] == ["open", "picture", "pause", "resume", "end"])
        check(f"watched without the pause ({h[0]['watched_s'] if h else None} s, paused {h[0]['paused_s'] if h else None} s)", bool(h) and 9 <= h[0]["watched_s"] <= 19 and 2 <= h[0]["paused_s"] <= 8 and h[0]["how"] == "stopped")
        check(f"and a pause is not a stop of the picture ({h[0]['stalls'] if h else None})", bool(h) and h[0]["stalls"] == 0)

        # 1.38.0 put the first film after every reload down to Jarvis, in a tab he had once opened: his mark stays in the address
        async def starts(how):
            await how()
            try:
                await pg.wait_for_function("document.querySelector('#pv') && document.querySelector('#pv').currentTime > 0.5", timeout=15000)
            except Exception:
                pass
            await pg.wait_for_timeout(2600)
            now = s.admin("GET", "/api/admin/activity/live")
            by = [p["key"] for p in now.get("live", []) if p["title"] == "Die Hard"] if isinstance(now, dict) else ["?"]
            await pg.evaluate("history.back()")
            await pg.wait_for_timeout(1500)
            s.sql("UPDATE plays SET ended_at = ended_at - 1000 WHERE is_open = 0")            # each its own time, not the last one going on
            return by

        async def by_hand():
            await pg.evaluate("h => { location.hash = h; }", f"#/play/{film}")

        async def home():
            await pg.evaluate("location.hash = '#/'")
            await pg.wait_for_timeout(800)
        await home()
        his = await starts(lambda: pg.goto(f"{s.base}/?jarvis=111#/play/{film}"))
        check(f"a film he opens by its address is his ({his})", his == ["Jarvis"])
        await home()
        await pg.reload()
        await pg.wait_for_timeout(1200)
        mine = await starts(by_hand)
        check(f"the page loaded again, a film chosen by hand is not ({mine})", mine == [None])
        await pg.goto(f"{s.base}/?jarvis=222#/")
        await pg.wait_for_timeout(1200)
        mine = await starts(by_hand)
        check(f"nor one chosen by hand in a page he opened for something else ({mine})", mine == [None])
        await pg.goto(s.base + "/")
        await pg.wait_for_timeout(1000)

        good = await go(pg, "#/settings/activity", ".ax-ut")
        nav = await pg.evaluate("[...document.querySelectorAll('.sset-item')].map(a => a.textContent.trim())")
        check("the administrator has Activity in Settings, under Server", good and "Activity" in nav and "My activity" not in nav)
        seen = await pg.evaluate("[document.querySelectorAll('a.ax-ut').length, document.querySelectorAll('[data-chart] svg').length, document.documentElement.scrollWidth - innerWidth]")
        check(f"a tile for each user and each key, and the charts drawn ({seen})", seen[0] == 5 and seen[1] >= 3 and seen[2] <= 0)
        if good:
            await pg.click("a.ax-ut >> nth=0")
        try:
            await pg.wait_for_selector(".ax-uh h2", timeout=6000)
            name = await pg.inner_text(".ax-uh h2")
        except Exception:
            name = None
        check(f"a tile opens that user ({name})", name == "admin")
        good = await go(pg, "#/settings/activity?tab=history&range=day", "#ax-list tr[data-play]")
        if good:
            await pg.click("#ax-list tr[data-play] >> nth=0")
            await pg.wait_for_timeout(800)
        side = await pg.evaluate("[...document.querySelectorAll('#ax-one, .modal')].map(e => e.textContent).join()")
        check("a line in the history shows how it went, minute by minute", good and "Minute by minute" in side and "The picture came after" in side)
        await pg.keyboard.press("Escape")
        if good:
            await pg.fill("#ax-q", "rocky")
            await pg.keyboard.press("Enter")
            await pg.wait_for_timeout(1500)
        rows = await pg.evaluate("[...document.querySelectorAll('#ax-list tr[data-play]')].map(r => r.textContent)")
        check(f"a title can be looked for ({len(rows)})", len(rows) == 1 and "Rocky" in rows[0] and "q=rocky" in pg.url)
        for tab, want in (("quality", "Device by device"), ("assistant", "Asked for and not found")):
            await go(pg, f"#/settings/activity?tab={tab}", ".ax-k")
            text = await pg.evaluate("document.querySelector('#sset-body').textContent")
            check(f"{tab}: {want}", want in text)
        await go(pg, "#/settings/assistants", "button")
        await pg.wait_for_timeout(600)
        check("the right has words of its own where keys are made", "Everybody's activity" in await pg.evaluate("document.querySelector('#sset-body').textContent"))
        check(f"no errors on any of them ({pg.wrong[:2]})", not pg.wrong)

        g = await page("guest")
        good = await go(g, "#/settings/my-activity", ".ax-k")
        nav = await g.evaluate("[...document.querySelectorAll('.sset-item')].map(a => a.textContent.trim())")
        text = await g.evaluate("document.querySelector('#sset-body')?.textContent || ''")
        check("everybody else has My activity, and it says who can see it", good and "My activity" in nav and "Activity" not in nav and "Only you and the administrator can see it" in text)
        await g.evaluate("location.hash = '#/settings/activity'")
        await g.wait_for_timeout(1500)
        check("the administrator's page does not open for them", "#/settings/activity" not in g.url and not await g.evaluate("!!document.querySelector('a.ax-ut')"))

        for label, w, hh, q in (("a phone", 412, 915, ""), ("the 2017 television", 1920, 1080, "?tv=1&legacy=1"), ("a 2019–2022 television", 1920, 1080, "?tv=1&legacy=2")):
            t = await page("admin", w, hh, q)
            good = await go(t, "#/settings/activity", ".ax-ut", 15000)
            await t.wait_for_timeout(500)
            seen = await t.evaluate("[document.querySelectorAll('a.ax-ut').length, document.querySelectorAll('[data-chart] svg').length, document.documentElement.scrollWidth - innerWidth]")
            check(f"{label}: tiles and charts, nothing wider than the screen ({seen}, {t.wrong[:1]})", good and seen[0] == 5 and seen[1] >= 3 and seen[2] <= 0 and not t.wrong)
        css = (shelf.ROOT / "web/css/activity.css")
        css = css.read_text() if css.exists() else ""
        import re
        plain = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        check("laid out without grid or gap, which the 2017 television has not got", bool(plain) and "grid" not in plain and not re.search(r"(?<![a-z-])gap\s*:", plain))

        # who is here, and one page that says one thing (Vlad, 28 Dec 2026: "all tiles must refresh at the same time equally")
        await home()
        gu = await page("guest")
        await pg.set_viewport_size({"width": 1900, "height": 700})
        await go(pg, "#/settings/activity", ".ax-ut")
        tiles = """() => Object.fromEntries([...document.querySelectorAll('.ax-ut')].map((t) => [t.querySelector('.nm .ell').textContent, [t.querySelector('.mut').textContent.trim(), t.querySelector('.mut i') ? getComputedStyle(t.querySelector('.mut i')).backgroundColor : '', t.querySelector('.ax-fact').textContent.trim()]]))"""
        async def until(js, ms=9000):
            try:
                await pg.wait_for_function(js, timeout=ms)
                return True
            except Exception:
                return False
        now = await pg.evaluate(tiles)
        check(f"somebody with LENTA open who watches nothing is online ({now.get('guest')})", now.get("guest", [""])[0].startswith("Online · ") and now["guest"][1] != "rgb(235, 98, 99)")
        await pg.evaluate("() => { document.querySelector('.ax-ut').mark = 1; document.querySelector('#ax-live').mark = 1; window.scrollTo(0, 300); window.stood = scrollY; }")
        await gu.evaluate("h => { location.hash = h; }", f"#/play/{film}")
        both = """() => { const l = document.querySelector('#ax-live').textContent, t = [...document.querySelectorAll('.ax-ut')].find((x) => x.querySelector('.nm .ell').textContent === 'guest'); return [l.includes('guest'), t.textContent.includes('Watching now'), t.querySelector('.ax-fact').textContent.includes('Die Hard')]; }"""
        await pg.evaluate("f => { window.seen = []; const g = eval(f); new MutationObserver(() => setTimeout(() => window.seen.push(g().join()), 0)).observe(document.querySelector('.ax'), { subtree: true, childList: true, characterData: true, attributes: true }); 0; }", both)
        await until(f"({both})().every(Boolean)", 16000)
        now, seen = await pg.evaluate(both), await pg.evaluate("[...new Set(window.seen)]")
        check(f"he starts a film: the box at the top and his tile say so together, without the page being opened again ({now}, {seen})", all(now) and all(x in ("false,false,false", "true,true,true") for x in seen))
        check("only what changed was touched: the page stays where it was read", await pg.evaluate("document.querySelector('.ax-ut').mark === 1 && document.querySelector('#ax-live').mark === 1 && scrollY === window.stood && scrollY > 0"))
        now = with_key(s, FULL[0])("/api/activity/now") if FULL else {}
        now = {u["user"]: u for u in now.get("users", [])} if isinstance(now, dict) else {}
        check(f"Jarvis is told as well ({now.get('guest')})", bool(now.get("guest", {}).get("online")) and now["guest"]["devices"] != [])

        # the history as well, with the line that is open beside it; and a way back
        none = await pg.evaluate("!document.querySelector('.ax-back')")
        uid = s.sql("SELECT id FROM users WHERE username = 'guest'")[0][0]
        await go(pg, f"#/settings/activity?user={uid}", ".ax-uh")
        await go(pg, f"#/settings/activity?user={uid}&tab=history&range=day", "#ax-list tr[data-play]")
        await pg.click("#ax-list tr[data-play]")
        await until("document.querySelector('#ax-one h3')")
        await pg.evaluate("document.querySelector('#ax-one h3').mark = 1")
        await gu.evaluate("document.querySelector('#pv').pause()")
        both = await until("document.querySelector('tr[data-play].on') && document.querySelector('#ax-one h3').mark === 1 && document.querySelector('#ax-one').textContent.includes('Paused')", 16000)
        check("the history and the line open beside it go on too", both)
        await go(pg, f"#/settings/activity?user={uid}&tab=history&range=7", "#ax-list tr[data-play]")
        way = []
        for _ in range(2):
            await pg.click(".ax-back a")
            await pg.wait_for_timeout(1500)
            way.append(await pg.evaluate("location.hash.split('activity')[1]"))
        check(f"Back: from the history to the user, from there to the overview, which has none ({way})", none and way == [f"?user={uid}", ""] and await pg.evaluate("!document.querySelector('.ax-back')"))

        # Vlad, 28 Dec 2026: "if I sign out from one browser - it signs me out form all my browsers"
        g2 = await page("guest")
        me = "async () => (await fetch('/api/home')).status"
        await gu.evaluate("location.hash = '#/'")
        await gu.wait_for_timeout(700)
        copy = [c["value"] for c in await gu.context.cookies() if "lenta" in c["name"]][0]
        dev = await gu.evaluate("localStorage.getItem('lenta.device') || ''")
        await gu.evaluate("async (d) => { await fetch('/api/auth/logout', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ device_id: d }) }); }", dev)
        req = urllib.request.Request(s.base + "/api/home", headers={"authorization": f"Bearer {copy}"})
        try:
            code = urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            code = e.code
        a, c = await gu.evaluate(me), await g2.evaluate(me)
        check(f"signed out in one browser, still signed in in the other ({a}, {c}); a copy of the session that ended is refused ({code})", (a, c, code) == (401, 200, 401))
        check("nothing went wrong on those pages", not gu.wrong and not g2.wrong and not pg.wrong)
        for c in list(b.contexts):                     # his phone and televisions from before as well
            if c != pg.context:
                await c.close()
        s.sql("UPDATE activity_devices SET last_seen = last_seen - 7200")
        gone = await until("""[...document.querySelectorAll('.ax-ut')].some((t) => t.textContent.includes('guest') && t.textContent.includes('Offline · last here'))""", 110000)
        now = await pg.evaluate(tiles)
        check(f"LENTA closed: offline, with a red point, and when he was last here ({now.get('guest')})", gone and now["guest"][1] == "rgb(235, 98, 99)")
        await b.close()


counting()
s = shelf.Server()
try:
    who_and_jarvis(s)
    asyncio.run(pages(s))
finally:
    s.stop()
print(f"\n{ok} ok, {bad} failed")
sys.exit(1 if bad else 0)
