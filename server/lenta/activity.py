"""What every account and every assistant key does, written down as it happens (1.38.0).

Asked for by Vlad on 27 Dec 2026: "keep history and monitoring for the activities of each user", his own included and
Jarvis's too, kept forever. Until now LENTA kept one line per title — where it was left — so nothing could say how long
anybody watched anything, and Live TV left no trace at all.

One thread writes; everything else only hands it a note. So a page never waits for the history, and a history that
cannot be written (the data folder is a network share) never stops a film. Nothing here leaves the server: it is read
by the pages in api_activity.py, by nobody's assistant key.

What a play is: one title or channel, on one device, for one account. It is measured by the check-ins every page already
sends (players.py, every 2 seconds while something is on), so what counts is the time the picture moved: not pauses, not
waiting. The page adds what only it can know: how long the picture took to come, where it stood still, what was pressed.
"""
from __future__ import annotations

import logging
import queue
import re
import threading
import time

from fastapi import HTTPException

from . import auth
from .db import db, jloads

log = logging.getLogger("lenta.activity")

SILENT = 8               # a page that plays checks in every 2 seconds
GONE = 45                # a device silent for this long has stopped watching
JOIN = 300               # the same thing on the same device again within this: the same play goes on
FLUSH = 30               # a play that is on is written down this often
MIN_WATCHED = 10         # flipped past in less than this is not something watched
MIN_WAIT = 15            # but a picture waited for this long that never came is something to know
ASKED = 120              # an assistant's "open" counts for what starts on that device within this
MAX_EVENTS = 300         # per play
GAP = 90                 # a check-in later than this says nothing about the time between

SLOT = 1800

SCHEMA = """
CREATE TABLE IF NOT EXISTS plays (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL,              -- movie | episode | book | music | channel
    item_id    INTEGER,                    -- not a reference: the history outlives the file
    item_key   TEXT,                       -- an item's number can be given again, its key cannot
    show_id    INTEGER,
    channel_id INTEGER,
    title      TEXT NOT NULL,              -- by its file name or the channel's own name, for when it is gone
    sub        TEXT NOT NULL DEFAULT '',   -- S2 · E5, or the programme that was on
    device_id  TEXT NOT NULL DEFAULT '',
    device     TEXT NOT NULL DEFAULT '',
    started_at REAL NOT NULL,
    ended_at   REAL NOT NULL,              -- when the picture last moved
    watched_s  REAL NOT NULL DEFAULT 0,
    paused_s   REAL NOT NULL DEFAULT 0,
    from_s     REAL,
    to_s       REAL,
    duration_s REAL,
    completed  INTEGER NOT NULL DEFAULT 0,
    mode       TEXT,                       -- direct | remux | transcode
    quality    TEXT,
    why        TEXT,                       -- why it was sent that way, in the server's words
    start_ms   INTEGER,                    -- from pressing play to the picture
    stalls     INTEGER NOT NULL DEFAULT 0,
    stall_ms   INTEGER NOT NULL DEFAULT 0,
    failed     TEXT,                       -- why it did not start
    key_id     INTEGER,                    -- the assistant that opened it
    key_name   TEXT,
    page       TEXT,                       -- the page's own number for it: what it counts, it counts from its own beginning
    is_open    INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS plays_user ON plays(user_id, started_at);
CREATE INDEX IF NOT EXISTS plays_time ON plays(started_at);
CREATE TABLE IF NOT EXISTS play_slots (       -- when exactly it was watched, by the half hour: a film paused overnight was not watched at 3
    play_id INTEGER NOT NULL REFERENCES plays(id) ON DELETE CASCADE,
    slot    INTEGER NOT NULL,              -- the time divided by SLOT
    s       REAL NOT NULL,
    PRIMARY KEY (play_id, slot)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS play_slots_time ON play_slots(slot);
CREATE TABLE IF NOT EXISTS play_events (
    play_id INTEGER NOT NULL REFERENCES plays(id) ON DELETE CASCADE,
    at      REAL NOT NULL,
    what    TEXT NOT NULL,
    detail  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS play_events_play ON play_events(play_id, at);
CREATE TABLE IF NOT EXISTS activity_log (     -- what was done that is not watching: signing in, and what an assistant asked for
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    at         REAL NOT NULL,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key_id     INTEGER,
    key_name   TEXT,
    what       TEXT NOT NULL,
    ok         INTEGER NOT NULL DEFAULT 1,
    reason     TEXT,
    device     TEXT NOT NULL DEFAULT '',
    item_id    INTEGER,
    channel_id INTEGER,
    detail     TEXT NOT NULL DEFAULT '',
    ms         INTEGER
);
CREATE INDEX IF NOT EXISTS activity_log_time ON activity_log(at);
CREATE TABLE IF NOT EXISTS activity_devices (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device_id  TEXT NOT NULL,
    name       TEXT NOT NULL DEFAULT '',
    kind       TEXT NOT NULL DEFAULT 'pc',
    model      TEXT NOT NULL DEFAULT '',
    first_seen REAL NOT NULL,
    last_seen  REAL NOT NULL,
    PRIMARY KEY (user_id, device_id)
);
CREATE TABLE IF NOT EXISTS key_days (         -- every request of an assistant key, counted by day and kind
    key_id  INTEGER NOT NULL,
    day     TEXT NOT NULL,
    path    TEXT NOT NULL,
    n       INTEGER NOT NULL DEFAULT 0,
    refused INTEGER NOT NULL DEFAULT 0,
    ms      REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (key_id, day, path)
);
CREATE TABLE IF NOT EXISTS taught (           -- "when he says this, he means that"
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    said       TEXT NOT NULL,
    item_id    INTEGER,
    item_key   TEXT,
    channel_id INTEGER,
    at         REAL NOT NULL,
    PRIMARY KEY (user_id, said)
);
"""

_q: "queue.Queue[tuple]" = queue.Queue(maxsize=20000)
_open: dict[tuple[int, str, str], dict] = {}     # (account, device, the page's own number for it) → the play that is on; the writing thread's own
_asked: dict[tuple[int, str], dict] = {}
_counts: dict[tuple[int, str, str], list] = {}
_devices: dict[tuple[int, str], float] = {}
_shut: dict[tuple[int, str], int] = {}           # the play somebody closed last on a device: what is opened after it is opened anew
_here: dict[tuple[int, str], tuple[float, str]] = {}      # (account, device) → when its page last checked in, and its name
_keys_here: dict[int, float] = {}
_flushed = 0.0


def prepare() -> None:
    """At start-up: the tables, and an end to whatever was on when the server stopped."""
    with db() as con:
        con.executescript(SCHEMA)
        con.execute("DELETE FROM plays WHERE is_open = 1 AND watched_s < ? AND failed IS NULL", (MIN_WATCHED,))
        con.execute("UPDATE plays SET is_open = 0 WHERE is_open = 1")
        if not con.execute("SELECT 1 FROM settings WHERE key = 'activity_since'").fetchone():
            con.execute("INSERT INTO settings(key, value) VALUES('activity_since', ?)", (str(time.time()),))


def _not_his() -> None:
    """Once: 1.38.0 and 1.38.1 said "Started by Jarvis" of whatever was opened first after a page was loaded again in a tab he had once
    opened. What he really opened has something of his just before it: the command, or his search for it."""
    with db() as con:
        if con.execute("SELECT 1 FROM settings WHERE key = 'activity_not_his'").fetchone():
            return
        wrong = [r["id"] for r in con.execute("SELECT p.id FROM plays p WHERE p.key_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM activity_log l WHERE l.key_id = p.key_id "
                                              "AND l.what IN ('open', 'next', 'previous', 'find') AND l.at BETWEEN p.started_at - 180 AND p.started_at + 15)")]
        for i in wrong:
            con.execute("UPDATE plays SET key_id = NULL, key_name = NULL WHERE id = ?", (i,))
            con.execute("UPDATE play_events SET detail = '' WHERE play_id = ? AND what = 'open'", (i,))
        con.execute("INSERT INTO settings(key, value) VALUES('activity_not_his', '1')")
    if wrong:
        log.info("history: %d plays were not the assistant's after all", len(wrong))


def start() -> None:
    prepare()
    try:
        _not_his()
    except Exception as ex:
        log.warning("history: old marks not looked at: %s", ex)
    threading.Thread(target=_run, name="lenta-activity", daemon=True).start()


def tell(job: str, /, **note) -> None:
    """Hand the writing thread a note. Never waits and never fails: a full desk loses the note, not the film."""
    try:
        _q.put_nowait((job, time.time(), note))
    except queue.Full:
        pass


def settle(wait: float = 1.5) -> None:
    """Everything said until now is written down, for a page that is about to read it."""
    done = threading.Event()
    try:
        _q.put_nowait(("settle", time.time(), {"done": done}))
    except queue.Full:
        return
    done.wait(wait)


def _run() -> None:
    while True:
        try:
            what, at, note = _q.get(timeout=5)
        except queue.Empty:
            what, at, note = "tick", time.time(), {}
        try:
            _DO[what](at, **note)
            _sweep(time.time())
        except Exception as ex:                       # a share that is away, an account that was just deleted
            log.warning("history: %s not written: %s", what, ex)
        finally:
            if what == "settle":
                note["done"].set()


# ---------------------------------------------------------------- who and what
TIZEN = {"3.0": "2017", "4.0": "2018", "5.0": "2019", "5.5": "2020", "6.0": "2021", "6.5": "2022", "7.0": "2023", "8.0": "2024",
         "9.0": "2025", "10.0": "2026"}


def model_of(agent: str) -> str:
    """"Samsung TV 2017", "Android app, SM-S928B", "Chrome on Windows": what a person would call it."""
    a = (agent or "")[:600]
    m = re.search(r"Tizen[ /](\d+\.\d+)", a)
    if m:
        return f"Samsung TV {TIZEN[m.group(1)]}" if m.group(1) in TIZEN else "Samsung TV"
    if "LENTA-Android/" in a:
        m = re.search(r"Android [\d.]+; ([^;)]+?)(?: Build/[^;)]*)?[;)]", a)
        return f"Android app, {m.group(1).strip()}" if m and m.group(1).strip().lower() not in ("wv", "k") else "Android app"
    name = next((n for k, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari"))
                 if k in a), "")
    where = next((n for k, n in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("Mac OS X", "Mac"),
                                 ("Linux", "Linux")) if k in a), "")
    return " on ".join(x for x in (name, where) if x)


def _file_name(extra: str | None) -> str:
    return str((jloads(extra, {}) or {}).get("parsed_title") or "")


def _thing(con, item_id: int | None, channel_id: int | None) -> dict | None:
    if channel_id:
        r = con.execute("SELECT id, name FROM tv_channels WHERE id = ?", (channel_id,)).fetchone()
        return {"kind": "channel", "channel_id": channel_id, "item_id": None, "item_key": None, "show_id": None, "title": r["name"], "sub": ""} if r else None
    r = con.execute("SELECT i.id, i.kind, i.key, i.title, i.extra, i.index_number, i.parent_id, p.parent_index AS season, p.parent_id AS show_id, "
                    "s.title AS show_title, s.extra AS show_extra FROM items i LEFT JOIN items p ON p.id = i.parent_id "
                    "LEFT JOIN items s ON s.id = p.parent_id WHERE i.id = ?", (item_id,)).fetchone()
    if not r:
        return None
    if r["kind"] == "episode":
        return {"kind": "episode", "channel_id": None, "item_id": r["id"], "item_key": r["key"], "show_id": r["show_id"],
                "title": _file_name(r["show_extra"]) or r["show_title"] or r["title"], "sub": f"S{r['season'] or 0} · E{r['index_number'] or 0}"}
    if r["kind"] == "track":                     # a record is one thing listened to, not twelve
        a = con.execute("SELECT id, key, title FROM items WHERE id = ?", (r["parent_id"],)).fetchone()
        return {"kind": "music", "channel_id": None, "item_id": a["id"] if a else r["id"], "item_key": a["key"] if a else r["key"], "show_id": None,
                "title": (a or r)["title"], "sub": ""}
    if r["kind"] not in ("movie", "book"):
        return None
    return {"kind": r["kind"], "channel_id": None, "item_id": r["id"], "item_key": r["key"], "show_id": None, "title": _file_name(r["extra"]) or r["title"], "sub": ""}


def finished(kind: str, at: float, duration: float) -> bool:
    """The same rule as the watched mark (api_playback.report_progress)."""
    if not duration or kind == "channel" or kind == "music":
        return False
    if kind == "book":
        return at / duration >= 0.97 and duration - at < 60
    return at / duration >= 0.92 or (duration > 1200 and duration - at < 120)


# ---------------------------------------------------------------- a play, from the check-ins
def _beat(at: float, user_id: int, device_id: str, name: str = "", kind: str = "pc", agent: str = "", item_id: int | None = None,
          channel_id: int | None = None, state: str = "idle", position: float = 0, duration: float = 0, logs: list | None = None) -> None:
    _here[(user_id, device_id)] = (at, name)
    _device(at, (user_id, device_id), name, kind, agent)
    mine = next((e for e in logs or [] if not e.get("over")), None) or {}
    over = {e["play"]: e for e in logs or [] if e.get("over") and e.get("play")}
    target, key, o = (item_id, channel_id), (user_id, device_id, mine.get("play") or ""), None
    # A computer with LENTA in two tabs is one device with two pages: the one that shows a library must not end the film
    # in the other. A page says when what it played is over; one that went without a word is silent, and that ends it too.
    for k in [k for k in _open if k[:2] == key[:2]]:
        was = _open[k]
        if was["play"] in over and was["play"]:
            _page(was, over[was["play"]], at)
            _close(k, at)
            _shut[key[:2]] = was["id"]
        elif was["target"] == target and (not was["play"] or was["play"] == key[2] or not key[2]):
            key, o = k, was
        elif was["target"] == target or not was["play"] or at - was["seen"] > SILENT:
            _close(k, at)
    if not (item_id or channel_id):
        return
    if not o:
        o = _begin(at, key, name, item_id, channel_id, mine, position)
        if not o:
            return
    gap = at - o["seen"]
    if "ran_ms" not in mine and 0 < gap <= GAP and "playing" in (state, o["state"]):        # an older page: by the check-ins alone
        _moved(o, at, gap if o["state"] == state else gap / 2)
    if 0 < gap <= GAP and state == "paused" == o["state"]:
        o["paused_s"] += gap
    if state == "playing":
        o["ended_at"] = at
    o["name"] = name or o["name"]
    if channel_id is None and position:
        if o["from_s"] is None:
            o["from_s"] = position
        o["to_s"] = position
        o["duration_s"] = duration or o["duration_s"]
        if finished(o["kind"], position, duration or 0):
            o["completed"] = 1
    _page(o, mine, at)
    changed = state != o["state"]
    o["state"], o["seen"] = state, at
    if changed or at - o["written"] >= FLUSH:
        _write(o, at)


def _moved(o: dict, at: float, s: float) -> None:
    o["watched_s"] += s
    slot = int(at // SLOT)
    o["slots"][slot] = o["slots"].get(slot, 0) + s


def _page(o: dict, e: dict, at: float) -> None:
    """What the page itself noticed: how it started, how it went, how long it ran, what was pressed."""
    if not e:
        return
    if "ran_ms" in e:
        ran = (e["ran_ms"] - (o["ran"] if o["ran"] is not None else e["ran_ms"])) / 1000
        if ran > 0:
            _moved(o, at, min(ran, max(0.0, at - o["seen"]) + 15))
            o["ended_at"] = at
        o["ran"] = e["ran_ms"]
    if e.get("play"):
        o["play"] = e["play"]
    for k in ("mode", "quality", "why"):
        if e.get(k):
            o[k] = e[k]
    if e.get("start_ms") and o["start_ms"] is None:
        o["start_ms"] = e["start_ms"]
    for k in ("stalls", "stall_ms"):             # counted by the page since it was opened; more than one page can make one play
        o[k] = o["before"][k] + int(e.get(k) or 0)
    o["failed"] = e.get("failed") or None
    for ago, what, detail in e.get("events") or []:
        _event(o, at - ago, what, detail)


def _event(o: dict, at: float, what: str, detail: str = "") -> None:
    if o["events_n"] < MAX_EVENTS:
        o["events_n"] += 1
        o["events"].append((at, what, detail))


def _may(con, user_id: int, item_id: int | None) -> bool:
    """A page can say any number it likes. What an account may not see does not come into its history by its title."""
    u = con.execute("SELECT id, username, is_admin, all_libraries, color FROM users WHERE id = ?", (user_id,)).fetchone()
    if not u:
        return False
    if item_id is None:
        try:
            auth.live_tv_viewer(dict(u))
            return True
        except HTTPException:
            return False
    allowed = auth.allowed_libraries(dict(u))
    r = con.execute("SELECT library_id FROM items WHERE id = ?", (item_id,)).fetchone()
    return bool(r) and (allowed is None or r["library_id"] in allowed)


def _begin(at, key, name, item_id, channel_id, mine, position) -> dict | None:
    user_id, device_id = key[:2]
    with db() as con:
        t = _thing(con, item_id, channel_id)
        if not t or not _may(con, user_id, None if channel_id else item_id):
            return None
        o = {**t, "target": (item_id, channel_id), "user_id": user_id, "device_id": device_id, "name": name, "started_at": at, "ended_at": at, "watched_s": 0.0,
             "paused_s": 0.0, "from_s": None, "to_s": None, "duration_s": None, "completed": 0, "mode": None, "quality": None, "why": None, "start_ms": None,
             "stalls": 0, "stall_ms": 0, "failed": None, "key_id": None, "key_name": None, "play": None, "state": "", "seen": at, "written": at, "events": [],
             "events_n": 0, "before": {"stalls": 0, "stall_ms": 0}, "programmes": {}, "looked": 0.0, "slots": {}, "ran": 0}
        _started_by(o, at, mine)
        # The next track of a record, a page loaded again, "Try again": the same thing going on.
        r = con.execute("SELECT * FROM plays WHERE user_id = ? AND device_id = ? AND is_open = 0 ORDER BY id DESC LIMIT 1", (user_id, device_id)).fetchone()
        if r and at - r["ended_at"] <= JOIN and not r["completed"] and (r["kind"], r["item_id"], r["channel_id"]) == (t["kind"], t["item_id"], t["channel_id"]) \
                and not (r["key_id"] and not o["key_id"] and _shut.get(key[:2]) == r["id"]):       # he opened it, somebody closed it and opened it again
            o.update({k: r[k] for k in ("id", "started_at", "ended_at", "watched_s", "paused_s", "from_s", "to_s", "duration_s", "start_ms", "sub")})
            if not mine.get("play") or r["page"] != mine["play"]:
                o["before"] = {"stalls": r["stalls"], "stall_ms": r["stall_ms"]}
            else:
                o["ran"] = None                   # what it ran before is counted; how much of it is not known: from here on
            o["events_n"] = con.execute("SELECT COUNT(*) AS n FROM play_events WHERE play_id = ?", (r["id"],)).fetchone()["n"]
            if r["key_id"] and not o["key_id"]:
                o["key_id"], o["key_name"] = r["key_id"], r["key_name"]
            con.execute("UPDATE plays SET is_open = 1 WHERE id = ?", (r["id"],))
            if t["kind"] != "music":
                _event(o, at, "back")
        else:
            o["id"] = con.execute("INSERT INTO plays(user_id, kind, item_id, item_key, show_id, channel_id, title, sub, device_id, device, started_at, ended_at, key_id, key_name) "
                                  "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (user_id, t["kind"], t["item_id"], t["item_key"], t["show_id"], t["channel_id"], t["title"], t["sub"],
                                                                           device_id, name, at, at, o["key_id"], o["key_name"])).lastrowid
            _event(o, at, "open", o["key_name"] or "")
    _open[key] = o
    return o


def _started_by(o: dict, at: float, mine: dict) -> None:
    a = _asked.get((o["user_id"], o["device_id"]))
    if a and at - a["at"] <= ASKED and (a["target"] == o["target"] or (a["target"] is None and at - a["at"] <= 30)):
        o["key_id"], o["key_name"] = a["key_id"], a["key_name"]
        _asked.pop((o["user_id"], o["device_id"]), None)
    elif mine.get("via") == "jarvis":            # opened by its address, with ?jarvis= in it
        with db() as con:
            r = con.execute("SELECT id, name FROM assistant_keys WHERE user_id = ? ORDER BY last_used DESC LIMIT 1", (o["user_id"],)).fetchone()
        if r:
            o["key_id"], o["key_name"] = r["id"], r["name"]


def _programme(con, o: dict, at: float) -> None:
    """What was on the channel, from the guide. A play is called by what most of it was."""
    now = con.execute("SELECT p.title, p.start, p.stop FROM tv_programmes p JOIN tv_channels c ON c.source_id = p.source_id AND c.uid = p.uid "
                      "WHERE c.id = ? AND p.start <= ? AND p.stop > ? LIMIT 1", (o["channel_id"], at, at)).fetchone()
    title = now["title"] if now else ""
    seen = o["programmes"]
    if title and title not in seen:
        _event(o, max(o["started_at"], now["start"]), "programme", title)
    if title:
        seen[title] = seen.get(title, 0) + max(1.0, o["watched_s"] - o["looked"])
        o["sub"] = max(seen, key=seen.get)
    o["looked"] = o["watched_s"]


def _write(o: dict, at: float, is_open: int = 1) -> None:
    with db() as con:
        if o["kind"] == "channel":
            _programme(con, o, at)
        failed = o["failed"] if o["watched_s"] < MIN_WATCHED else None
        con.execute("UPDATE plays SET sub=?, device=?, started_at=?, ended_at=?, watched_s=?, paused_s=?, from_s=?, to_s=?, duration_s=?, completed=?, mode=?, quality=?, why=?, "
                    "start_ms=?, stalls=?, stall_ms=?, failed=?, key_id=?, key_name=?, page=?, is_open=? WHERE id=?",
                    (o["sub"], o["name"], o["started_at"], o["ended_at"], round(o["watched_s"], 1), round(o["paused_s"], 1), o["from_s"], o["to_s"], o["duration_s"], o["completed"],
                     o["mode"], o["quality"], o["why"], o["start_ms"], o["stalls"], o["stall_ms"], failed, o["key_id"], o["key_name"], o["play"], is_open, o["id"]))
        if o["events"]:
            con.executemany("INSERT INTO play_events(play_id, at, what, detail) VALUES(?,?,?,?)", [(o["id"], *e) for e in o["events"]])
            o["events"] = []
        if o["slots"]:
            con.executemany("INSERT INTO play_slots(play_id, slot, s) VALUES(?,?,?) ON CONFLICT(play_id, slot) DO UPDATE SET s = s + excluded.s",
                            [(o["id"], k, round(v, 1)) for k, v in o["slots"].items()])
            o["slots"] = {}
    o["written"] = at


def _close(key: tuple[int, str, str], at: float) -> None:
    o = _open.pop(key, None)
    if not o:
        return
    if o["watched_s"] < MIN_WATCHED:
        waited = o["seen"] - o["started_at"]
        if not o["failed"] and waited >= MIN_WAIT and o["start_ms"] is None and o["state"] != "paused":
            o["failed"] = "gave_up"
        if not o["failed"]:
            with db() as con:
                con.execute("DELETE FROM plays WHERE id = ?", (o["id"],))
            return
    _event(o, max(o["ended_at"], o["seen"] if o["failed"] else 0), "end", "finished" if o["completed"] else "")
    _write(o, at, 0)


def _sweep(now: float) -> None:
    global _flushed
    for key in [k for k, o in _open.items() if now - o["seen"] > GONE]:
        _close(key, now)
    for k in [k for k, a in _asked.items() if now - a["at"] > ASKED]:
        del _asked[k]
    if _counts and now - _flushed > FLUSH:
        _flush_counts(now)


def _device(at: float, key: tuple[int, str], name: str, kind: str, agent: str) -> None:
    if at - _devices.get(key, 0) < 300:
        return
    with db() as con:
        con.execute("INSERT INTO activity_devices(user_id, device_id, name, kind, model, first_seen, last_seen) VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id, device_id) DO UPDATE "
                    "SET name = excluded.name, kind = excluded.kind, model = CASE WHEN excluded.model = '' THEN model ELSE excluded.model END, last_seen = excluded.last_seen",
                    (key[0], key[1], name, kind, model_of(agent), at, at))
    _devices[key] = at


def _listen(at: float, user_id: int, device: str, item_id: int, state: str, position: float, duration: float) -> None:
    """Music and audiobooks have no check-ins; they say where they are every ten seconds or so."""
    key = (user_id, f"listen:{device}", "")
    if state == "stopped":
        o = _open.get(key)
        if o and o["kind"] == "book" and finished("book", position, duration):
            o["completed"] = 1
        return                                    # the next track, or nothing: the sweep ends it
    o = _open.get(key)
    if o and o["target"][0] != item_id:          # another track of the same record goes on with it
        with db() as con:
            t = _thing(con, item_id, None)
        if t and t["kind"] == "music" and t["item_id"] == o["item_id"]:
            o["target"] = (item_id, None)
        else:
            _close(key, at)
            o = None
    if not o:
        o = _begin(at, key, device, item_id, None, {}, position)
        if not o or o["kind"] not in ("music", "book"):
            _open.pop(key, None)
            return
    gap = at - o["seen"]
    if state == "playing" and o["state"] == "playing" and 0 < gap <= GAP:
        _moved(o, at, gap)
        o["ended_at"] = at
    if o["kind"] == "book":
        o["from_s"] = position if o["from_s"] is None else o["from_s"]
        o["to_s"], o["duration_s"] = position, duration
        o["completed"] = o["completed"] or int(finished("book", position, duration))
    o["state"], o["seen"] = state, at
    if at - o["written"] >= FLUSH:
        _write(o, at)


# ---------------------------------------------------------------- what is not watching
def _did(at: float, user_id: int, what: str, ok: bool = True, reason: str | None = None, device: str = "", item_id: int | None = None,
         channel_id: int | None = None, detail: str = "", ms: int | None = None, key: dict | None = None, when: float | None = None) -> None:
    with db() as con:
        con.execute("INSERT INTO activity_log(at, user_id, key_id, key_name, what, ok, reason, device, item_id, channel_id, detail, ms) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (when or at, user_id, (key or {}).get("id"), (key or {}).get("name"), what, int(ok), reason, device, item_id, channel_id, (detail or "")[:200], ms))


def kind_of(path: str) -> str:
    """/api/items/4711/playable → /api/items/…/playable: what was asked, not about what."""
    parts = path[:200].split("/")
    return "/".join("…" if re.fullmatch(r"\d+|(?=.*\d)[A-Za-z0-9_.-]{8,}|[A-Za-z0-9_-]{16,}", x) else x for x in parts)


def _asks(at: float, user_id: int, device_id: str, target: tuple | None, key: dict) -> None:
    _asked[(user_id, device_id)] = {"at": at, "target": target, "key_id": key["id"], "key_name": key["name"]}


def _request(at: float, key_id: int, path: str, refused: bool, ms: float) -> None:
    _keys_here[key_id] = at
    c = _counts.setdefault((key_id, time.strftime("%Y-%m-%d", time.localtime(at)), path), [0, 0, 0.0])
    c[0] += 1
    c[1] += int(refused)
    c[2] += ms


def _flush_counts(now: float) -> None:
    global _flushed
    with db() as con:
        con.executemany("INSERT INTO key_days(key_id, day, path, n, refused, ms) VALUES(?,?,?,?,?,?) ON CONFLICT(key_id, day, path) DO UPDATE SET "
                        "n = n + excluded.n, refused = refused + excluded.refused, ms = ms + excluded.ms", [(*k, *v) for k, v in _counts.items()])
    _counts.clear()
    _flushed = now


def _settle(at: float, done) -> None:
    for o in list(_open.values()):
        _write(o, at)
    if _counts:
        _flush_counts(at)


def _bye(at: float, user_id: int, device_id: str) -> None:
    """Signed out: not here any more, without waiting for the silence to be long enough."""
    _here.pop((user_id, device_id), None)
    for k in [k for k in _open if k[:2] == (user_id, device_id)]:
        _close(k, at)


def _forget(at: float, user_id: int) -> None:
    """An account's history, deleted because the administrator said so."""
    for k in [k for k in _open if k[0] == user_id]:
        del _open[k]
    with db() as con:
        for t in ("plays", "activity_log"):
            con.execute(f"DELETE FROM {t} WHERE user_id = ?", (user_id,))


_DO = {"beat": _beat, "listen": _listen, "did": _did, "asks": _asks, "request": _request, "settle": _settle, "forget": _forget, "bye": _bye, "tick": lambda at: None}


def meant(user: dict, words: str, what: str) -> int | None:
    """What this account was taught to mean by these words: an item or a channel ("Teach", Settings › Activity)."""
    if not words:
        return None
    with db() as con:
        r = con.execute("SELECT t.item_id, t.channel_id FROM taught t LEFT JOIN items i ON i.id = t.item_id WHERE t.user_id = ? AND t.said = ? "
                        "AND (t.item_id IS NULL OR i.key = t.item_key)", (user["id"], words)).fetchone()
    return r[what] if r else None


ONLINE = 90              # an open page checks in every 5 seconds; a browser lets a hidden tab do so once a minute


def online(con) -> dict[int, dict]:
    """Who has LENTA open: account → on which devices, and when it was last seen on any."""
    now, out = time.time(), {}
    for r in con.execute("SELECT user_id, MAX(last_seen) AS t FROM activity_devices GROUP BY user_id"):
        out[r["user_id"]] = {"online": False, "devices": [], "seen": r["t"]}
    for (uid, _), (at, name) in sorted(list(_here.items()), key=lambda x: -x[1][0]):
        u = out.setdefault(uid, {"online": False, "devices": [], "seen": at})
        u["seen"] = max(u["seen"] or 0, at)
        if now - at <= ONLINE:
            u["online"] = True
            if name not in u["devices"]:
                u["devices"].append(name)
    return out


def key_online(key_id: int) -> bool:
    """An assistant has no page. It is here while it asks, or listens for what happens (events.py)."""
    from . import events
    return key_id in events.listening() or time.time() - _keys_here.get(key_id, 0) <= ONLINE


def on_now() -> list[dict]:
    """What is on this second, by play: its state and place, which the table only learns every half minute."""
    return [{"id": o["id"], "state": o["state"], "position_s": o["to_s"], "duration_s": o["duration_s"], "seen": o["seen"], "watched_s": o["watched_s"]}
            for o in list(_open.values()) if "id" in o]


# ---------------------------------------------------------------- what a page may say about a play
WHAT = {"picture", "pause", "resume", "wait", "intro", "subtitles", "audio", "quality", "jump", "failed"}


def clean_logs(logs) -> list[dict]:
    """The page's own notes, held to what they may be: words we know, short text, numbers in reason."""
    out = []
    for e in (logs or [])[:4]:
        if not isinstance(e, dict):
            continue
        num = lambda v, top: min(top, max(0, int(v))) if isinstance(v, (int, float)) and v == v else 0        # noqa: E731
        text = lambda v, n: " ".join(str(v).split())[:n] if isinstance(v, (str, int)) else ""                  # noqa: E731
        ev = []
        for x in (e.get("events") or [])[:60] if isinstance(e.get("events"), list) else []:
            if isinstance(x, list) and len(x) == 3 and x[1] in WHAT:
                ev.append((num(x[0], 86400000) / 1000, x[1], text(x[2], 80)))
        mode = e.get("mode")
        out.append({"play": text(e.get("play"), 24), "over": bool(e.get("over")), "via": "jarvis" if e.get("via") == "jarvis" else "",
                    **({"ran_ms": num(e["ran_ms"], 86400000 * 7)} if "ran_ms" in e else {}), "start_ms": num(e.get("start_ms"), 600000) or None, "stalls": num(e.get("stalls"), 10000), "stall_ms": num(e.get("stall_ms"), 86400000),
                    "mode": mode if mode in ("direct", "remux", "transcode") else None, "quality": text(e.get("quality"), 12), "why": text(e.get("why"), 160),
                    "failed": text(e.get("failed"), 40), "events": ev})
    return out
