"""Settings › Activity: who watched what, where, when and how well it went (1.38.0). activity.py writes it down.

Three readers, one set of sums:
  - the administrator sees everybody (/api/admin/activity/…);
  - everybody sees their own, and only their own (/api/activity/me…);
  - an assistant key with the `activity` right, on an administrator's account, sees everybody and itself, as short plain
    answers made for speaking (/api/activity/summary, history, now, assistants). Off until the administrator ticks it.
Titles for a key are the file's own name or the channel's, unless it may have titles (`titles`): what LENTA keeps from
TMDB goes only where Vlad said it may. "Worth knowing" is counted by rules; nothing here is sent anywhere.
"""
from __future__ import annotations

import bisect
import csv
import io
import statistics
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import activity, auth, images
from .db import db, get_setting, jloads

router = APIRouter(prefix="/api/activity")
admin = APIRouter(prefix="/api/admin/activity", dependencies=[Depends(auth.admin_user)])

RANGES = {"day": 1, "7": 7, "30": 30, "365": 365, "all": 0}
GROUP = {"movie": "film", "episode": "series", "channel": "live", "music": "music", "book": "book"}
KINDS = ("film", "series", "live", "music", "book")
LEFT = 0.25              # stopped in the first quarter: left, not paused


# ---------------------------------------------------------------- time
class Span:
    """A range of days in the reader's own time zone, and how to cut it up."""

    def __init__(self, range_: str = "30", tz: str = "", start: str = "", end: str = ""):
        try:
            self.zone = ZoneInfo(tz) if tz else None
        except Exception:                                      # an old television's idea of a zone: the server's own, then
            self.zone = None
        self.now = time.time()
        today = self.day(self.now)
        try:
            first = date.fromisoformat(start) if start else None
            last = date.fromisoformat(end) if end else today
        except ValueError:
            raise HTTPException(400, "from and to are dates: 2026-12-27")
        if range_ not in RANGES:
            raise HTTPException(400, f"range is one of: {', '.join(RANGES)}")
        since = float(get_setting("activity_since") or self.now)
        if first is None:
            first = self.day(since) if range_ == "all" else last - timedelta(days=RANGES[range_] - 1)
        if first > last:
            raise HTTPException(400, "from is after to")
        self.first, self.last, self.since, self.range = first, last, since, range_
        self.a, self.b = self.at(first), self.at(last + timedelta(days=1))
        self.days = (last - first).days + 1
        self.before = self.at(first - timedelta(days=self.days))
        self.before_b = self.before + max(0.0, min(self.now, self.b) - self.a)      # today until now is compared with yesterday until now
        self.counted = max(1, min(self.days, (last - max(first, self.day(since))).days + 1))       # days there was anybody counting

    def day(self, t: float) -> date:
        return datetime.fromtimestamp(t, self.zone).date()

    def when(self, t: float) -> datetime:
        return datetime.fromtimestamp(t, self.zone)

    def at(self, d: date) -> float:
        return datetime(d.year, d.month, d.day, tzinfo=self.zone).timestamp()

    def at_noon(self) -> list[float]:
        """The middle of each day: named by its middle, a day is the same day in summer and in winter time."""
        return [self.at(self.first + timedelta(days=n)) + 43200 for n in range(self.days)]

    def step(self) -> str:
        return "hour" if self.days == 1 else "day" if self.days <= 45 else "week" if self.days <= 400 else "month"

    def buckets(self) -> list[float]:
        step = self.step()
        if step == "hour":
            return [self.a + h * 3600 for h in range(24)]
        out, d = [], self.first
        while d <= self.last:
            out.append(self.at(d))
            if step == "day":
                d += timedelta(days=1)
            elif step == "week":
                d += timedelta(days=7)
            else:
                d = date(d.year + d.month // 12, d.month % 12 + 1, 1)
        return out


def _span(range: str = "30", tz: str = Query("", max_length=60), start: str = Query("", alias="from", max_length=10),
          end: str = Query("", alias="to", max_length=10)) -> Span:
    return Span(range, tz, start, end)


# ---------------------------------------------------------------- the plays, and what they are called
class Book:
    """Everything needed to name what is in the plays: titles, pictures, people, devices."""

    def __init__(self, con, titles: bool = True):
        self.con, self.titles, self.things = con, titles, {}
        self.users = {r["id"]: dict(r) for r in con.execute("SELECT id, username, is_admin, color FROM users ORDER BY id")}
        self.devices = {}
        for r in con.execute("SELECT * FROM activity_devices ORDER BY last_seen"):
            self.devices[r["device_id"]] = dict(r)
        names = defaultdict(set)
        for did, d in self.devices.items():
            names[d["name"]].add(d["model"])
        self.twice = {n for n, m in names.items() if len(m) > 1}         # two different devices called "TV"

    def device(self, device_id: str, name: str = "") -> str:
        d = self.devices.get(device_id)
        name = (d["name"] if d else name) or "Unnamed device"
        return f"{name} ({d['model']})" if d and name in self.twice and d["model"] else name

    def learn(self, ids) -> None:
        ids = [i for i in {i for i in ids if i} if i not in self.things]
        for n in range(0, len(ids), 500):
            part = ids[n:n + 500]
            for r in self.con.execute("SELECT i.id, i.key, i.kind, i.title, i.poster, i.genres, i.year, i.index_number, p.parent_index AS season, s.title AS show, s.poster AS show_poster, "
                                      "s.genres AS show_genres FROM items i LEFT JOIN items p ON p.id = i.parent_id LEFT JOIN items s ON s.id = p.parent_id "
                                      f"WHERE i.id IN ({','.join('?' * len(part))})", part):
                self.things[r["id"]] = dict(r)
        for i in ids:
            self.things.setdefault(i, None)

    def name(self, p) -> dict:
        """The title it has today, if it is still the same thing; otherwise what it was called when it was watched."""
        t = self.things.get(p["item_id"]) if p["item_id"] else None
        if not t or t["key"] != p["item_key"]:
            return {"title": p["title"], "sub": p["sub"], "poster": None, "genres": [], "here": False}
        ep = t["kind"] == "episode"
        return {"title": ((t["show"] if ep else t["title"]) if self.titles else None) or p["title"], "sub": p["sub"], "here": True,
                "poster": images.url(t["show_poster"] if ep else t["poster"], 200), "genres": jloads(t["show_genres"] if ep else t["genres"], []) or [],
                "episode": t["title"] if ep and self.titles else None}

    def play(self, p) -> dict:
        n = self.name(p)
        kind, part = GROUP[p["kind"]], (p["to_s"] or 0) / p["duration_s"] if p["duration_s"] else None
        how = ("on" if p["is_open"] else "failed" if p["failed"] else "watched" if kind in ("live", "music") else "finished" if p["completed"]
               else "left" if part is not None and part < LEFT else "stopped")
        device = self.device(p["device_id"], p["device"])
        return {"id": p["id"], "user_id": p["user_id"], "kind": kind, "item_id": p["item_id"] if n["here"] else None, "show_id": p["show_id"] if n["here"] else None,
                "channel_id": p["channel_id"], "title": n["title"], "sub": n["sub"], "episode": n.get("episode"), "poster": n["poster"], "device": device, "started": p["started_at"],
                "ended": p["ended_at"], "watched_s": round(p["s"] if "s" in p.keys() else p["watched_s"]), "paused_s": round(p["paused_s"]), "part": round(part, 3) if part is not None else None,
                "from_s": p["from_s"], "to_s": p["to_s"], "duration_s": p["duration_s"], "how": how, "mode": p["mode"], "quality": p["quality"], "why": p["why"], "start_ms": p["start_ms"],
                "stalls": p["stalls"], "stall_ms": p["stall_ms"], "failed": p["failed"], "key_id": p["key_id"], "key": p["key_name"]}


def _plays(con, a: float, b: float, user_id: int | None = None) -> list:
    """Every play with something watched between a and b; `s` is how much of it fell in there."""
    who, args = ("AND p.user_id = ?", [user_id]) if user_id else ("", [])
    return con.execute(f"SELECT p.*, SUM(x.s) AS s FROM play_slots x JOIN plays p ON p.id = x.play_id WHERE x.slot >= ? AND x.slot < ? {who} GROUP BY p.id ORDER BY p.started_at",
                       [a / activity.SLOT, b / activity.SLOT, *args]).fetchall()


def _slots(con, a: float, b: float, user_id: int | None = None) -> list:
    who, args = ("AND p.user_id = ?", [user_id]) if user_id else ("", [])
    return con.execute(f"SELECT x.slot * {activity.SLOT} AS t, p.user_id, p.kind, p.device_id, SUM(x.s) AS s FROM play_slots x JOIN plays p ON p.id = x.play_id "
                       f"WHERE x.slot >= ? AND x.slot < ? {who} GROUP BY x.slot, p.user_id, p.kind", [a / activity.SLOT, b / activity.SLOT, *args]).fetchall()


def _slots_sent(con, a: float, b: float) -> list:
    """The half hours in which something was being converted."""
    return con.execute(f"SELECT x.slot * {activity.SLOT} AS t, SUM(x.s) AS s FROM play_slots x JOIN plays p ON p.id = x.play_id WHERE x.slot >= ? AND x.slot < ? AND p.mode = 'transcode' GROUP BY x.slot",
                       [a / activity.SLOT, b / activity.SLOT]).fetchall()


def _total(con, a: float, b: float, user_id: int | None = None) -> dict[int, float]:
    out: dict[int, float] = defaultdict(float)
    for r in _slots(con, a, b, user_id):
        out[r["user_id"]] += r["s"]
    return out


def _chart(span: Span, slots: list, by) -> dict:
    """The bars: how much in each day (or hour, week, month), split by user or by kind."""
    marks = span.buckets()
    rows = [defaultdict(float) for _ in marks]
    for r in slots:
        n = _before(marks, r["t"])
        rows[n][by(r)] += r["s"]
    return {"step": span.step(), "at": marks, "by": [{str(k): round(v) for k, v in row.items()} for row in rows]}


def _before(marks: list[float], t: float) -> int:
    return max(0, bisect.bisect_right(marks, t) - 1)


def _heat(span: Span, slots: list) -> list[list[int]]:
    out = [[0.0] * 24 for _ in range(7)]
    for r in slots:
        d = span.when(r["t"])
        out[d.weekday()][d.hour] += r["s"]
    return [[round(x / 60) for x in row] for row in out]


def _busiest(heat: list[list[int]]) -> int | None:
    hours = [sum(row[h] for row in heat) for h in range(24)]
    return hours.index(max(hours)) if any(hours) else None


def _most(book: Book, plays: list, live: bool, n: int = 10) -> list[dict]:
    """What was watched most: a series is one thing, a record is one thing."""
    got: dict = {}
    for p in plays:
        if (p["kind"] == "channel") != live or p["kind"] == "music":
            continue
        name = book.name(p)
        key = ("c", p["channel_id"]) if live else ("s", name["title"].casefold()) if p["kind"] == "episode" else ("i", p["item_key"])
        g = got.setdefault(key, {"title": name["title"], "kind": GROUP[p["kind"]], "item_id": None, "channel_id": p["channel_id"], "poster": None, "watched_s": 0, "times": 0, "by": defaultdict(float)})
        g["title"], g["poster"] = name["title"], name["poster"] or g["poster"]
        if name["here"]:
            g["item_id"] = p["show_id"] or p["item_id"]
        g["watched_s"] += p["s"]
        g["times"] += 1
        g["by"][p["user_id"]] += p["s"]
    out = sorted(got.values(), key=lambda g: -g["watched_s"])[:n]
    return [{**g, "watched_s": round(g["watched_s"]), "by": {str(k): round(v) for k, v in g["by"].items()}} for g in out]


def _where(book: Book, plays: list) -> list[dict]:
    got: dict = {}
    for p in plays:
        name = book.device(p["device_id"], p["device"])
        g = got.setdefault(name, {"device": name, "watched_s": 0.0, "by": defaultdict(float), "sent": defaultdict(float)})
        g["watched_s"] += p["s"]
        g["by"][p["user_id"]] += p["s"]
        if p["mode"]:
            g["sent"][p["mode"]] += p["s"]
    return [{**g, "watched_s": round(g["watched_s"]), "by": {str(k): round(v) for k, v in g["by"].items()}, "sent": {k: round(v) for k, v in g["sent"].items()}}
            for g in sorted(got.values(), key=lambda g: -g["watched_s"])]


def _kinds(plays: list) -> dict[str, int]:
    out: dict[str, float] = defaultdict(float)
    for p in plays:
        out[GROUP[p["kind"]]] += p["s"]
    return {k: round(out[k]) for k in KINDS if out[k]}


def _peak(plays: list) -> dict | None:
    """The most screens on at once, and when."""
    marks = sorted([(p["started_at"], 1) for p in plays] + [(max(p["ended_at"], p["started_at"] + 1), -1) for p in plays])
    n = best = 0
    at = None
    for t, d in marks:
        n += d
        if n > best:
            best, at = n, t
    return {"screens": best, "at": at} if best else None


def _finishable(plays: list) -> list:
    """Films and episodes, each once: watched in two evenings is one film finished, not one left and one finished."""
    last: dict = {}
    for p in plays:
        if p["kind"] in ("movie", "episode") and not p["is_open"]:
            old = last.get((p["user_id"], p["item_key"], p["item_id"]))
            if not old or not old["completed"] or p["completed"]:
                last[(p["user_id"], p["item_key"], p["item_id"])] = p
    return list(last.values())


def _is_left(p) -> bool:
    return not p["completed"] and bool(p["duration_s"]) and (p["to_s"] or 0) / p["duration_s"] < LEFT


# ---------------------------------------------------------------- what is on
def _live(con, book: Book, user_id: int | None = None) -> list[dict]:
    from . import transcode
    now = {o["id"]: o for o in activity.on_now()}
    if not now:
        return []
    rows = con.execute(f"SELECT * FROM plays WHERE id IN ({','.join('?' * len(now))}) {'AND user_id = ?' if user_id else ''} ORDER BY started_at",
                       [*now, *([user_id] if user_id else [])]).fetchall()
    book.learn([r["item_id"] for r in rows])
    out = []
    for r in rows:
        o, p = now[r["id"]], book.play(r)
        p.update(state=o["state"], to_s=o["position_s"], duration_s=o["duration_s"], watched_s=round(o["watched_s"]), rate=None, programme=None)
        if r["channel_id"]:
            g = con.execute("SELECT p.title, p.start, p.stop FROM tv_programmes p JOIN tv_channels c ON c.source_id = p.source_id AND c.uid = p.uid WHERE c.id = ? AND p.start <= ? AND p.stop > ? LIMIT 1",
                            (r["channel_id"], time.time(), time.time())).fetchone()
            p["programme"] = dict(g) if g else None
        elif r["mode"] == "transcode":                      # "original" has no limit of its own (None): how much it takes is not known
            limit = transcode.QUALITIES.get(r["quality"] or "")
            p["rate"] = limit[1] if limit else None
        else:
            f = con.execute("SELECT MAX(bitrate) AS b FROM files WHERE item_id = ?", (r["item_id"],)).fetchone()
            p["rate"] = f["b"] if f else None
        since = con.execute("SELECT MAX(at) AS at FROM play_events WHERE play_id = ? AND what = 'pause'", (r["id"],)).fetchone() if o["state"] == "paused" else None
        p["paused_since"] = since["at"] if since else None
        out.append(p)
    return out


def _here(con, book: "Book") -> dict:
    """Who has LENTA open now, watching or not. An assistant is here while it asks or listens."""
    on, none = activity.online(con), {"online": False, "devices": [], "seen": None}
    return {"users": {str(uid): on.get(uid, none) for uid in book.users}, "keys": {str(r["id"]): activity.key_online(r["id"]) for r in con.execute("SELECT id FROM assistant_keys")}}


def _server_now() -> dict:
    from . import transcode, tvfind
    try:
        seats = tvfind.seats()
        tv = [{"name": s["name"], "seats": s["seats"], "in_use": s["in_use"]} for s in seats["sources"]]
    except Exception:
        tv = []
    return {"tv": tv, "converting": sum(1 for s in list(transcode.sessions.values()) if s.mode == "transcode")}


# ---------------------------------------------------------------- what happened, in order
def _feed(con, book: Book, user_id: int | None = None, limit: int = 14, a: float = 0) -> list[dict]:
    who, args = (" AND user_id = ?", [user_id]) if user_id else ("", [])
    out = []
    for p in con.execute(f"SELECT * FROM plays WHERE started_at > ?{who} ORDER BY id DESC LIMIT ?", [a, *args, limit]).fetchall():
        book.learn([p["item_id"]])
        n = book.name(p)
        base = {"user_id": p["user_id"], "title": n["title"], "sub": n["sub"], "device": book.device(p["device_id"], p["device"]), "play_id": p["id"]}
        out.append({**base, "at": p["started_at"], "what": "failed" if p["failed"] else "started", "reason": p["failed"], "key": p["key_name"]})
        if p["completed"]:
            out.append({**base, "at": p["ended_at"], "what": "finished", "key": None})
    out += _log(con, book, f"at > ?{who} AND NOT (what = 'open' AND ok = 1)", [a, *args], limit)
    return sorted(out, key=lambda e: -e["at"])[:limit]


def _log(con, book: Book, where: str, args: list, limit: int) -> list[dict]:
    rows = con.execute(f"SELECT * FROM activity_log WHERE {where} ORDER BY at DESC, id DESC LIMIT ?", [*args, limit]).fetchall()
    book.learn([r["item_id"] for r in rows])
    chans = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM tv_channels")} if any(r["channel_id"] for r in rows) else {}
    out = []
    for r in rows:
        t = book.things.get(r["item_id"]) if r["item_id"] else None
        title = chans.get(r["channel_id"]) if r["channel_id"] else ((t["show"] or t["title"]) if t and book.titles else None)
        out.append({"at": r["at"], "user_id": r["user_id"], "what": r["what"], "ok": bool(r["ok"]), "reason": r["reason"], "device": r["device"], "detail": r["detail"],
                    "title": title, "sub": f"S{t['season'] or 0} · E{t['index_number'] or 0}" if t and t["kind"] == "episode" else "", "key": r["key_name"], "key_id": r["key_id"], "ms": r["ms"]})
    return out


# ---------------------------------------------------------------- assistants
def _keys(con) -> list[dict]:
    """Every key there is, and every one that was: its name stays with what it did."""
    now = {r["id"]: {"id": r["id"], "name": r["name"], "user_id": r["user_id"], "last_used": r["last_used"], "gone": False}
           for r in con.execute("SELECT id, name, user_id, last_used FROM assistant_keys ORDER BY id")}
    for r in con.execute("SELECT key_id, key_name, user_id, MAX(at) AS at FROM activity_log WHERE key_id IS NOT NULL GROUP BY key_id"):
        now.setdefault(r["key_id"], {"id": r["key_id"], "name": r["key_name"] or "Removed key", "user_id": r["user_id"], "last_used": r["at"], "gone": True})
    return list(now.values())


def _key_sums(con, span: Span, key_id: int, a: float | None = None, b: float | None = None) -> dict:
    a, b = a if a is not None else span.a, b if b is not None else span.b
    r = con.execute("SELECT COUNT(*) AS n, SUM(ok) AS ok, MAX(at) AS last FROM activity_log WHERE key_id = ? AND at >= ? AND at < ?", (key_id, a, b)).fetchone()
    w = con.execute("SELECT COUNT(DISTINCT p.id) AS n, SUM(x.s) AS s FROM plays p JOIN play_slots x ON x.play_id = p.id WHERE p.key_id = ? AND x.slot >= ? AND x.slot < ?",
                    (key_id, a / activity.SLOT, b / activity.SLOT)).fetchone()
    q = con.execute("SELECT SUM(n) AS n, SUM(refused) AS refused, SUM(ms) AS ms FROM key_days WHERE key_id = ? AND day >= ? AND day <= ?",
                    (key_id, span.day(a).isoformat(), span.day(b - 1).isoformat())).fetchone()
    return {"done": r["n"], "worked": r["ok"] or 0, "failed": r["n"] - (r["ok"] or 0), "last": r["last"], "started": w["n"], "started_s": round(w["s"] or 0),
            "requests": q["n"] or 0, "refused": q["refused"] or 0, "answer_ms": round((q["ms"] or 0) / q["n"], 1) if q["n"] else None}


def _not_found(con, span: Span, key_id: int | None, limit: int = 20) -> list[dict]:
    """What was asked for and LENTA did not have, or could not tell which: the words, how often, and whether they were taught since."""
    from .find import tokens
    rows = con.execute(f"SELECT user_id, detail, device, reason, MAX(at) AS at, COUNT(*) AS n FROM activity_log WHERE what = 'find' AND reason IS NOT NULL AND at >= ? AND at < ? "
                       f"{'AND key_id = ?' if key_id else ''} GROUP BY user_id, detail, device ORDER BY n DESC, at DESC LIMIT 200", [span.a, span.b, *([key_id] if key_id else [])]).fetchall()
    got: dict = {}
    for r in rows:
        said = " ".join(tokens(r["detail"]))
        if not said:
            continue
        g = got.setdefault((r["user_id"], said, r["device"] == "channel"), {"user_id": r["user_id"], "words": r["detail"], "kind": "channel" if r["device"] == "channel" else "title", "times": 0, "at": 0, "reason": r["reason"]})
        g["times"] += r["n"]
        g["at"] = max(g["at"], r["at"])
    taught = {(r["user_id"], r["said"], r["channel_id"] is not None) for r in con.execute("SELECT user_id, said, channel_id FROM taught")}
    for k, g in got.items():
        g["taught"] = k in taught
    return sorted(got.values(), key=lambda g: (g["taught"], -g["times"], -g["at"]))[:limit]


# ---------------------------------------------------------------- worth knowing: rules, not guesses
def _notes(con, book: Book, span: Span, plays: list, user_id: int | None = None) -> list[dict]:
    """Things nobody would go looking for. Each is a count with its numbers in it; the page makes the sentence."""
    out = []
    recent = [p for p in _plays(con, span.now - 21 * 86400, span.now + 60, user_id) if p["kind"] == "episode" and p["completed"] and p["show_id"]]
    shows: dict = defaultdict(set)
    for p in recent:
        shows[(p["user_id"], p["show_id"], p["title"])].add(p["item_id"])
    book.learn([p["item_id"] for p in recent])
    for (uid, show, title), eps in sorted(shows.items(), key=lambda x: -len(x[1]))[:6]:
        if len(eps) < 4:
            continue
        left = con.execute("SELECT COUNT(*) AS n FROM items e JOIN items se ON se.id = e.parent_id LEFT JOIN watch_state w ON w.item_id = e.id AND w.user_id = ? "
                           "WHERE se.parent_id = ? AND se.parent_index > 0 AND e.kind = 'episode' AND COALESCE(w.completed, 0) = 0", (uid, show)).fetchone()["n"]
        if left:
            t = book.name(next(p for p in recent if p["show_id"] == show))["title"]
            out.append({"what": "pace", "user_id": uid, "title": t, "a_week": round(len(eps) / 3, 1), "left": left, "ends": span.now + left / (len(eps) / 21) * 86400})
            break
    left = [p for p in _finishable(plays) if _is_left(p)]
    if len(left) >= 3:
        who = Counter(p["user_id"] for p in left).most_common(1)[0]
        out.append({"what": "left", "n": len(left), "user_id": who[0], "of_them": who[1]})
    for d in _where(book, [p for p in plays if p["kind"] in ("movie", "episode")]):
        sent = sum(d["sent"].values())
        if sent > 2 * 3600 and d["sent"].get("transcode", 0) / sent > 0.5:
            why = Counter()
            for p in plays:
                if p["mode"] == "transcode" and p["why"] and book.device(p["device_id"], p["device"]) == d["device"]:
                    why[p["why"]] += p["s"]
            out.append({"what": "converts", "device": d["device"], "share": round(d["sent"]["transcode"] / sent, 2), "why": why.most_common(1)[0][0] if why else None})
            break
    by_channel: dict = defaultdict(lambda: [0.0, 0])
    for p in plays:
        if p["kind"] == "channel":
            by_channel[p["title"]][0] += p["watched_s"]
            by_channel[p["title"]][1] += p["stalls"]
    bad = sorted(((n / max(s / 3600, .5), t, n) for t, (s, n) in by_channel.items() if n >= 5 and s > 1200), reverse=True)
    if bad and bad[0][0] >= 4:
        out.append({"what": "channel_stops", "title": bad[0][1], "an_hour": round(bad[0][0], 1), "n": bad[0][2]})
    slow = defaultdict(list)
    for p in plays:
        if p["start_ms"]:
            slow[book.device(p["device_id"], p["device"])].append(p["start_ms"])
    slow = sorted(((statistics.median(v), k) for k, v in slow.items() if len(v) >= 5), reverse=True)
    if len(slow) > 1 and slow[0][0] > 6000 and slow[0][0] > 2 * slow[-1][0]:
        out.append({"what": "slow_start", "device": slow[0][1], "s": round(slow[0][0] / 1000, 1), "best": slow[-1][1], "best_s": round(slow[-1][0] / 1000, 1)})
    if user_id is None:
        r = con.execute("SELECT COUNT(DISTINCT i.id) AS n, SUM(f.size) AS size FROM items i JOIN files f ON f.item_id = i.id WHERE i.kind = 'movie' "
                        "AND NOT EXISTS (SELECT 1 FROM watch_state w WHERE w.item_id = i.id) AND NOT EXISTS (SELECT 1 FROM plays p WHERE p.item_id = i.id AND p.item_key = i.key)").fetchone()
        if r["n"]:
            out.append({"what": "unopened", "n": r["n"], "size": r["size"] or 0})
        wrong = con.execute("SELECT user_id, COUNT(*) AS n FROM activity_log WHERE what = 'signin' AND ok = 0 AND at >= ? AND at < ? GROUP BY user_id ORDER BY n DESC LIMIT 1", (span.a, span.b)).fetchone()
        if wrong and wrong["n"] >= 5:
            out.append({"what": "wrong_passwords", "user_id": wrong["user_id"], "n": wrong["n"]})
        asked = [x for x in _not_found(con, span, None) if not x["taught"] and x["reason"] == "nothing" and x["times"] >= 3]
        if asked:
            out.append({"what": "asked", "words": asked[0]["words"], "n": asked[0]["times"]})
    return out


# ---------------------------------------------------------------- the pages
def _head(book: Book, span: Span) -> dict:
    return {"range": span.range, "a": span.a, "b": min(span.b, span.now), "days": span.days, "counted": span.counted, "since": span.since, "now": span.now,
            "users": [{"id": u["id"], "name": u["username"], "color": u["color"], "admin": bool(u["is_admin"])} for u in book.users.values()]}


def _compare(span: Span, now: float, before: float) -> float | None:
    """How much more or less than the same number of days before; nothing while those days were not being counted."""
    return round(now / before - 1, 3) if before > 600 and span.before >= span.since - 86400 else None


@admin.get("/overview")
def overview(span: Span = Depends(_span)) -> dict:
    activity.settle()
    with db() as con:
        book = Book(con)
        plays, slots = _plays(con, span.a, span.b), _slots(con, span.a, span.b)
        book.learn([p["item_id"] for p in plays])
        before = _total(con, span.before, span.before_b)
        total, heat = sum(p["s"] for p in plays), _heat(span, slots)
        live = _live(con, book)
        marks = Span("30", span.zone.key if span.zone else "")
        spark = _chart(marks, _slots(con, marks.a, marks.b), lambda r: r["user_id"])
        users = []
        for uid, u in book.users.items():
            mine = [p for p in plays if p["user_id"] == uid]
            s = sum(p["s"] for p in mine)
            most = sorted(_most(book, mine, False, 1) + _most(book, mine, True, 1), key=lambda g: -g["watched_s"])
            where = _where(book, mine)
            last = con.execute("SELECT * FROM plays WHERE user_id = ? AND failed IS NULL ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
            if last:
                book.learn([last["item_id"]])
            users.append({"id": uid, "watched_s": round(s), "change": _compare(span, s, before[uid]), "most": most[0] if most else None, "device": where[0]["device"] if where else None,
                          "spark": [round(row.get(str(uid), 0)) for row in spark["by"]], "last": book.play(last) if last else None})
        keys = []
        for k in _keys(con):
            days = Counter(marks.day(r["at"]) for r in con.execute("SELECT at FROM activity_log WHERE key_id = ? AND at >= ?", (k["id"], marks.a)))
            on = con.execute("SELECT device, COUNT(*) AS n FROM activity_log WHERE key_id = ? AND at >= ? AND at < ? AND what NOT IN ('find', 'guide') AND device != '' GROUP BY device ORDER BY n DESC LIMIT 1", (k["id"], span.a, span.b)).fetchone()
            keys.append({**k, **_key_sums(con, span, k["id"]), "device": on["device"] if on else None, "spark": [days[marks.day(t)] for t in marks.at_noon()]})
        done = [p for p in _finishable(plays) if p["completed"]]
        sent = sum(p["s"] for p in plays if p["mode"])
        today = Span("day", span.zone.key if span.zone else "")
        now_rows = con.execute("SELECT * FROM plays WHERE ended_at > ? AND watched_s >= ? ORDER BY started_at", (today.a, activity.MIN_WATCHED)).fetchall()
        book.learn([p["item_id"] for p in now_rows])
        return {**_head(book, span), "live": live, "here": _here(con, book), "server": _server_now(),
                "totals": {"watched_s": round(total), "change": _compare(span, total, sum(before.values())), "a_day_s": round(total / span.counted), "finished": len(done), "busiest": _busiest(heat),
                           "peak": _peak(plays), "converted": round(sum(p["s"] for p in plays if p["mode"] == "transcode") / sent, 3) if sent else None},
                "tiles": users, "keys": keys, "chart": _chart(span, slots, lambda r: r["user_id"]), "heat": heat, "today": [book.play(p) for p in now_rows], "today_a": today.a,
                "titles": _most(book, plays, False), "channels": _most(book, plays, True), "devices": _where(book, plays), "kinds": _kinds(plays), "notes": _notes(con, book, span, plays), "feed": _feed(con, book)}


def _user_page(span: Span, uid: int) -> dict:
    activity.settle()
    with db() as con:
        book = Book(con)
        if uid not in book.users:
            raise HTTPException(404, "No such user")
        plays, slots = _plays(con, span.a, span.b, uid), _slots(con, span.a, span.b, uid)
        book.learn([p["item_id"] for p in plays])
        total = sum(p["s"] for p in plays)
        before = _total(con, span.before, span.before_b, uid)[uid]
        year = Span("365", span.zone.key if span.zone else "")
        ys = _slots(con, year.a, year.b, uid)
        cal: dict = defaultdict(float)
        for r in ys:
            cal[year.day(r["t"]).isoformat()] += r["s"]
        days: dict = defaultdict(float)
        for r in slots:
            days[span.day(r["t"]).isoformat()] += r["s"]
        long = max(days.items(), key=lambda x: x[1], default=None)
        fin = _finishable(plays)
        ids = [p["id"] for p in plays]
        intros = 0
        saved = 0.0
        for n in range(0, len(ids), 500):
            for r in con.execute(f"SELECT detail FROM play_events WHERE what = 'intro' AND play_id IN ({','.join('?' * len(ids[n:n + 500]))})", ids[n:n + 500]):
                intros += 1
                saved += float(r["detail"]) if r["detail"].replace(".", "", 1).isdigit() else 0
        genres: dict = defaultdict(float)
        for p in plays:
            for g in book.name(p)["genres"][:3] if p["kind"] in ("movie", "episode") else []:
                genres[g] += p["s"]
        week = Span("7", span.zone.key if span.zone else "")
        week_plays = con.execute("SELECT * FROM plays WHERE user_id = ? AND ended_at > ? AND watched_s >= ? ORDER BY started_at", (uid, week.a, activity.MIN_WATCHED)).fetchall()
        book.learn([p["item_id"] for p in week_plays])
        several: dict = defaultdict(list)
        for p in plays:
            if p["kind"] in ("movie", "episode"):
                several[(p["item_id"], p["item_key"])].append(p)
        moved = []
        for group in several.values():
            path: list = []
            for k, p in enumerate(group):
                name = book.device(p["device_id"], p["device"])
                if path and path[-1]["device"] == name:
                    path[-1]["watched_s"] += round(p["s"])
                else:
                    path.append({"device": name, "watched_s": round(p["s"])})
                if p["completed"] or k == len(group) - 1:            # seen to the end: the next time is another time
                    if len({x["device"] for x in path}) > 1:
                        n = book.name(p)
                        moved.append({"title": n["title"], "sub": n["sub"], "at": p["started_at"], "path": path[:5]})
                    path = []
        devices = []
        for r in con.execute("SELECT * FROM activity_devices WHERE user_id = ? ORDER BY last_seen DESC", (uid,)):
            mine = [p for p in plays if p["device_id"] == r["device_id"]]
            devices.append({"device": book.device(r["device_id"]), "model": r["model"], "kind": r["kind"], "first_seen": r["first_seen"], "last_seen": r["last_seen"], "watched_s": round(sum(p["s"] for p in mine)), "times": len(mine)})
        old = con.execute("SELECT COUNT(*) AS n FROM watch_state w JOIN items i ON i.id = w.item_id WHERE w.user_id = ? AND i.kind IN ('movie', 'episode') AND w.updated_at < ?", (uid, span.since)).fetchone()["n"]
        latest = con.execute("SELECT * FROM plays WHERE user_id = ? ORDER BY id DESC LIMIT 8", (uid,)).fetchall()
        book.learn([p["item_id"] for p in latest])
        heat = _heat(span, slots)
        moved.sort(key=lambda m: -m["at"])
        left = sorted((p for p in fin if _is_left(p)), key=lambda p: -p["started_at"])
        return {**_head(book, span), "user": next(u for u in _head(book, span)["users"] if u["id"] == uid), "live": _live(con, book, uid), "here": _here(con, book)["users"][str(uid)],
                "totals": {"watched_s": round(total), "change": _compare(span, total, before), "days": len(days), "longest": {"day": long[0], "s": round(long[1])} if long else None,
                           "finished": sum(1 for p in fin if p["completed"]), "of": len(fin), "times": len(plays), "by_key": sum(1 for p in plays if p["key_id"]), "intros": intros, "intros_s": round(saved), "busiest": _busiest(heat)},
                "ends": {"finished": sum(1 for p in fin if p["completed"]), "left": len(left), "going": sum(1 for p in fin if not p["completed"] and not _is_left(p)), "left_titles": [book.play(p) for p in left[:5]]},
                "chart": _chart(span, slots, lambda r: GROUP[r["kind"]]), "heat": heat, "week": [book.play(p) for p in week_plays], "week_a": week.a, "week_days": [week.at(week.first + timedelta(days=n)) for n in range(8)],
                "titles": _most(book, plays, False), "channels": _most(book, plays, True), "devices": _where(book, plays), "all_devices": devices, "kinds": _kinds(plays),
                "genres": [{"name": k, "watched_s": round(v)} for k, v in sorted(genres.items(), key=lambda x: -x[1])[:6]], "moved": moved[:3], "calendar": {k: round(v) for k, v in cal.items()},
                "calendar_a": year.first.isoformat(), "year_s": round(sum(cal.values())), "latest": [book.play(p) for p in latest], "before": old, "notes": _notes(con, book, span, plays, uid),
                "signins": _log(con, book, "user_id = ? AND what = 'signin' AND at >= ?", [uid, span.a], 12),
                "by_assistant": _log(con, book, "user_id = ? AND key_id IS NOT NULL AND at >= ? AND at < ?", [uid, span.a, span.b], 60)}


@admin.get("/users/{uid}")
def user_page(uid: int, span: Span = Depends(_span)) -> dict:
    return _user_page(span, uid)


def _history(span: Span, user_id: int | None, device: str, kind: str, q: str, how: str, offset: int, limit: int, titles: bool = True) -> dict:
    activity.settle()
    if kind and kind not in KINDS:
        raise HTTPException(400, f"kind is one of: {', '.join(KINDS)}")
    if how and how not in ("finished", "left", "failed", "assistant"):
        raise HTTPException(400, "how is one of: finished, left, failed, assistant")
    with db() as con:
        book = Book(con, titles)
        if user_id and user_id not in book.users:
            raise HTTPException(404, "No such user")
        who, args = ("AND user_id = ?", [user_id]) if user_id else ("", [])
        rows = con.execute(f"SELECT * FROM plays WHERE started_at < ? AND ended_at >= ? {who} ORDER BY started_at DESC, id DESC", [span.b, span.a, *args]).fetchall()
        book.learn([p["item_id"] for p in rows])
        names = sorted({book.device(p["device_id"], p["device"]) for p in rows}, key=str.casefold)
        out, days, total = [], defaultdict(float), 0
        words = q.casefold().split()
        for r in rows:
            p = book.play(r)
            text = f"{p['title']} {r['title']} {p['sub']} {p['episode'] or ''}".casefold()
            if (kind and p["kind"] != kind) or (device and p["device"].casefold() != device.casefold()) or not all(w in text for w in words):
                continue
            if how and not (p["key_id"] if how == "assistant" else p["how"] == how):
                continue
            total += 1
            p["day"] = span.day(p["started"]).isoformat()
            days[p["day"]] += p["watched_s"]
            if offset <= total - 1 < offset + limit:
                out.append(p)
        return {**_head(book, span), "total": total, "watched_s": round(sum(days.values())), "days": {k: round(v) for k, v in days.items()}, "plays": out, "devices": names, "offset": offset}


@admin.get("/history")
def history(span: Span = Depends(_span), user: int = 0, device: str = Query("", max_length=80), kind: str = "", q: str = Query("", max_length=80), how: str = "",
            offset: int = Query(0, ge=0), limit: int = Query(60, ge=1, le=200)) -> dict:
    return _history(span, user or None, device, kind, q, how, offset, limit)


def _play_page(pid: int, user_id: int | None = None) -> dict:
    activity.settle()
    with db() as con:
        book = Book(con)
        r = con.execute("SELECT * FROM plays WHERE id = ?", (pid,)).fetchone()
        if not r or (user_id and r["user_id"] != user_id):
            raise HTTPException(404, "That is not in the history")
        book.learn([r["item_id"]])
        events = [dict(e) for e in con.execute("SELECT at, what, detail FROM play_events WHERE play_id = ? ORDER BY at, rowid", (pid,))]
        around = con.execute("SELECT COUNT(*) AS n, SUM(watched_s) AS s FROM plays WHERE user_id = ? AND id != ? AND (item_id = ? AND item_key = ? OR channel_id = ?)",
                             (r["user_id"], pid, r["item_id"], r["item_key"], r["channel_id"])).fetchone()
        return {"play": book.play(r), "events": events, "slots": [{"at": s["slot"] * activity.SLOT, "s": s["s"]} for s in con.execute("SELECT slot, s FROM play_slots WHERE play_id = ? ORDER BY slot", (pid,))],
                "other_times": around["n"], "other_s": round(around["s"] or 0)}


@admin.get("/plays/{pid}")
def play_page(pid: int) -> dict:
    return _play_page(pid)


@admin.get("/live")
def live() -> dict:
    with db() as con:
        book = Book(con)
        return {"live": _live(con, book), "here": _here(con, book), "server": _server_now(), "now": time.time()}


@admin.get("/quality")
def quality(span: Span = Depends(_span)) -> dict:
    activity.settle()
    with db() as con:
        book = Book(con)
        plays = _plays(con, span.a, span.b)
        failed = con.execute("SELECT * FROM plays WHERE failed IS NOT NULL AND started_at >= ? AND started_at < ? ORDER BY id DESC", (span.a, span.b)).fetchall()
        book.learn([p["item_id"] for p in [*plays, *failed]])
        devices: dict = {}
        why: dict = defaultdict(lambda: [0.0, 0])
        for p in plays:
            d = devices.setdefault(book.device(p["device_id"], p["device"]), {"starts": defaultdict(list), "stalls": 0, "stall_ms": 0, "s": 0.0, "times": 0, "failed": 0, "sent": defaultdict(float)})
            d["s"] += p["s"]
            d["times"] += 1
            d["stalls"] += p["stalls"]
            d["stall_ms"] += p["stall_ms"]
            if p["mode"]:
                d["sent"][p["mode"]] += p["s"]
            if p["start_ms"]:
                d["starts"]["live" if p["kind"] == "channel" else p["mode"] or "direct"].append(p["start_ms"])
            if p["mode"] == "transcode" and p["kind"] != "channel":
                w = why[p["why"] or "Not known"]
                w[0] += p["s"]
                w[1] += 1
        for p in failed:
            devices.setdefault(book.device(p["device_id"], p["device"]), {"starts": defaultdict(list), "stalls": 0, "stall_ms": 0, "s": 0.0, "times": 0, "failed": 0, "sent": defaultdict(float)})["failed"] += 1
        starts = [p["start_ms"] for p in plays if p["start_ms"]]
        hours = sum(p["s"] for p in plays) / 3600
        chans: dict = {}
        for p in [*plays, *failed]:
            if p["kind"] == "channel":
                c = chans.setdefault(p["title"], {"title": p["title"], "s": 0.0, "times": 0, "stalls": 0, "failed": 0, "starts": []})
                c["times"] += 1
                c["s"] += p["watched_s"]
                c["stalls"] += p["stalls"]
                c["failed"] += int(bool(p["failed"]))
                if p["start_ms"]:
                    c["starts"].append(p["start_ms"])
        mid = lambda v: round(statistics.median(v)) if v else None                                       # noqa: E731
        slow = lambda v: sorted(v)[min(len(v) - 1, int(len(v) * .95))] if v else None                         # noqa: E731
        last = Span("day", span.zone.key if span.zone else "", span.last.isoformat(), span.last.isoformat())
        tv = con.execute("SELECT * FROM plays WHERE kind = 'channel' AND ended_at >= ? AND started_at < ? ORDER BY started_at", (last.a, last.b)).fetchall()
        return {**_head(book, span), "gpu": _heat(span, _slots_sent(con, span.a, span.b)), "tv_a": last.a, "tv": [book.play(p) for p in tv], "seats": sum(s["seats"] for s in _server_now()["tv"]),
                "refused": sum(1 for p in failed if p["failed"] == "seats_full"),
                "totals": {"times": len(plays) + len(failed), "failed": len(failed), "start_ms": mid(starts), "smooth": sum(1 for p in plays if not p["stalls"]), "stalls_an_hour": round(sum(p["stalls"] for p in plays) / hours, 2) if hours > .2 else None,
                                                "stall_s": round(sum(p["stall_ms"] for p in plays) / 1000), "sent": {k: round(sum(p["s"] for p in plays if p["mode"] == k)) for k in ("direct", "remux", "transcode")}},
                "devices": sorted(({"device": k, "watched_s": round(d["s"]), "times": d["times"], "failed": d["failed"], "stalls": d["stalls"], "stall_s": round(d["stall_ms"] / 1000), "sent": {a: round(b) for a, b in d["sent"].items()},
                                    "stalls_an_hour": round(d["stalls"] / max(d["s"] / 3600, .25), 2), "start_ms": mid([x for v in d["starts"].values() for x in v]), "start_slow_ms": slow([x for v in d["starts"].values() for x in v]), "starts": {a: mid(v) for a, v in d["starts"].items()}} for k, d in devices.items()), key=lambda d: -d["watched_s"]),
                "channels": sorted(({"title": c["title"], "watched_s": round(c["s"]), "times": c["times"], "stalls": c["stalls"], "failed": c["failed"], "stalls_an_hour": round(c["stalls"] / max(c["s"] / 3600, .25), 2), "start_ms": mid(c["starts"])} for c in chans.values()),
                                   key=lambda c: (-c["failed"], -c["stalls_an_hour"]))[:12],
                "why": [{"why": k, "watched_s": round(v[0]), "times": v[1]} for k, v in sorted(why.items(), key=lambda x: -x[1][0])[:8]],
                "failures": [book.play(p) for p in failed[:20]], "reasons": Counter(p["failed"] for p in failed)}


@admin.get("/keys/{kid}")
def key_page(kid: int, span: Span = Depends(_span)) -> dict:
    return _key_page(span, kid)


def _key_page(span: Span, kid: int, titles: bool = True) -> dict:
    activity.settle()
    with db() as con:
        book = Book(con, titles)
        k = next((k for k in _keys(con) if k["id"] == kid), None)
        if not k:
            raise HTTPException(404, "No such key")
        rows = con.execute("SELECT at, what, ok, reason, device FROM activity_log WHERE key_id = ? AND at >= ? AND at < ? ORDER BY at", (kid, span.a, span.b)).fetchall()
        what, reasons, devices = Counter(), Counter(), Counter()
        good: Counter = Counter()
        marks = span.buckets()
        bars = [{"ok": 0, "bad": 0} for _ in marks]
        heat = [[0] * 24 for _ in range(7)]
        for r in rows:
            what[r["what"]] += 1
            good[r["what"]] += r["ok"]
            if not r["ok"] or r["reason"]:
                reasons[r["reason"] or "failed"] += 1
            if r["what"] not in ("find", "guide") and r["device"]:
                devices[r["device"]] += 1
            bars[_before(marks, r["at"])]["ok" if r["ok"] else "bad"] += 1
            d = span.when(r["at"])
            heat[d.weekday()][d.hour] += 1
        started = [p for p in _plays(con, span.a, span.b) if p["key_id"] == kid]
        book.learn([p["item_id"] for p in started])
        paths = con.execute("SELECT path, SUM(n) AS n, SUM(refused) AS refused, SUM(ms) AS ms FROM key_days WHERE key_id = ? AND day >= ? AND day <= ? GROUP BY path ORDER BY n DESC LIMIT 12",
                            (kid, span.first.isoformat(), span.last.isoformat())).fetchall()
        return {**_head(book, span), "key": k, "totals": _key_sums(con, span, kid), "before": _key_sums(con, span, kid, span.before, span.before_b) if span.before >= span.since - 86400 else None,
                "what": [{"what": w, "n": n, "ok": good[w]} for w, n in what.most_common()], "reasons": dict(reasons.most_common()), "devices": dict(devices.most_common(8)),
                "chart": {"step": span.step(), "at": marks, "by": bars}, "heat": heat, "titles": _most(book, started, False, 6),
                "channel_start_ms": round(statistics.median(cs)) if (cs := [p["start_ms"] for p in started if p["kind"] == "channel" and p["start_ms"]]) else None, "channels": _most(book, started, True, 6),
                "not_found": _not_found(con, span, kid), "paths": [{"path": r["path"], "n": r["n"], "refused": r["refused"], "ms": round(r["ms"] / r["n"], 1)} for r in paths],
                "latest": _log(con, book, "key_id = ?", [kid], 40)}


# ---------------------------------------------------------------- "when I say this, I mean that"
class Teach(BaseModel):
    user_id: int
    words: str = Field(max_length=200)
    item_id: int | None = None
    channel_id: int | None = None


@admin.post("/teach")
def teach(body: Teach) -> dict:
    """From now on these words mean this title or channel, for whoever asks with that account's key. Both ids empty: forget it."""
    from .find import tokens
    said = " ".join(tokens(body.words))
    if not said:
        raise HTTPException(400, "Say which words")
    with db() as con:
        if not con.execute("SELECT 1 FROM users WHERE id = ?", (body.user_id,)).fetchone():
            raise HTTPException(404, "No such user")
        con.execute("DELETE FROM taught WHERE user_id = ? AND said = ?", (body.user_id, said))
        if body.item_id is None and body.channel_id is None:
            return {"ok": True, "taught": False}
        key = None
        if body.item_id is not None:
            r = con.execute("SELECT key FROM items WHERE id = ? AND kind IN ('movie', 'show', 'episode')", (body.item_id,)).fetchone()
            if not r:
                raise HTTPException(404, "That title is not in LENTA")
            key = r["key"]
        elif not con.execute("SELECT 1 FROM tv_channels WHERE id = ?", (body.channel_id,)).fetchone():
            raise HTTPException(404, "That channel is not in LENTA")
        con.execute("INSERT INTO taught(user_id, said, item_id, item_key, channel_id, at) VALUES(?,?,?,?,?,?)", (body.user_id, said, body.item_id, key, None if body.item_id is not None else body.channel_id, time.time()))
    return {"ok": True, "taught": True}


@admin.delete("/users/{uid}")
def forget(uid: int) -> dict:
    """Everything this account watched and did, gone for good. Where each title was left stays: that is not history, it is the bookmark."""
    activity.tell("forget", user_id=uid)
    activity.settle(10)
    return {"ok": True}


def _csv(span: Span, user_id: int | None) -> Response:
    activity.settle()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["User", "Title", "Episode or programme", "Kind", "Device", "Started", "Ended", "Minutes watched", "Minutes paused", "How it ended", "Sent", "Started by"])
    safe = lambda v: f"'{v}" if str(v)[:1] in "=+-@\t\r" else v                  # noqa: E731 — a title is not a formula
    with db() as con:
        book = Book(con)
        rows = con.execute(f"SELECT * FROM plays WHERE started_at < ? AND ended_at >= ? {'AND user_id = ?' if user_id else ''} ORDER BY started_at", [span.b, span.a, *([user_id] if user_id else [])]).fetchall()
        book.learn([r["item_id"] for r in rows])
        for r in rows:
            p = book.play(r)
            stamp = lambda t: span.when(t).strftime("%Y-%m-%d %H:%M")             # noqa: E731
            w.writerow([safe(x) for x in (book.users[p["user_id"]]["username"], p["title"], p["sub"], p["kind"], p["device"], stamp(p["started"]), stamp(p["ended"]), round(p["watched_s"] / 60, 1), round(p["paused_s"] / 60, 1), p["how"],
                                          p["mode"] or "", p["key"] or "")])
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="lenta-activity-{span.first}-{span.last}.csv"', "Cache-Control": "no-store"})


@admin.get("/export.csv")
def export(span: Span = Depends(_span), user: int = 0) -> Response:
    return _csv(span, user or None)


# ---------------------------------------------------------------- your own
def _own(user: dict = Depends(auth.current_user)) -> dict:
    if user.get("key"):
        raise HTTPException(403, "This assistant key may not do that")
    return user


@router.get("/me")
def me(span: Span = Depends(_span), user: dict = Depends(_own)) -> dict:
    out = _user_page(span, user["id"])
    out["users"] = [u for u in out["users"] if u["id"] == user["id"]]
    return out


@router.get("/me/history")
def my_history(span: Span = Depends(_span), device: str = Query("", max_length=80), kind: str = "", q: str = Query("", max_length=80), how: str = "", offset: int = Query(0, ge=0),
               limit: int = Query(60, ge=1, le=200), user: dict = Depends(_own)) -> dict:
    out = _history(span, user["id"], device, kind, q, how, offset, limit)
    out["users"] = [u for u in out["users"] if u["id"] == user["id"]]
    return out


@router.get("/me/plays/{pid}")
def my_play(pid: int, user: dict = Depends(_own)) -> dict:
    return _play_page(pid, user["id"])


@router.get("/me/live")
def my_live(user: dict = Depends(_own)) -> dict:
    with db() as con:
        return {"live": _live(con, Book(con), user["id"]), "server": None, "now": time.time()}


@router.get("/me/export.csv")
def my_export(span: Span = Depends(_span), user: dict = Depends(_own)) -> Response:
    return _csv(span, user["id"])


# ---------------------------------------------------------------- for an assistant: everybody, short and plain
def _everyone(user: dict = Depends(auth.current_user)) -> dict:
    """Everybody's activity is the administrator's to give: his own session, or a key of his with `activity`."""
    from .assistant import has
    if not user["is_admin"] or (user.get("key") and not has(user, "activity")):
        raise HTTPException(403, "Only an administrator, or an assistant he allows it to, can see everybody's activity")
    return user


def _titles(user: dict) -> bool:
    from .assistant import has
    return not user.get("key") or has(user, "titles")


def _who(book: Book, name: str) -> int | None:
    """"Family" or 2; nothing means everybody."""
    if not name.strip():
        return None
    for uid, u in book.users.items():
        if name.strip().casefold() in (u["username"].casefold(), str(uid)):
            return uid
    raise HTTPException(404, f"No user is called {name.strip()!r}. The users are: {', '.join(u['username'] for u in book.users.values())}")


def _short(book: Book, p: dict) -> dict:
    return {"user_id": p["user_id"], "user": book.users[p["user_id"]]["username"], "kind": p["kind"], "title": p["title"], "sub": p["sub"] or None, "item_id": p["item_id"], "show_id": p["show_id"], "channel_id": p["channel_id"],
            "device": p["device"], "started_at": round(p["started"]), "ended_at": round(p["ended"]), "watched_s": p["watched_s"], "position_s": p["to_s"], "duration_s": p["duration_s"], "outcome": p["how"], "started_by": p["key"], "reason": p["failed"]}


def _top(rows: list[dict]) -> list[dict]:
    return [{"title": g["title"], "kind": g["kind"], "item_id": g["item_id"], "channel_id": g["channel_id"], "watched_s": g["watched_s"], "times": g["times"]} for g in rows]


@router.get("/summary")
def summary(span: Span = Depends(_span), user: str = Query("", max_length=40), top: int = Query(5, ge=1, le=20), caller: dict = Depends(_everyone)) -> dict:
    """„Колко гледахме тази седмица?" — everybody's hours, what they watched most, on which screens, and what is worth knowing."""
    activity.settle()
    with db() as con:
        book = Book(con, _titles(caller))
        uid = _who(book, user)
        plays = _plays(con, span.a, span.b, uid)
        book.learn([p["item_id"] for p in plays])
        before = _total(con, span.before, span.before_b, uid)
        slots = _slots(con, span.a, span.b, uid)
        people = []
        for i, u in book.users.items():
            if uid and i != uid:
                continue
            mine = [p for p in plays if p["user_id"] == i]
            s, fin, heat = sum(p["s"] for p in mine), _finishable(mine), _heat(span, [r for r in slots if r["user_id"] == i])
            last = con.execute("SELECT * FROM plays WHERE user_id = ? AND failed IS NULL ORDER BY id DESC LIMIT 1", (i,)).fetchone()
            if last:
                book.learn([last["item_id"]])
            people.append({"user_id": i, "user": u["username"], "watched_s": round(s), "change": _compare(span, s, before[i]), "days_active": len({span.day(r["t"]) for r in slots if r["user_id"] == i}),
                           "finished": sum(1 for p in fin if p["completed"]), "left_early": sum(1 for p in fin if _is_left(p)), "kinds": _kinds(mine), "titles": _top(_most(book, mine, False, top)), "channels": _top(_most(book, mine, True, top)),
                           "devices": [{"device": d["device"], "watched_s": d["watched_s"]} for d in _where(book, mine)[:top]], "busiest_hour": _busiest(heat), "started_by_assistant": sum(1 for p in mine if p["key_id"]),
                           "last": _short(book, book.play(last)) if last else None})
        total = sum(p["s"] for p in plays)
        chart = _chart(span, slots, lambda r: r["user_id"])
        return {"from": span.first.isoformat(), "to": span.last.isoformat(), "recorded_since": round(span.since), "watched_s": round(total), "change": _compare(span, total, sum(before.values())), "a_day_s": round(total / span.counted),
                "busiest_hour": _busiest(_heat(span, slots)), "peak": _peak(plays), "users": sorted(people, key=lambda p: -p["watched_s"]), "titles": _top(_most(book, plays, False, top)), "channels": _top(_most(book, plays, True, top)),
                "steps": [{"at": round(t), "watched_s": sum(row.values())} for t, row in zip(chart["at"], chart["by"])], "step": chart["step"], "notes": _notes(con, book, span, plays, uid)}


@router.get("/history")
def everyone_history(span: Span = Depends(_span), user: str = Query("", max_length=40), device: str = Query("", max_length=80), kind: str = "", q: str = Query("", max_length=80), how: str = "", limit: int = Query(20, ge=1, le=100),
                     offset: int = Query(0, ge=0), caller: dict = Depends(_everyone)) -> dict:
    """„Какво гледа семейството снощи?" „Кога последно гледахме Казино?" — line by line, newest first."""
    with db() as con:
        book = Book(con)
        uid = _who(book, user)
    out = _history(span, uid, device, kind, q, how, offset, limit, _titles(caller))
    return {"from": span.first.isoformat(), "to": span.last.isoformat(), "recorded_since": round(span.since), "total": out["total"], "watched_s": out["watched_s"], "plays": [_short(book, p) for p in out["plays"]]}


@router.get("/now")
def everyone_now(caller: dict = Depends(_everyone)) -> dict:
    """„Кой гледа в момента?" — every user, not only the key's own."""
    with db() as con:
        book = Book(con, _titles(caller))
        on = _live(con, book)
        return {"now": [{**{k: v for k, v in _short(book, p).items() if k not in ("ended_at", "outcome", "reason")}, "state": p["state"], "programme": p["programme"]["title"] if p["programme"] else None} for p in on],
                "users": [{"user_id": uid, "user": u["username"], "online": h["online"], "devices": h["devices"], "last_seen_at": round(h["seen"]) if h["seen"] else None}
                          for uid, u in book.users.items() for h in (_here(con, book)["users"][str(uid)],)], "at": round(time.time())}


@router.get("/assistants")
def assistants(span: Span = Depends(_span), caller: dict = Depends(_everyone)) -> dict:
    """Its own usage (`self`), and every other key's: what it did, what did not work and why, what it was asked for that LENTA has not got."""
    activity.settle()
    with db() as con:
        keys = [k["id"] for k in _keys(con)]
    out = []
    for kid in keys:
        p = _key_page(span, kid, _titles(caller))
        out.append({"name": p["key"]["name"], "self": bool(caller.get("key")) and caller["key"]["id"] == kid, "removed": p["key"]["gone"], "done": p["totals"]["done"], "worked": p["totals"]["worked"], "failed": p["totals"]["failed"], "requests": p["totals"]["requests"],
                    "refused": p["totals"]["refused"], "answer_ms": p["totals"]["answer_ms"], "plays_started": p["totals"]["started"], "watched_s": p["totals"]["started_s"], "actions": [{"action": w["what"], "times": w["n"], "worked": w["ok"]} for w in p["what"]],
                    "reasons": p["reasons"], "devices": p["devices"], "not_found": [{"words": n["words"], "kind": n["kind"], "times": n["times"], "last_at": round(n["at"]), "reason": n["reason"], "taught": n["taught"]} for n in p["not_found"]]})
    return {"from": span.first.isoformat(), "to": span.last.isoformat(), "recorded_since": round(span.since), "assistants": out}
