"""Television from the internet, where this server is the only thing in the house the provider ever meets (1.36.0).

A provider hands out a playlist. Any player could read it, and then every television, phone and computer in the house
would be known to the provider by what it says about itself. So here no device is given anything of theirs: not the
address of a channel, not the address of a logo, not the address of the guide. LENTA reads the list, fetches the logos
and the guide, takes the channel in, and the devices watch LENTA, exactly as they do with a tuner.

What the provider sees is one viewer: FFmpeg, under its own name, at the house's public address.

Two things about these lists shape the rest. The address of a channel may be good for one opening only, and stops being
good when the list is read again; so the list is read afresh each time a channel is opened, and never while another
channel from the same list is on. And that is why one list shows one channel at a time: a source may be given several
addresses (a provider that allows four devices hands out four), and each is a seat for one more channel.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from xml.parsers import expat

from . import epg, logos, logs, safefetch
from .config import FFMPEG
from .db import db, get_setting, set_setting

log = logs.get("iptv")

LIST_MAX = 32_000_000            # a 200,000-channel M3U is about 20 MB; past this it is not a playlist
GUIDE_MAX = 80_000_000           # as sent, usually compressed
GUIDE_MAX_OPEN = 600_000_000     # unpacked: a small file that unpacks for ever is a way to fill a machine
GUIDE_EVERY = 12 * 3600
LIST_EVERY = 24 * 3600

ANY_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s'\"<>]+", re.I)


class ProviderError(Exception):
    """Something to tell the viewer in plain words. Never carries an address: an address is the password."""


_agent = ""


def agent() -> str:
    """The name every request goes out under: FFmpeg's own. It is FFmpeg that plays the channel, and some providers
    want the list and the channel asked for by the same player. It says nothing about LENTA or this house."""
    global _agent
    if not _agent:
        try:
            said = subprocess.run([FFMPEG, "-version"], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            said = ""
        v = re.search(r"libavformat\s+(\d+)\.\s*(\d+)\.\s*(\d+)", said)
        _agent = "Lavf/" + ".".join(v.groups()) if v else "Lavf"
    return _agent


def mask(text: str) -> str:
    """The same words without any address: what is in a log or on a page can be photographed and passed on."""
    return ANY_URL.sub("(address)", str(text or ""))


def host(url: str) -> str:
    try:
        return urllib.parse.urlsplit(url).hostname or ""
    except ValueError:
        return ""


def addresses(cfg: dict) -> list[str]:
    """The lists of this source: one, or as many as the provider allows devices."""
    return list(dict.fromkeys(u for u in [cfg.get("url"), *(cfg.get("more") or [])] if u))


def public(cfg: dict) -> dict:
    """What a page may be told about a playlist: which provider, how many addresses, never the addresses."""
    return {"host": host(cfg.get("url") or ""), "url": f"{host(cfg.get('url') or '')}/…", "seats": len(addresses(cfg)),
            "servers": cfg.get("servers") or [], "guide": bool(cfg.get("guide")), "passthrough": bool(cfg.get("passthrough"))}


def _private(cfg: dict) -> bool:
    """A list on this network may name channels on this network; one from the internet may not aim LENTA at the house."""
    try:
        safefetch.check(cfg.get("url") or "")
        return False
    except safefetch.Blocked:
        return True


def fetch(url: str, *, private: bool, limit: int, timeout: int = 30) -> bytes:
    try:
        return safefetch.get(url, allow_private=private, limit=limit, timeout=timeout, headers={"User-Agent": agent()})[0]
    except safefetch.Blocked as ex:
        raise ProviderError(mask(ex)) from ex
    except urllib.error.HTTPError as ex:
        if ex.code in (401, 403):
            raise ProviderError(f"The provider refused the address (error {ex.code}). Is the subscription active, and is this the newest address it gave you?") from ex
        raise ProviderError(f"The provider answered with an error ({ex.code}).") from ex
    except (urllib.error.URLError, OSError, ValueError) as ex:
        raise ProviderError(f"The provider could not be reached ({mask(getattr(ex, 'reason', None) or ex)}).") from ex


# ---------------------------------------------------------------- the list
def parse(text: str) -> tuple[list[dict], str]:
    """The channels of an #EXTM3U list, and where its guide is if it says so."""
    out, pending, guide, seen, whole = [], None, "", {}, {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTM3U"):
            a = dict(re.findall(r'([\w-]+)="([^"]*)"', line))
            guide = (a.get("x-tvg-url") or a.get("url-tvg") or "").split(",")[0].strip()
            whole = {k: v for k, v in a.items() if k.startswith("catchup")}        # some say it once, for every channel
        elif line.upper().startswith("#EXTINF"):
            a = dict(re.findall(r'([\w-]+)="([^"]*)"', line))
            bare = re.sub(r'[\w-]+="[^"]*"', "", line)          # a comma inside quotes is not the one before the name
            name = bare.split(",", 1)[1].strip() if "," in bare else ""
            pending = {"name": name or a.get("tvg-name") or "Channel", "logo": a.get("tvg-logo") or None,
                       "group": a.get("group-title") or "", "guide": a.get("tvg-id") or a.get("tvg-name") or name,
                       "number": int(a["tvg-chno"]) if a.get("tvg-chno", "").isdigit() else None, "back": _back({**whole, **a})}
        elif line.startswith("#"):
            continue
        else:
            ch = pending or {"name": line.split("?")[0].rsplit("/", 1)[-1] or "Channel", "logo": None, "group": "", "guide": "", "number": None}
            pending = None
            # The guide's name for a channel is often shared by its HD and its SD, so on its own it is not an identity.
            uid = f"{ch['guide']}|{ch['name']}"
            seen[uid] = seen.get(uid, 0) + 1
            ch["uid"] = uid if seen[uid] == 1 else f"{uid}|{seen[uid]}"
            ch["url"] = line
            out.append(ch)
    return out, guide


# ---------------------------------------------------------------- going back in time (1.40.0)
HOLE = re.compile(r"\$?\{([^{}]*)\}")
BACK_PIECE = 3600                # seconds of the past asked for at once: what a player asks for, and what was tried on the provider


def _back(a: dict) -> dict | None:
    """What a list says about a channel that can be watched back: for how many hours, and how its past is asked for."""
    how, src = (a.get("catchup") or a.get("catchup-type") or "").strip().lower(), a.get("catchup-source", "").strip()
    days = next((float(v) for v in (a.get("catchup-days"), a.get("tvg-rec"), a.get("timeshift")) if v and re.fullmatch(r"\d{1,3}(\.\d+)?", v)), 1.0)
    if days <= 0 or not (src and how in ("", "default", "append") or how in ("shift", "timeshift")):
        return None
    return {"hours": days * 24, "how": how or "default", "src": src}


def _fill(template: str, start: int, now: int, long: int) -> str:
    """The moment written into the provider's own pattern, in any of the ways these are written."""
    d = datetime.fromtimestamp(start)
    say = {"utc": start, "start": start, "timestamp_start": start, "utcend": start + long, "end": start + long, "lutc": now, "now": now, "timestamp": now,
           "offset": now - start, "duration": long, **{k: d.strftime("%" + k) for k in "YmdHMS"}}
    return HOLE.sub(lambda m: str(say.get(m[1].split(":")[0], m[0])), template)


def past(source: dict, uid: str, address: str, start: float, long: int = BACK_PIECE) -> str:
    """Where this channel's past is, from this moment on. The key in it lives no longer than the channel's own, so the list
    is read afresh for it too."""
    found = next((c for c in read(source, address) if c["uid"] == uid), None) if source["kind"] != "xtream" else None
    b = found and found.get("back")
    if not b:
        raise ProviderError("The provider does not let this channel be watched back.")
    start, now, url = int(start), int(time.time()), found["url"]
    more = f"?utc={start}&lutc={now}" if b["how"] in ("shift", "timeshift") else _fill(b["src"], start, now, long)
    if "://" not in more:
        more = url + ("&" + more[1:] if more.startswith("?") and "?" in url else more)
    try:
        safefetch.check(more, allow_private=_private(source["config"]))
    except safefetch.Blocked as ex:
        raise ProviderError(f"LENTA will not open this channel's address: {mask(ex)}") from ex
    return more


ADULT = re.compile(r"възрастни|adult|\bxxx\b|\b18\s*\+", re.I)
SLOW = re.compile(r"ниска скорост|\bLQ\b", re.I)
TEST = re.compile(r"\btest\b", re.I)
QUALITY = [(re.compile(p, re.I), rank) for p, rank in ((r"\b(4k|uhd|8k)\b", 1), (r"\b(fhd|full ?hd)\b", 4), (r"\bhd\b", 3))]
NAMES = {"nationalgeographic": "natgeo"}
MARKS = re.compile(r"\b(4k|uhd|8k|fhd|full ?hd|hd|sd|hevc|h\.?265|h\.?264|50p|25p)\b", re.I)
TV_WORD = re.compile(r"\b(tv|тв)\b", re.I)


def _same(name: str) -> str:
    """A name with its quality taken off, so that "Nova" and "Нова HD" are one channel. Glued: "Movie Star", "Moviestar"."""
    plain = MARKS.sub(" ", name)
    k = re.sub(r"[^a-z0-9+]+", "", logos.transliterate(TV_WORD.sub(" ", plain)).lower())
    if not k or k.isdigit():
        k = re.sub(r"[^a-z0-9+]+", "", logos.transliterate(plain).lower())
    return NAMES.get(k, k) or name


def _rank(name: str) -> tuple:
    q = next((r for rx, r in QUALITY if rx.search(name)), 2)       # nothing said is SD: better than 4K, which few sets here can show
    return q, "50p" in name.lower()


def arrange(found: list[dict]) -> None:
    """Which channels to show and in which order, the first time a list is read. Everything stays in Settings, where any of
    it can be shown: this only decides what somebody sees who has changed nothing.

    Shown once: the best quality a television here can take (Full HD, then HD, then ordinary, then 4K). Hidden: the
    copies for slow lines, the adult channels, and the ones the provider itself calls a test.
    """
    groups: dict[str, list[dict]] = {}
    for ch in found:
        ch["hidden"] = bool(ADULT.search(ch["group"]) or ADULT.search(ch["name"]) or SLOW.search(ch["group"]) or SLOW.search(ch["name"])
                            or TEST.search(ch["name"]))
        if not ch["hidden"]:
            groups.setdefault(_same(ch["name"]), []).append(ch)
    for k in [k for k in groups if k.endswith("channel") and k[:-7] in groups]:
        if not any(TV_WORD.search(c["name"]) for c in groups[k[:-7]]):          # "Travel TV" is not "Travel Channel"
            groups[k[:-7]] = sorted(groups.pop(k) + groups[k[:-7]], key=found.index)
    place = {}
    for same in groups.values():
        best = max(same, key=lambda c: (_rank(c["name"]), -found.index(c)))
        place[id(best)] = min(found.index(c) for c in same)        # where the provider put the channel, whichever copy it is
        for c in same:
            c["hidden"] = c is not best
    if not any(c["number"] is not None for c in found):
        for n, c in enumerate(sorted((c for c in found if not c["hidden"]), key=lambda c: place[id(c)]), 1):
            c["number"] = n


def read(source: dict, address: str = "") -> list[dict]:
    """The channels of this source, straight from the provider."""
    cfg = source["config"]
    if source["kind"] == "xtream":
        base = cfg["url"].rstrip("/")
        who = f"username={urllib.parse.quote(cfg['username'])}&password={urllib.parse.quote(cfg['password'])}"
        try:
            items = json.loads(fetch(f"{base}/player_api.php?{who}&action=get_live_streams", private=True, limit=LIST_MAX))
        except ValueError as ex:
            raise ProviderError("The provider's answer was not a channel list.") from ex
        cfg.setdefault("guide", f"{base}/xmltv.php?{who}")
        return [{"uid": str(it["stream_id"]), "name": it.get("name") or f"Channel {it['stream_id']}", "logo": it.get("stream_icon") or None,
                 "group": "", "guide": it.get("epg_channel_id") or "", "number": int(it["num"]) if str(it.get("num", "")).isdigit() else None,
                 "url": f"{base}/live/{cfg['username']}/{cfg['password']}/{it['stream_id']}.ts"} for it in items if isinstance(it, dict) and it.get("stream_id")]
    address = address or cfg["url"]
    found, guide = parse(fetch(address, private=True, limit=LIST_MAX).decode("utf-8", "replace"))
    if guide:
        cfg["guide"] = guide
    elif not cfg.get("guide"):
        # One provider says where its guide is on a page rather than in the list: the same address with an x for the m.
        t = re.match(r"(https?://[^/]*\btivi\.bg)/m/([^/?]+)", cfg["url"])
        if t:
            cfg["guide"] = f"{t[1]}/x/{t[2]}"
    return found


def save(source: dict, found: list[dict]) -> int:
    """Write a list down. A channel already known keeps what was decided about it: its number, whether it is shown, its logo."""
    sid, now = source["id"], time.time()
    with db() as con:
        have = {r["uid"]: dict(r) for r in con.execute("SELECT * FROM tv_channels WHERE source_id = ?", (sid,))}
    arrange(found)
    top = max((c["number"] or 0 for c in have.values()), default=0)
    keep = set()
    with db() as con:
        for ch in found:
            old, keep = have.get(ch["uid"]), keep | {ch["uid"]}
            # How far back it goes, never how: that is an address too, and it is read afresh when it is wanted.
            tune = {"url": ch["url"], "guide": ch["guide"], "art": ch["logo"] or "", "back": round((ch.get("back") or {}).get("hours") or 0)}
            if old:
                was = json.loads(old["tune"] or "{}")
                tune.update({k: was[k] for k in ("video", "convert") if was.get(k)})
                con.execute("UPDATE tv_channels SET name = ?, provider = ?, tune = ?, last_seen = ? WHERE id = ?",
                            (ch["name"], ch["group"] or source["name"], json.dumps(tune), now, old["id"]))
                continue
            number = ch["number"]
            if have and number is not None and not ch["hidden"]:
                top += 1
                number = top                               # new on the list since: after the ones people already know by number
            con.execute("INSERT INTO tv_channels(source_id, uid, name, number, provider, kind, logo, tune, scrambled, hidden, last_seen) "
                        "VALUES (?,?,?,?,?,?,NULL,?,0,?,?)", (sid, ch["uid"], ch["name"], None if ch["hidden"] else number,
                                                             ch["group"] or source["name"], ch.get("kind") or "tv", json.dumps(tune), int(ch["hidden"]), now))
        gone = [u for u in have if u not in keep]
        if gone and len(found) >= len(have) / 2:           # half a list is a provider having a bad day, not a hundred channels closing down
            con.executemany("DELETE FROM tv_channels WHERE source_id = ? AND uid = ?", [(sid, u) for u in gone])
        servers = sorted({h for h in (host(u) for u in [*addresses(source["config"]), source["config"].get("guide") or "",
                                                        *(c["url"] for c in found), *(c["logo"] or "" for c in found)]) if h})
        source["config"]["servers"] = servers[:60]
        source["config"]["back"] = 1                       # read by a LENTA that knows of going back (1.40.0)
        con.execute("UPDATE tv_sources SET config = ? WHERE id = ?", (json.dumps(source["config"]), sid))
        return con.execute("SELECT COUNT(*) FROM tv_channels WHERE source_id = ?", (sid,)).fetchone()[0]


def fresh(source: dict, uid: str, address: str) -> str:
    """Where this channel is right now. The list is read again: an address in an older copy may have been used up."""
    if source["kind"] == "xtream":
        found = None
    else:
        found = next((c for c in read(source, address) if c["uid"] == uid), None)
        if not found:
            raise ProviderError("The provider no longer has this channel on its list. Read the list again in Settings › Live TV.")
    url = found["url"] if found else ""
    if not url:
        with db() as con:
            row = con.execute("SELECT tune FROM tv_channels WHERE source_id = ? AND uid = ?", (source["id"], uid)).fetchone()
        url = json.loads(row["tune"] or "{}").get("url", "") if row else ""
    try:
        safefetch.check(url, allow_private=_private(source["config"]))      # the address came out of somebody else's answer
    except safefetch.Blocked as ex:
        raise ProviderError(f"LENTA will not open this channel's address: {mask(ex)}") from ex
    return url


def remember_video(channel_id: int, codec: str) -> None:
    """What the picture turned out to be, so that a channel that has to be converted is converted at once next time."""
    with db() as con:
        row = con.execute("SELECT tune FROM tv_channels WHERE id = ?", (channel_id,)).fetchone()
        if row:
            tune = json.loads(row["tune"] or "{}")
            if tune.get("video") != codec:
                tune["video"] = codec
                con.execute("UPDATE tv_channels SET tune = ? WHERE id = ?", (json.dumps(tune), channel_id))


def remember_convert(channel_id: int) -> None:
    """This channel is converted from now on: a screen here could not show its picture as it comes."""
    with db() as con:
        row = con.execute("SELECT tune FROM tv_channels WHERE id = ?", (channel_id,)).fetchone()
        if row:
            con.execute("UPDATE tv_channels SET tune = ? WHERE id = ?", (json.dumps({**json.loads(row["tune"] or "{}"), "convert": round(time.time())}), channel_id))


# ---------------------------------------------------------------- the logos
def fetch_logos(source: dict) -> int:
    """Bring the logos home, a few at a time. A channel without one yet gets the picture LENTA draws from its name."""
    sid, private = source["id"], _private(source["config"])
    with db() as con:
        rows = [(r["id"], r["name"], json.loads(r["tune"] or "{}").get("art") or "", r["provider"] or "")
                for r in con.execute("SELECT id, name, tune, provider, logo FROM tv_channels WHERE source_id = ? AND COALESCE(logo, '') = ''", (sid,))]
    wanted = [r for r in rows if r[2].startswith(("http://", "https://")) and not ADULT.search(r[3])]

    def one(row):
        try:
            got = logos.picture(fetch(row[2], private=private, limit=2_000_000, timeout=20), row[2])
            return logos.save(row[1], *got) if got else ""
        except (ProviderError, OSError):
            return ""
    n = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row, path in zip(wanted, pool.map(one, wanted)):
            if path:
                n += 1
                with db() as con:
                    con.execute("UPDATE tv_channels SET logo = ? WHERE id = ?", (path, row[0]))
    if wanted:
        log.info("%s: %d of %d logos fetched", source["name"], n, len(wanted))
    return n


# ---------------------------------------------------------------- the guide
def _when(text: str) -> float:
    m = re.match(r"(\d{12})(\d\d)?\s*([+-]\d{4})?", text or "")
    if not m:
        return 0.0
    try:
        t = datetime.strptime(m[1] + (m[2] or "00"), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:                      # "00000000000000" on one programme: that one is left out, not the whole guide (1.38.4)
        return 0.0
    if m[3]:
        t -= timedelta(hours=int(m[3][:3]), minutes=int(m[3][0] + m[3][3:]))
    return t.timestamp()


def _unpack(data: bytes):
    if data[:2] != b"\x1f\x8b":
        for i in range(0, len(data), 1 << 20):
            yield data[i:i + (1 << 20)]
        return
    d, total = zlib.decompressobj(wbits=31), 0
    while data:
        piece = d.decompress(data, 1 << 20)
        total += len(piece)
        if total > GUIDE_MAX_OPEN:
            raise ProviderError("The guide is too large to be one.")
        yield piece
        data = d.unconsumed_tail or (d.unused_data if d.eof else b"")
        if d.eof and data[:2] == b"\x1f\x8b":
            d = zlib.decompressobj(wbits=31)
        elif d.eof or not piece:
            break


def parse_guide(data: bytes, wanted: set[str], count: dict | None = None) -> dict[str, list[dict]]:
    """An XMLTV guide, only the channels asked for. The parser is given no way to fetch or expand anything: a document that
    declares an entity is refused, because that is how an XML file reads the reader's own files or fills its memory."""
    p, out, cur, field = expat.ParserCreate(), {}, None, None
    now, count = time.time(), count if count is not None else {}
    count.update({"all": 0, "wanted": 0, "undated": 0})

    def refuse(*_a):
        raise ProviderError("The guide is not a plain XMLTV file.")

    def start(tag, a):
        nonlocal cur, field
        if tag == "programme":
            cur = None
            count["all"] += 1
            if a.get("channel") in wanted:
                s, e = _when(a.get("start", "")), _when(a.get("stop", ""))
                count["wanted"] += 1
                count["undated"] += not s
                if s and now - epg.KEEP_PAST < s < now + epg.KEEP_AHEAD:
                    cur = {"id": a["channel"], "start": s, "stop": e, "title": "", "sub-title": "", "desc": "", "category": ""}
        elif cur is not None and tag in ("title", "sub-title", "desc", "category") and not cur[tag]:
            field = tag

    def text(t):
        if cur is not None and field and len(cur[field]) < 3000:
            cur[field] += t

    def end(tag):
        nonlocal cur, field
        if tag == "programme" and cur is not None:
            if cur["title"].strip():
                out.setdefault(cur["id"], []).append(cur)
            cur = None
        elif tag == field:
            field = None
    p.buffer_text = True
    p.StartElementHandler, p.CharacterDataHandler, p.EndElementHandler = start, text, end
    p.EntityDeclHandler = p.UnparsedEntityDeclHandler = p.ExternalEntityRefHandler = refuse
    try:
        for piece in _unpack(data):
            p.Parse(piece, False)
        p.Parse(b"", True)
    except (expat.ExpatError, zlib.error) as ex:
        raise ProviderError(f"The guide could not be read ({ex}).") from ex
    return out


def fetch_guide(source: dict) -> int:
    """The programmes of every channel shown, in place of what was known about the days ahead. An answer with nothing in it
    is a failure like any other: what was known stays, and it is asked for again soon."""
    sid, cfg = source["id"], source["config"]
    if not cfg.get("guide"):
        return 0
    with db() as con:
        ch = [(r["uid"], json.loads(r["tune"] or "{}").get("guide") or "") for r in
              con.execute("SELECT uid, tune FROM tv_channels WHERE source_id = ? AND hidden = 0", (sid,))]
    # The list may name another machine for its guide, and that name came from the provider.
    data = fetch(cfg["guide"], private=_private(cfg), limit=GUIDE_MAX, timeout=90)
    count: dict = {}
    found = parse_guide(data, {g for _, g in ch if g}, count)
    now, n = time.time(), 0
    for uid, g in ch:
        shows = sorted(found.get(g) or [], key=lambda e: e["start"])
        rows = []
        for i, e in enumerate(shows):
            stop = e["stop"] if e["stop"] > e["start"] else shows[i + 1]["start"] if i + 1 < len(shows) else e["start"] + 1800
            rows.append((sid, uid, int(e["start"]) // 60, e["start"], stop, e["title"].strip(), e["sub-title"].strip(), e["desc"].strip(),
                         e["category"].strip(), "", now))
        if rows:
            n += len(rows)
            with db() as con:
                # What has been on stays, where the new guide begins later: it can be watched back (1.40.0).
                con.execute("DELETE FROM tv_programmes WHERE source_id = ? AND uid = ? AND stop > ?", (sid, uid, rows[0][3]))
                con.executemany(epg._INSERT, rows)
    if not n:
        raise ProviderError("The provider sent an empty guide." if not count["all"] else
                            "The guide the provider sent has nothing for the channels shown." if not count["wanted"] else
                            "The guide the provider sent is out of date.")
    last = max(e["start"] for shows in found.values() for e in shows)
    log.info("%s: guide with %d programmes on %d channels, until %s%s", source["name"], n, sum(1 for _, g in ch if found.get(g)),
             time.strftime("%d %b %H:%M", time.localtime(last)), f" ({count['undated']} without a date left out)" if count["undated"] else "")
    return n


# ---------------------------------------------------------------- quietly, in the background
_work = threading.Lock()
_STATE = "livetv_guide_state"
AGAIN, AGAIN_MAX = 1800, 4 * 3600         # after a failure: half an hour, then an hour, two, four


def _states() -> dict:
    try:
        d = json.loads(get_setting(_STATE) or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def guide_state(sid: int) -> dict:
    """When the guide was last asked for, when it last came, why it did not, and when it is asked for again. Kept in the
    database: every start of LENTA used to ask again, and a provider may answer that with nothing (28 Dec 2026)."""
    return {"at": 0, "ok": 0, "why": "", "tries": 0, "next": 0, **(_states().get(str(sid)) or {})}


def _note(sid: int, **k) -> None:
    d = _states()
    d[str(sid)] = {**guide_state(sid), **k}
    set_setting(_STATE, json.dumps(d))


def extras(source: dict) -> None:
    """The logos and the guide: after a list is read, and the guide twice a day. A failure costs nothing but the thing itself."""
    sid = source["id"]
    with _work:
        try:
            fetch_logos(source)
        except Exception as ex:                                    # noqa: BLE001 - never worth stopping for
            log.warning("%s: logos: %s", source["name"], mask(ex))
        now = time.time()
        try:
            fetch_guide(source)
            _note(sid, at=now, ok=now, why="", tries=0, next=now + GUIDE_EVERY)
        except Exception as ex:                                    # noqa: BLE001
            log.warning("%s: guide: %s", source["name"], mask(ex))
            tries = guide_state(sid)["tries"] + 1
            _note(sid, at=now, why=mask(ex) if isinstance(ex, ProviderError) else "The guide the provider sent could not be read.",
                  tries=tries, next=now + min(AGAIN * 2 ** min(tries - 1, 10), AGAIN_MAX))


def due(source: dict) -> bool:
    return time.time() > guide_state(source["id"])["next"]


def postpone(sid: int) -> None:
    """The list is being read and the guide comes after it. If the list does not come either, that is not tried every minute."""
    _note(sid, next=time.time() + AGAIN)


def forget(sid: int) -> None:
    d = _states()
    if d.pop(str(sid), None) is not None:
        set_setting(_STATE, json.dumps(d))
