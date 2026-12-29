"""Remote control of LENTA's own players: every open LENTA page reports itself, and takes commands.

Asked for by Jarvis (Vlad's voice assistant) on 9 Nov 2026 so that "move it to my tablet" can pause the
film where it was, carry the exact second over, and start it on the next device — on a PC browser, the
phone and tablet app and the Samsung TV app alike, because all of them run the same web client.

**What this answers is LENTA's own ids, states and seconds**, the device names Vlad chose himself and
the language codes of the tracks a file carries. Titles appear only for an assistant key holding the
`titles` scope (assistant.py, 1.26.0); a person's own session and a key without it get ids, as in 1.25.0.
`tests/test_players.py` checks every answer for strings it was not told to expect.

How it works:
  - `POST /api/players/beat` — every open LENTA page, every 2 s while something plays and every 5 s
    while nothing does. It says which device it is and what it is doing, reports the commands it has
    carried out, and takes the ones waiting for it. Held in memory only: nothing is written per beat.
  - `GET /api/now-playing` (find.py) lists the devices of the caller's own account.
  - `POST /api/players/{device_id}/command` — see ACTIONS. A command not collected within
    `COMMAND_TTL` seconds expires, so a stale "pause" cannot reach a tab that wakes an hour later.
    Whoever sent it reads the outcome in the list, under `last_command`, or as a `command` event:
    queued → sent (collected) → running (being carried out, 1.26.2) → done, failed or expired. A page
    gives up on a command after 20 s and reports it failed with `reason: "timeout"`.

The heartbeat runs on its own timer in the client, not the drawing loop that `/api/progress` hangs off:
browsers stop drawing in a hidden tab and in an app sent to the background, which is exactly where a
film keeps playing and where a pause is wanted.
"""
import re
import secrets
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from . import activity, auth, events

router = APIRouter(prefix="/api")

DEVICE_TTL = 30          # a device not heard from for this long is no longer listed
COMMAND_TTL = 15         # a command not collected within this long expires
KINDS = ("pc", "android", "tv")
STATES = ("playing", "paused", "buffering", "idle")
# 1.25.0: the first five. 1.26.0: the rest — what the player's own buttons do, for Jarvis.
ACTIONS = ("pause", "play", "seek", "stop", "open",
           "subtitles", "audio", "next", "previous", "skip_intro",
           "volume", "mute", "minimize", "expand", "quality")
QUALITIES = ("original", "1080p", "720p", "480p")       # the same list as player.js and transcode.QUALITIES
DEVICE_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")
LANG = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?")
# Why a command failed, when the page knows. 1.26.2: "timeout". 1.26.6, for subtitles with search "online":
# "not_found" (nothing online in that language), "online_off" (no OpenSubtitles key in Settings), "limit"
# (the day's download quota), "rejected" (the key or account was refused), "unreachable" (anything else).
# 1.26.7: "not_listed" (the server has the track but the page could not show it), "no_file" (nothing
# playing that subtitles could go on), "film_changed" (another film started while it searched).
# 1.26.8: "none_left" (every result online has been tried for this file), "none_before" (previous, and
# this is already the first one downloaded), "no_such" (choose: there is no download with that number).
REASONS = ("timeout", "not_found", "online_off", "limit", "rejected", "unreachable",
           "not_listed", "no_file", "film_changed", "none_left", "none_before", "no_such",
           # 1.26.12: nothing playing there (or live TV); and the page hit an error while carrying it out
           "not_playing", "error",
           # 1.26.14: asked to play, and the picture would not move — even after the stream was rebuilt
           "stalled",
           # 1.37.0, open with channel_id and confirm: as many different channels are on as can be (`channels_on` says which);
           # the tuner is busy looking for channels; the channel did not come; it came and this screen cannot show it; and
           # something else was opened, or it was closed, before it had started
           "seats_full", "scanning", "not_started", "picture_refused", "moved_on")
# How `subtitles` may look further than the tracks on offer. 1.26.6 "online": fetch the language if it is
# missing. 1.26.8 "next": fetch the best result not yet tried for this file, even if one is on; "previous":
# go back to the subtitles downloaded before the one that is on (nothing is fetched).
SEARCHES = ("online", "next", "previous")
CHOOSE_MAX = 50
SOURCES = ("track", "online")
MAX_DEVICES = 50         # per account; a page that makes up a new id every load cannot grow this forever

_lock = threading.Lock()
_devices: dict[tuple[int, str], dict] = {}       # (user id, device id) → what it last said
_commands: dict[str, dict] = {}                  # command id → the command and what became of it


class Done(BaseModel):
    id: str = Field(max_length=40)
    ok: bool = True
    position_s: float | None = None
    reason: str | None = Field(None, max_length=20)        # 1.26.2: "timeout" — the page gave up waiting
    # 1.26.6, subtitles: where the track came from, and for one found online what it was
    source: str | None = Field(None, max_length=10)
    release: str | None = Field(None, max_length=300)
    downloads: int | None = None
    exact: bool | None = None                              # an exact match for this file (OpenSubtitles hash)
    tried: int | None = None                               # 1.26.8 next: this is the tried-th of `of` results
    of: int | None = None
    position: int | None = None                            # 1.26.8 previous/choose: the position-th download


class Beat(BaseModel):
    device_id: str = Field(max_length=64)
    device_kind: str = "pc"
    device_name: str = Field("", max_length=40)
    item_id: int | None = None
    channel_id: int | None = None
    state: str = "idle"
    position_s: float = 0
    duration_s: float = 0
    done: list[Done] = Field(default_factory=list, max_length=20)
    running: list[str] = Field(default_factory=list, max_length=20)    # 1.26.2: commands being carried out now
    # 1.26.0, all optional, so a 1.25.0 page that does not send them is still understood.
    audio: str | None = Field(None, max_length=16)
    audio_options: list[str] = Field(default_factory=list, max_length=40)
    subtitles: str | None = Field(None, max_length=16)
    subtitle_options: list[str] = Field(default_factory=list, max_length=60)
    can_skip_intro: bool = False
    has_next: bool = False
    volume: float | None = None
    muted: bool | None = None
    small: bool | None = None
    quality: str | None = Field(None, max_length=12)
    album_id: int | None = None
    photo_index: int | None = None
    photo_count: int | None = None
    # 1.26.14: who paused it — so a film standing paused can always be explained. See PAUSED_BY.
    paused_by: str | None = Field(None, max_length=12)
    # 1.38.0: what only the page knows about what is on, for the history (activity.py cleans it).
    log: list = Field(default_factory=list, max_length=4)


# 1.26.14 (Vlad, 18 Nov: "it can never be paused unless I said pause"): who paused the film on that device.
#   you – a button, a key or a click on that device · remote – a `pause` command (Jarvis, another device)
#   stop – stopped · app – the phone app's picture-in-picture closed · restore – put back after a restart
#   hidden – the page was in the background · device – nobody asked: the television or browser did it
PAUSED_BY = ("you", "remote", "stop", "app", "restore", "hidden", "device")


class Command(BaseModel):
    action: str
    position_s: float | None = None
    item_id: int | None = None
    channel_id: int | None = None
    language: str | None = Field(None, max_length=16)     # subtitles / audio; "off" switches subtitles off
    level: float | None = None                            # volume, 0 to 1
    muted: bool | None = None
    quality: str | None = Field(None, max_length=12)
    page: str | None = Field(None, max_length=600)        # open: a LENTA page, "#/library/1?year_from=1980"
    search: str | None = Field(None, max_length=10)       # subtitles: "online" | "next" | "previous"
    choose: int | None = None                              # subtitles: the n-th downloaded in that language
    confirm: bool | None = None                            # 1.37.0, open channel_id: answer when it plays, not when it is asked


def _num(x) -> float:
    return round(max(0.0, float(x or 0)), 1)


def _lang(x) -> str | None:
    return x if isinstance(x, str) and LANG.fullmatch(x) else None


def _langs(xs) -> list[str]:
    out = []
    for x in xs or []:
        x = _lang(x)
        if x and x not in out:
            out.append(x)
    return out


def _summary(did: str, d: dict) -> dict:
    return {"device_id": did, "kind": d["kind"], "name": d["name"], "item_id": d["item_id"],
            "channel_id": d["channel_id"], "album_id": d.get("album_id"), "state": d["state"],
            "position_s": d["position_s"]}


def _command_event(c: dict) -> None:
    events.publish("command", {"command_id": c["id"], "device_id": c["device"], "action": c["action"],
                               "status": c["status"], "reason": c.get("reason"), "position_s": c.get("position_s"),
                               "item_id": c.get("item_id"), "channel_id": c.get("channel_id")},
                   user_id=c["user"])
    if c.get("key") and c["status"] in ("done", "failed", "expired"):        # what an assistant did, and how it ended (1.38.0)
        activity.tell("did", user_id=c["user"], key=c["key"], what=c["action"], ok=c["status"] == "done", when=c["at"],
                      reason=c.get("reason") or (c["status"] if c["status"] != "done" else None), device=c.get("device_name") or "",
                      item_id=c.get("item_id"), channel_id=c.get("channel_id"), ms=int((time.time() - c["at"]) * 1000),
                      detail=" ".join(str(c[k]) for k in ("language", "search", "quality", "level", "page") if c.get(k) is not None))


def _prune(now: float) -> None:
    for k in [k for k, d in _devices.items() if now - d["seen"] > DEVICE_TTL]:
        d = _devices.pop(k, None)
        if d:
            events.publish("player", {**_summary(k[1], d), "state": "gone"}, user_id=k[0])
    for cid, c in list(_commands.items()):
        if c["status"] == "queued" and now - c["at"] > COMMAND_TTL:
            c["status"] = "expired"
            _command_event(c)
        if now - c["at"] > 600:                       # the outcome stays readable for ten minutes
            _commands.pop(cid, None)


def sweep() -> None:
    """Notice devices gone quiet and commands nobody collected (the event stream calls this)."""
    with _lock:
        _prune(time.time())


@router.post("/players/beat")
def beat(body: Beat, request: Request, user: dict = Depends(auth.current_user)):
    if not DEVICE_ID.fullmatch(body.device_id):
        raise HTTPException(400, "device_id is 8–64 letters, digits, - or _")
    now = time.time()
    key = (user["id"], body.device_id)
    with _lock:
        _prune(now)
        for cid in body.running:
            c = _commands.get(cid)
            if c and c["user"] == user["id"] and c["device"] == body.device_id and c["status"] == "sent":
                c["status"] = "running"
                _command_event(c)
        for d in body.done:
            c = _commands.get(d.id)
            if c and c["user"] == user["id"] and c["device"] == body.device_id and c["status"] in ("sent", "running"):
                c["status"] = "done" if d.ok else "failed"
                c["reason"] = d.reason if (not d.ok and d.reason in REASONS) else None
                if d.ok and d.source in SOURCES:
                    c["result"] = {"source": d.source, "exact": bool(d.exact) if d.source == "online" else None,
                                   "downloads": max(0, int(d.downloads)) if d.source == "online" and d.downloads is not None else None,
                                   "release": (d.release or "")[:300] or None if d.source == "online" else None}
                    for k in ("tried", "of", "position"):
                        v = getattr(d, k)
                        if isinstance(v, int) and 0 < v <= 1000:
                            c["result"][k] = v
                if not d.ok and d.reason in ("none_left",) and isinstance(d.of, int) and 0 <= d.of <= 1000:
                    c["result"] = {"source": None, "tried": d.of, "of": d.of}
                if c["reason"] == "seats_full":
                    from .tvfind import on_now
                    c["result"] = {"source": None, "channels_on": on_now()}
                c["done_at"] = now
                if d.position_s is not None:
                    c["position_s"] = _num(d.position_s)
                _command_event(c)
        mine = [k for k in _devices if k[0] == user["id"]]
        if key not in _devices and len(mine) >= MAX_DEVICES:
            oldest = min(mine, key=lambda k: _devices[k]["seen"])
            _devices.pop(oldest, None)
        prev = _devices.get(key)
        cur = {
            "kind": body.device_kind if body.device_kind in KINDS else "pc",
            "name": " ".join(body.device_name.split())[:40],
            "item_id": body.item_id, "channel_id": body.channel_id,
            "state": body.state if body.state in STATES else "idle",
            "position_s": _num(body.position_s), "duration_s": _num(body.duration_s),
            "seen": now, "last": (prev or {}).get("last"),
            "audio": _lang(body.audio), "audio_options": _langs(body.audio_options),
            "subtitles": _lang(body.subtitles), "subtitle_options": _langs(body.subtitle_options),
            "can_skip_intro": bool(body.can_skip_intro), "has_next": bool(body.has_next),
            "volume": None if body.volume is None else round(min(1.0, max(0.0, body.volume)), 2),
            "muted": body.muted, "small": body.small,
            "quality": body.quality if body.quality in QUALITIES else None,
            "album_id": body.album_id,
            "photo_index": body.photo_index if body.album_id else None,
            "photo_count": body.photo_count if body.album_id else None,
            "paused_by": body.paused_by if body.state == "paused" and body.paused_by in PAUSED_BY else None,
        }
        _devices[key] = cur
        changed = prev is None or any(prev.get(f) != cur[f] for f in ("state", "item_id", "channel_id",
                                                                       "album_id", "name"))
        out = []
        for cid, c in _commands.items():
            if c["user"] == user["id"] and c["device"] == body.device_id and c["status"] == "queued":
                c["status"], c["sent_at"] = "sent", now
                out.append({k: c[k] for k in ("id", "action", "position_s", "item_id", "channel_id",
                                              "language", "level", "muted", "quality", "target", "page", "search", "choose", "confirm")
                            if c.get(k) is not None})
    activity.tell("beat", user_id=user["id"], device_id=body.device_id, name=cur["name"], kind=cur["kind"], agent=request.headers.get("user-agent", ""),
                  item_id=body.item_id, channel_id=body.channel_id, state=cur["state"], position=cur["position_s"] or 0, duration=cur["duration_s"] or 0,
                  logs=activity.clean_logs(body.log))
    if changed:
        events.publish("player", _summary(body.device_id, cur), user_id=user["id"])
    return {"commands": out}


def players_for(user_id: int, user: dict | None = None) -> list[dict]:
    """The caller's own devices, newest first. With a `titles` key (pass `user`), titles as well."""
    now = time.time()
    with _lock:
        _prune(now)
        rows = []
        for (uid, did), d in _devices.items():
            if uid != user_id:
                continue
            last = _commands.get(d.get("last") or "")
            rows.append({
                "device_id": did, "kind": d["kind"], "name": d["name"],
                "item_id": d["item_id"], "channel_id": d["channel_id"], "state": d["state"],
                "position_s": d["position_s"], "duration_s": d["duration_s"],
                "seen_s": round(now - d["seen"], 1),
                "last_command": None if not last else {
                    "id": last["id"], "action": last["action"], "status": last["status"],
                    "reason": last.get("reason"), "position_s": last.get("position_s"),
                    "result": dict(last["result"]) if last.get("result") else None},
                # 1.26.0
                "audio": d.get("audio"), "audio_options": d.get("audio_options") or [],
                "subtitles": d.get("subtitles"), "subtitle_options": d.get("subtitle_options") or [],
                "can_skip_intro": bool(d.get("can_skip_intro")), "has_next": bool(d.get("has_next")),
                "volume": d.get("volume"), "muted": d.get("muted"), "small": d.get("small"),
                "quality": d.get("quality"), "album_id": d.get("album_id"),
                "photo_index": d.get("photo_index"), "photo_count": d.get("photo_count"),
                "paused_by": d.get("paused_by"),        # 1.26.14
            })
    rows.sort(key=lambda r: r["seen_s"])
    from .assistant import has
    if user is None or not has(user, "titles"):
        # A release name is the film's own name ("Alien.Earth.S01E01.1080p…"): a title, so titles keys only.
        for r in rows:
            if (r["last_command"] or {}).get("result"):
                r["last_command"]["result"].pop("release", None)
    if user is not None:
        from .assistant import channel_names, describe
        if has(user, "titles"):
            names = describe([r["item_id"] for r in rows] + [r["album_id"] for r in rows], user)
            on = [c for r in rows for c in ((r["last_command"] or {}).get("result") or {}).get("channels_on") or []]
            chans = channel_names([r["channel_id"] for r in rows] + [c["channel_id"] for c in on])
            for r in rows:                             # a copy: what is kept with the command stays without names
                if on and ((r["last_command"] or {}).get("result") or {}).get("channels_on"):
                    r["last_command"]["result"]["channels_on"] = [
                        {**c, "channel_name": chans.get(c["channel_id"])} for c in r["last_command"]["result"]["channels_on"]]
            for r in rows:
                if r["item_id"] in names:
                    r.update(names[r["item_id"]])
                if r["album_id"] in names:
                    r["album_title"] = names[r["album_id"]]["title"]
                if r["channel_id"] in chans:
                    r["channel_name"] = chans[r["channel_id"]]
    return rows


def _album(item_id: int, user: dict) -> int | None:
    """A photo album this account may see, with at least one photo in it."""
    from .db import db
    with db() as con:
        row = con.execute("SELECT id, kind, library_id FROM items WHERE id = ?", (item_id,)).fetchone()
        if not row or row["kind"] != "photoalbum":
            return None
        try:
            auth.check_item_access(user, row["library_id"])
        except HTTPException:
            return None
        if not con.execute("SELECT 1 FROM items WHERE parent_id = ? AND kind = 'photo' LIMIT 1",
                           (item_id,)).fetchone():
            return None
    return row["id"]


def _channel(channel_id: int, user: dict) -> int | None:
    """A live channel this account may watch: it has a live TV library and the channel is not hidden."""
    from . import livetv
    try:
        auth.live_tv_viewer(user)
    except HTTPException:
        return None
    return channel_id if any(c["id"] == channel_id for c in livetv.channels(include_hidden=False)) else None


# 1.26.5 — the LENTA pages `open` may put on a device, and the link parameters each one reads. A page is
# shown on whatever device it is sent to: Vlad's rule is that what LENTA shows, every device shows.
# Only LENTA's own routes, so a command can never send a device anywhere else, and only parameters the
# page reads, so a mistyped one is refused here rather than silently ignored on the screen.
def page_routes() -> dict:
    from .assistant import WEB_LINK_LIBRARY
    return {"home": (), "library": WEB_LINK_LIBRARY, "item": (), "search": ("q",), "pick": ("ids",),
            "outnow": ("kind", "when", "genre", "sort", "country"), "outnow_title": (),
            "activity": ("tab", "user", "key", "range", "from", "to", "device", "kind", "how", "q")}


_PAGE = re.compile(r"#/(?:(library|item)/(\d{1,12})|(search|pick|outnow))?(?:\?(.*))?")
_OUTNOW_TITLE = re.compile(r"#/outnow/(movie|show)/(\d{1,12})")


def _page(page: str, user: dict) -> str:
    """A link checked and written out again in a fixed form: "#/library/3?year_from=1980&sort=year"."""
    from urllib.parse import parse_qsl, urlencode
    from .db import db
    t = _OUTNOW_TITLE.fullmatch(page.strip())
    if t:                                           # one title (1.27.1); since 1.30.0 any title TMDB has
        from . import outnow
        if outnow.lookup_row(t.group(1), int(t.group(2))) is None:
            raise HTTPException(404, f"TMDB has no {t.group(1)} {t.group(2)}")
        return f"#/outnow/{t.group(1)}/{int(t.group(2))}"
    a = re.fullmatch(r"#/settings/activity(?:\?(.*))?", page.strip())       # 1.38.0: everybody's activity, on the administrator's own screens
    if a and (not user["is_admin"] or (user.get("key") and "activity" not in user["key"]["scopes"])):
        raise HTTPException(403, "The activity page needs an administrator's account, and a key with the activity right")
    m = None if a else _PAGE.fullmatch(page.strip())
    if not m and not a:
        raise HTTPException(400, "page is a LENTA link: #/, #/library/<id>, #/item/<id>, #/search, #/pick, "
                                 "#/outnow, #/outnow/<movie|show>/<id> or #/settings/activity")
    name = "activity" if a else m.group(1) or m.group(3) or "home"
    query = (a.group(1) if a else m.group(4)) or ""
    allowed = page_routes()[name]
    try:
        pairs = parse_qsl(query, keep_blank_values=False, strict_parsing=bool(query), max_num_fields=12)
    except ValueError:
        raise HTTPException(400, "page has a query that cannot be read")
    keys = [k for k, _ in pairs]
    bad = sorted({k for k in keys if k not in allowed})
    if bad:
        raise HTTPException(400, f"{name} pages do not read {', '.join(bad)}"
                                 + (f" (they read {', '.join(allowed)})" if allowed else " (they take no parameters)"))
    if len(set(keys)) != len(keys):
        raise HTTPException(400, "page names a parameter twice")
    if any(len(v) > 200 or any(ord(c) < 32 for c in v) for _, v in pairs):
        raise HTTPException(400, "page has a parameter value that is too long or not text")
    if name == "outnow":
        from . import outnow
        got = dict(pairs)
        if "kind" in got and got["kind"] not in ("movie", "show"):
            raise HTTPException(400, "outnow takes kind=movie or kind=show")
        if "when" in got and got["when"] not in outnow.WHEN:
            raise HTTPException(400, "outnow takes when=out or when=soon")
        if "sort" in got and got["sort"] not in outnow.SORTS:
            raise HTTPException(400, f"outnow takes sort={' | '.join(outnow.SORTS)}")
        if "country" in got and (got["country"].lower() not in outnow.GROUPS
                                 and got["country"].upper() not in outnow.COUNTRIES):
            raise HTTPException(400, "outnow takes country=<code> | europe | america")
    if name == "pick" and pairs and not re.fullmatch(r"\d{1,12}(,\d{1,12}){0,49}", pairs[0][1]):
        raise HTTPException(400, "pick takes ids, comma-separated")
    if name in ("library", "item"):
        ident = int(m.group(2))
        with db() as con:
            if name == "library":
                row = con.execute("SELECT id FROM libraries WHERE id = ?", (ident,)).fetchone()
                lib = row["id"] if row else None
            else:
                row = con.execute("SELECT library_id FROM items WHERE id = ?", (ident,)).fetchone()
                lib = row["library_id"] if row else None
        ok = lib is not None
        if ok:
            try:
                auth.check_item_access(user, lib)
            except HTTPException:
                ok = False
        if not ok:                                  # missing and forbidden look the same, as elsewhere
            raise HTTPException(404, f"No {name} {ident} for this account")
        path = f"#/{name}/{ident}"
    else:
        path = {"home": "#/", "activity": "#/settings/activity"}.get(name, f"#/{name}")
    if name == "activity" and "user" in keys:       # by number or by name, as an assistant hears it
        said = dict(pairs)["user"].casefold()
        with db() as con:
            uid = next((r["id"] for r in con.execute("SELECT id, username FROM users") if said in (str(r["id"]), r["username"].casefold())), None)
        if uid is None:
            raise HTTPException(404, "No user is called that")
        pairs = [(k, str(uid) if k == "user" else v) for k, v in pairs]
    return path + (f"?{urlencode(pairs, safe=',')}" if pairs else "")


@router.post("/players/{device_id}/command")
def command(device_id: str, body: Command, user: dict = Depends(auth.current_user)):
    if body.action not in ACTIONS:
        raise HTTPException(400, f"action is one of: {', '.join(ACTIONS)}")
    if body.action == "seek" and (body.position_s is None or body.position_s < 0):
        raise HTTPException(400, "seek needs position_s")
    if body.confirm and (body.action != "open" or body.channel_id is None):
        raise HTTPException(400, "confirm is for open with channel_id")
    fields: dict = {"position_s": _num(body.position_s) if body.position_s is not None else None}
    if body.action == "open":
        if sum(x is not None for x in (body.item_id, body.channel_id, body.page)) != 1:
            raise HTTPException(400, "open needs one of item_id, channel_id or page")
        if body.page is not None:
            fields.update(page=_page(body.page, user), target="page", position_s=None)
        elif body.channel_id is not None:
            cid = _channel(body.channel_id, user)
            if cid is None:
                raise HTTPException(404, "Not playable")
            fields.update(channel_id=cid, target="channel", position_s=None)
            if body.confirm:
                fields["confirm"] = True
        elif (album := _album(body.item_id, user)) is not None:
            fields.update(item_id=album, target="photos", position_s=None)
        else:
            # The same question `/playable` answers: may this account play it, and what is played. A show
            # opens its next episode. Missing and forbidden look the same, as they do there.
            from .find import playable
            p = playable(body.item_id, user)
            if not p["playable"]:
                raise HTTPException(404, "Not playable")
            fields.update(item_id=p["item_id"], target="item")
    if body.search is not None and (body.action != "subtitles" or body.search not in SEARCHES
                                    or (body.language or "").strip().lower() == "off"):
        raise HTTPException(400, "search is for subtitles in a language: \"online\", \"next\" or \"previous\"")
    if body.choose is not None and (body.action != "subtitles" or body.search is not None
                                    or not 1 <= body.choose <= CHOOSE_MAX
                                    or (body.language or "").strip().lower() in ("", "off")):
        raise HTTPException(400, f"choose is a number from 1 to {CHOOSE_MAX}, for subtitles in a language, without search")
    if body.action in ("subtitles", "audio"):
        lang = (body.language or "").strip()
        if body.action == "subtitles" and lang.lower() == "off":
            fields["language"] = "off"
        elif _lang(lang):
            # 1.26.7: written the way the page writes it ("BG", "bul" → "bg"), because the page compares
            # codes as they are and the server's notion of "the same language" did not reach it.
            from .languages import normalize
            fields["language"] = normalize(lang)
            if body.search:
                fields["search"] = body.search
            if body.choose is not None:
                fields["choose"] = body.choose
        else:
            raise HTTPException(400, f"{body.action} needs language, a code such as bg or en"
                                     + (", or off" if body.action == "subtitles" else ""))
    elif body.action == "volume":
        if body.level is None or not 0 <= body.level <= 1:
            raise HTTPException(400, "volume needs level, from 0 to 1")
        fields["level"] = round(body.level, 2)
    elif body.action == "mute":
        if body.muted is None:
            raise HTTPException(400, "mute needs muted: true or false")
        fields["muted"] = body.muted
    elif body.action == "quality":
        if body.quality not in QUALITIES:
            raise HTTPException(400, f"quality is one of: {', '.join(QUALITIES)}")
        fields["quality"] = body.quality
    now = time.time()
    with _lock:
        _prune(now)
        dev = _devices.get((user["id"], device_id))
        if not dev:
            raise HTTPException(404, "That device is not connected")
        cid = secrets.token_urlsafe(9)
        _commands[cid] = {"id": cid, "user": user["id"], "device": device_id, "action": body.action, "key": user.get("key"), "device_name": dev["name"],
                          **fields, "status": "queued", "at": now}
        dev["last"] = cid
        queued = dict(_commands[cid])
    if user.get("key") and body.action == "open" and fields.get("target") in ("item", "channel"):
        activity.tell("asks", user_id=user["id"], device_id=device_id, target=(fields.get("item_id"), fields.get("channel_id")), key=user["key"])
    elif user.get("key") and body.action in ("next", "previous"):
        activity.tell("asks", user_id=user["id"], device_id=device_id, target=None, key=user["key"])
    # The page listening on the event stream checks in the moment it hears this (remote.js), instead of
    # at its next beat. The beat stays the way the command is delivered: this only says "now".
    _command_event(queued)
    return {"command_id": cid, "device_id": device_id, "action": body.action}
