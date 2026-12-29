"""Live TV as somebody asks for it aloud (1.37.0): a channel by how its name sounds, a word in the guide, and whether
another channel can be on at all. Asked for by Vlad on 27 Dec 2026, for Jarvis: "start build all of them".

Nothing here comes from TMDB: a channel's name is the provider's or Vlad's own, the guide is the broadcaster's. And nothing
here names the provider's addresses — how many there are is said, what they are never is.
"""
from __future__ import annotations

import re
import time
from difflib import SequenceMatcher

from .db import db

# ---------------------------------------------------------------- a channel by its sound
# Most channels are written in Latin letters and nearly all are said in Bulgarian: „Макс Спорт едно" for Max Sport 1 HD,
# „ейч би о" for HBO. Of 29 names said the way Vlad may say them, /api/find found 11 (27 Dec). It still answers first, and
# whatever it is sure of stands; this is asked only when it found nothing or could not choose.
QUALITY = {"hd", "fhd", "uhd", "sd", "4k", "8k", "lq", "hevc"}
# Said or left out as it comes: "Discovery" and "Discovery Channel" are one, "Fashion TV" is "Fashion".
LOOSE = {"tv", "тв", "channel", "ченъл", "ченел", "канал", "телевизия", "тиви"}
SPELT = {"еич": "h"}                                   # the one letter whose name does not sound of it (й is folded to и)
SAID = {"national geographic": "natgeo", "нешънъл джиографик": "natgeo", "нашънъл джиографик": "natgeo", "си ен ен": "cnn",
        "ти ел си": "tlc", "тлц": "tlc", "тлс": "tlc"}


def _parts(text: str) -> list[str]:
    from .find import FILLER, NUMBER_WORDS, _fold
    text = f" {_fold(text)} "
    for a, b in SAID.items():
        text = text.replace(f" {a} ", f" {b} ")
    words = [w for w in text.split() if w not in QUALITY]
    words = [p for w in words for p in re.findall(r"\d+|[^\W\d]+", w)]           # "БНТ1" is "БНТ 1"
    return [str(NUMBER_WORDS.get(w, w)) for w in words if w not in FILLER or w in ("a",)]


def _sounds(word: str) -> set[str]:
    """The consonants of a word, however it is spelt. "eu" is said „ев" (Eurosport) and „ю" (Euronews): both."""
    from .find import sound_key
    if word.isdigit():
        return {word}
    word = SPELT.get(word, word).replace("wh", "w").replace("ture", "tcher").replace("zz", "ts")
    return {sound_key(w).lstrip("_").replace("Z", "S").replace("z", "s") for w in {word, word.replace("eu", "ev")}}


def _keys(words: list[str]) -> set[str]:
    """The whole name in one piece, so that „кино нова" is KinoNova and „би ти ви" is bTV."""
    out = {""}
    for w in words:
        out = {a + b for a in out for b in _sounds(w)}
    return out - {""}


def _fits(said: list[str], name: list[str]) -> int:
    """How well a name fits what was said: 5 is the whole name, 1 is words of it, 0 is not at all."""
    if _keys(said) & _keys(name):
        return 5
    s, n = [w for w in said if w not in LOOSE], [w for w in name if w not in LOOSE]
    if not s or not n:
        return 0
    if _keys(s) & _keys(n):
        return 4
    if max(map(len, _keys(s)), default=0) > 2:         # „БНТ" is БНТ 1, and "Eurosport 1" is Eurosport
        if not any(w.isdigit() for w in s) and _keys([*s, "1"]) & _keys(n):
            return 3
        if s[-1] == "1" and not any(w.isdigit() for w in n) and _keys(s[:-1]) & _keys(n):
            return 3
    if [w for w in s if w.isdigit()] != [w for w in n if w.isdigit()]:
        return 0                                       # "Max Sport 2" is no answer to „Макс Спорт 1"
    left = [_sounds(w) for w in n]
    ways = [_sounds(w) for w in s]
    if max((len(k) for w in ways for k in w), default=0) < 2:
        return 0                                       # one consonant is in every other name
    taken = []
    for w in ways:
        hit = next((i for i, x in enumerate(left) if i not in taken and w & x), None)
        if hit is None:
            return 0
        taken.append(hit)
    begins = taken == list(range(len(s)))
    # One word of a longer name says little: from the middle of it, or with only two consonants, it has to be spelt like it
    # as well. „тенис" is not BG DNES, and „кино" is not CNN International.
    if len(s) == 1 and (not begins or max(map(len, ways[0])) < 3) and _near(s[0], n[taken[0]]) < 0.8:
        return 0
    return 2 if begins else 1


def _near(a: str, b: str) -> float:
    from .logos import transliterate
    return SequenceMatcher(None, transliterate(a).lower(), transliterate(b).lower()).ratio()


def by_sound(q: str, rows: list[dict]) -> tuple[int | None, list[int]]:
    """(the channel, the ones it could be). One of the two is empty, or both."""
    said = _parts(q)
    if not said:
        return None, []
    scored = [(f, c) for c in rows if (f := _fits(said, _parts(c["name"])))]
    if not scored:
        if len(said) == 2 and said[0] in LOOSE and said[1].isdigit():             # „канал 33": the number on the remote
            hit = [c["id"] for c in rows if c.get("number") == int(said[1])]
            return (hit[0], []) if len(hit) == 1 else (None, hit)
        return None, []
    top = max(f for f, _ in scored)
    best = [c for f, c in scored if f == top]
    if len(best) > 1 and top >= 4:                     # two names of the same consonants: the one spelt more like it, if it plainly is
        near = sorted(((_near(" ".join(said), " ".join(_parts(c["name"]))), c["id"], c) for c in best), reverse=True)
        if near[0][0] - near[1][0] >= 0.15:
            best = [near[0][2]]
    if len(best) == 1:
        return best[0]["id"], []
    return None, [c["id"] for c in best][:20]


# ---------------------------------------------------------------- a word in the guide
HOURS_MAX = 168
LIMIT_MAX = 100
WORDS_MAX = 10


def _wanted(q: str) -> list[re.Pattern]:
    """What to look for: phrases separated by commas, any of which will do. A phrase begins at the beginning of a word, so
    „бокс" is in „Боксът тази вечер"; one of three letters or fewer has to be the whole word (UFC, ММА)."""
    phrases = [" ".join(p.split()) for p in q.split(",")]
    return [re.compile(rf"(?<!\w){re.escape(p)}{'' if len(p) > 3 else chr(92) + 'b'}", re.I) for p in dict.fromkeys(phrases) if p][:WORDS_MAX]


def guide_search(rows: list[dict], q: str, start: float, hours: float, limit: int) -> dict:
    """The programmes on these channels that say one of these things, those that say it in their title first."""
    wanted, stop, now = _wanted(q), start + hours * 3600, time.time()
    channel = {(c["source_id"], c["uid"]): c for c in rows}
    found: list[tuple] = []
    until = 0.0
    with db() as con:
        for sid in {c["source_id"] for c in rows}:
            last = con.execute("SELECT MAX(stop) AS m FROM tv_programmes WHERE source_id = ?", (sid,)).fetchone()["m"]
            until = max(until, last or 0)
            for r in con.execute("SELECT uid, start, stop, title, summary, description, genre FROM tv_programmes "
                                 "WHERE source_id = ? AND stop > ? AND start < ?", (sid, start, stop)):
                c = channel.get((sid, r["uid"]))
                if not c:
                    continue
                where = "group" if not wanted else "title" if any(w.search(r["title"]) for w in wanted) \
                    else "text" if any(w.search(f"{r['summary']} \n {r['description']} \n {r['genre']}") for w in wanted) else ""
                if where:
                    found.append((where == "text", r["start"], c.get("number") or 99999, c, r, where))
    found.sort(key=lambda f: f[:3])
    return {"start": start, "stop": stop, "matches": len(found), "guide_until": until or None,
            "programmes": [{"channel_id": c["id"], "channel_name": c["name"], "number": c.get("number"), "group": c.get("provider") or "",
                            "start": r["start"], "stop": r["stop"], "on_now": r["start"] <= now < r["stop"], "title": r["title"],
                            "text": " ".join((r["summary"] or r["description"] or "").split())[:400], "found_in": where}
                           for _, _, _, c, r, where in found[:limit]]}


# ---------------------------------------------------------------- can another channel be on?
def on_now(source_id: int | None = None) -> list[dict]:
    """The channels somebody is watching: one entry each, with how many screens. One kept warm for nobody is not on."""
    from . import livestream
    return [{"channel_id": f.channel_id, "screens": len(f.viewers)} for f in livestream.active()
            if f.viewers and not f.stopping and source_id in (None, f.source_id)]


def seats() -> dict:
    """How many different channels can be on at once, and how many are. The same channel on two screens is one."""
    from . import iptv, livetv
    out = []
    for s in livetv.sources():
        if not s["enabled"]:
            continue
        net = s["kind"] != "tuner"
        # Counted from what the last look at the stick wrote down: asking the stick itself disturbs a channel that is on.
        n = len(iptv.addresses(s["config"])) if net else len(s["config"].get("inputs") or []) or 1
        on = on_now(s["id"])
        used = min(n, len(on))
        out.append({"kind": "internet" if net else "tuner", "name": s["name"], "seats": n, "in_use": used, "free": n - used, "channels_on": on,
                    "scanning": bool((s.get("scan") or {}).get("running"))})
    return {"seats": sum(s["seats"] for s in out), "in_use": sum(s["in_use"] for s in out), "free": sum(s["free"] for s in out), "sources": out}
