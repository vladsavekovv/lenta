"""Themed sections on Home (1.34.0): Christmas, Halloween, Easter … as one wide band with its own background.

A themed section is an own section like any other (Settings › Home screen) whose rule is "themed". It has a
theme, a line of text, and films that are chosen by hand, found from the text, or both.

**Finding is matching by rules, not by an AI**: what LENTA already knows about each title — its topics, its
genres, its description — is compared with the words that go with the theme. A title lands in the first of
these it fits, and the sections fill from the top:

  1. it is about the thing itself        ("halloween", a witch, a haunted house)
  2. it is of a kind that belongs to it  (any horror film)
  3. it leans that way                   (fantasy or science fiction with a monster in it)

Within each, the better rated first, in a mix that changes every day, so a section with forty films in it
does not show the same twelve all month.
"""
import datetime
import hashlib
import re
import time

from . import search as engine
from .find import _fold

SHOWN = 12                     # titles in the band on Home; Explore All shows every one
MOST = 300

# about: topics or title words that settle it · genres: kinds that belong · lean: (genres, topics) that together do
THEMES = {
    "christmas": {
        "name": "Christmas", "title": "Holiday Wonderland",
        "text": "Celebrate the season with festive favourites and films for the whole family.",
        "season": ((12, 1), (1, 6)),
        "about": {"christmas", "santa claus", "santa", "christmas eve", "christmas tree", "christmas party", "north pole",
                  "reindeer", "holiday season", "grinch", "christmas carol", "christmas spirit", "christmas romance", "xmas",
                  "saving christmas", "christmas horror", "snowman", "christmas elf", "nativity", "коледа"},
        "genres": set(), "lean": [({"family", "animation"}, {"snow", "winter", "elf", "toy", "magic", "ice"})],
    },
    "halloween": {
        "name": "Halloween", "title": "Fright Night",
        "text": "Haunted houses, creatures and things that go bump in the night.",
        "season": ((10, 10), (11, 2)),
        "about": {"halloween", "trick or treat", "witch", "witches", "witchcraft", "haunted house", "ghost", "ghosts", "vampire",
                  "vampires", "werewolf", "zombie", "zombies", "dracula", "frankenstein", "haunting", "exorcism", "demon",
                  "poltergeist", "headless horseman", "pumpkin", "jack o lantern", "possession", "хелоуин"},
        "genres": {"horror", "ужаси"},
        "lean": [({"fantasy", "science fiction", "sci fi fantasy", "thriller", "mystery"},
                  {"monster", "creature", "alien", "supernatural", "slasher", "undead", "skeleton", "occult", "curse", "nightmare",
                   "serial killer", "gothic", "mutant", "parasite", "paranormal", "afterlife"})],
    },
    "easter": {
        "name": "Easter", "title": "Easter Stories",
        "text": "Stories of hope and new beginnings, and a few with rabbits in them.",
        "season": "easter",
        "about": {"easter", "easter bunny", "jesus christ", "jesus", "crucifixion", "resurrection", "christ", "gospel", "bible",
                  "new testament", "old testament", "apostle", "moses", "biblical epic", "великден"},
        "genres": set(), "lean": [({"family", "animation"}, {"rabbit", "bunny", "spring", "lamb", "chick", "egg", "faith"}),
                                  ({"drama", "history"}, {"christianity", "faith", "religion", "ancient rome", "saint", "miracle"})],
    },
    "valentine": {
        "name": "Valentine's Day", "title": "Love Is in the Air",
        "text": "First loves, second chances and grand gestures.",
        "season": ((2, 7), (2, 15)),
        "about": {"valentine s day", "valentines day", "love at first sight", "true love", "romantic comedy", "love story", "first love"},
        "genres": {"romance", "романс", "романтичен"},
        "never": {"horror", "ужаси", "war", "война"},
        "lean": [({"comedy", "drama", "music"}, {"love", "wedding", "marriage", "romance", "falling in love", "love affair"})],
    },
    "newyear": {
        "name": "New Year", "title": "Ring In the New Year",
        "text": "Midnight countdowns, fresh starts and films worth staying up for.",
        "season": ((12, 26), (1, 3)),
        "about": {"new year s eve", "new years eve", "new year", "new year s day", "countdown", "нова година"},
        "genres": set(), "lean": [({"comedy", "romance", "music"}, {"party", "celebration", "champagne", "friendship", "second chance",
                                                                    "new beginning", "best friend"})],
    },
    "custom": {"name": "Your own theme", "title": "", "text": "", "season": None, "about": set(), "genres": set(), "lean": []},
}
# How the words to look for name one of them: "Halloween movies", "Коледни филми".
NAMED = {"christmas": "christmas", "xmas": "christmas", "santa": "christmas", "коледа": "christmas", "коледни": "christmas",
         "коледен": "christmas", "коледна": "christmas", "halloween": "halloween", "хелоуин": "halloween", "easter": "easter",
         "великден": "easter", "великденски": "easter", "valentine": "valentine", "valentines": "valentine",
         "влюбени": "valentine", "новогодни": "newyear", "новогодна": "newyear"}
# Said of films as a kind; only here, because typed into the search box "scary movie" is a title.
MEANT = {"scary": "horror", "spooky": "horror", "funny": "comedy", "romantic": "romance", "kids": "family", "children": "family",
         "страшни": "horror", "смешни": "comedy", "романтични": "romance", "детски": "family"}
PLAIN = engine.STOP | engine.FILLER | set(engine.KIND_WORDS) | {"best", "our", "your", "my", "all", "favourite", "favourites",
         "favorite", "favorites", "classic", "classics", "great", "good", "with", "that", "are", "this", "more", "top", "най", "добрите"}


def easter(year: int) -> datetime.date:
    """Orthodox Easter — the one Bulgaria keeps — by the Julian calendar's rule, as a date on ours."""
    d = (19 * (year % 19) + 15) % 30
    e = (2 * (year % 4) + 4 * (year % 7) - d + 34) % 7
    month, day = divmod(d + e + 114, 31)
    return datetime.date(year, month, day + 1) + datetime.timedelta(days=13)      # 13 days until 2099


def _day(text) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{2})-(\d{2})", str(text or ""))
    if not m:
        return None
    month, day = int(m[1]), int(m[2])
    try:
        datetime.date(2024, month, day)                  # a leap year, so 29 February counts
    except ValueError:
        return None
    return month, day


def clean(c: dict) -> dict:
    """A themed section's own settings, whatever was stored, in the shape everything here expects."""
    ids = lambda v: list(dict.fromkeys(int(x) for x in (v if isinstance(v, list) else []) if str(x).isdigit()))[:200]
    art = str(c.get("art") or "")
    return {"theme": c.get("theme") if c.get("theme") in THEMES else "custom", "text": str(c.get("text") or "")[:300],
            "look": str(c.get("look") or "")[:200],
            "auto": c.get("auto") is not False, "pick": ids(c.get("pick")), "drop": ids(c.get("drop")),
            "order": ids(c.get("order")),
            "when": c.get("when") if c.get("when") in ("always", "season", "dates") else "always",
            "from": c["from"] if _day(c.get("from")) else "", "to": c["to"] if _day(c.get("to")) else "",
            "art": art if re.fullmatch(r"[0-9a-f]{20}\.jpg", art) else "",
            "art_at": at if re.fullmatch(r"\d{1,3} \d{1,3}", at := str(c.get("art_at") or "")) else ""}


def span(c: dict, today: datetime.date | None = None) -> tuple[datetime.date, datetime.date] | None:
    """The dates it is on Home: the stretch it is in now, or the next one. None: all year."""
    today = today or datetime.date.today()
    season = THEMES[c["theme"]]["season"]
    if c["when"] == "dates" and _day(c["from"]) and _day(c["to"]):
        ends = (_day(c["from"]), _day(c["to"]))
    elif c["when"] == "season" and season == "easter":
        for year in (today.year, today.year + 1):
            e = easter(year)
            got = e - datetime.timedelta(days=14), e + datetime.timedelta(days=7)
            if today <= got[1]:
                return got
    elif c["when"] == "season" and season:
        ends = season
    else:
        return None

    def date(year, md):
        return datetime.date(year, 2, 28) if md == (2, 29) and year % 4 else datetime.date(year, *md)

    for year in (today.year - 1, today.year, today.year + 1):      # last year's may still be running, over New Year
        a, b = date(year, ends[0]), date(year + (ends[1] < ends[0]), ends[1])
        if today <= b:
            return a, b
    return None


def showing(c: dict, today: datetime.date | None = None) -> bool:
    today = today or datetime.date.today()
    got = span(c, today)
    return got is None or got[0] <= today <= got[1]


def _tier(e, rule: dict) -> int:
    """1, 2 or 3 — how surely this title belongs to a theme — or 0."""
    if rule.get("never", set()) & e.genres:            # Dracula is a love story too, and not for the 14th
        return 0
    name = f" {e.fold} "
    if any(t in rule["about"] for t in e.topics) or any(f" {a} " in name for a in rule["about"]):
        return 1
    if rule["genres"] & e.genres:
        return 2
    text = f" {e.text} "
    if any(f" {a} " in text for a in rule["about"]):
        return 2 if e.genres & {"family", "comedy", "animation", "horror"} else 3
    for genres, topics in rule["lean"]:
        if genres & e.genres and any(t in topics or topics & set(t.split()) for t in e.topics):
            return 3
    return 0


def _auto(ix, c: dict, libs: set, seed: str) -> list[int]:
    """What the section finds by itself: its theme's rules, or a search for its own words."""
    words = [MEANT.get(w, w) for w in _fold(c["look"]).split() if w not in PLAIN]
    named = {NAMED[w] for w in words if w in NAMED} or ({c["theme"]} - {"custom"} if not words else set())
    if named:
        rules = [THEMES[t] for t in named]
        rest = [engine.SAME.get(w, w) for w in words if w not in NAMED]
        kinds = {g for e in ix.entries.values() for g in e.genres} if rest else set()
        only = {g for g in kinds if any(w == g or w in engine._stems(g) or g in engine._stems(w) for w in rest)}
        day = time.strftime("%Y-%m-%d") + seed
        found = []
        for e in ix.entries.values():
            if e.lib in libs and e.kind in ("movie", "show") and (not only or only & e.genres):
                tier = min((t for t in (_tier(e, r) for r in rules) if t), default=0)
                if tier:
                    grade = 0 if e.rating >= 7 else 1 if e.rating >= 6 else 2
                    found.append((tier, grade, hashlib.md5(f"{day}{e.id}".encode()).hexdigest(), e.id))
        return [f[3] for f in sorted(found)]
    if not words:
        return []
    ask = lambda q: [f.id for f in engine.search(q, libs)["titles"] if ix.entries[f.id].kind in ("movie", "show")]
    got = ask(" ".join(words))
    if not got and len(words) > 1:              # nothing is all of it: what is any of it
        for w in words:
            got += [i for i in ask(w) if i not in got]
    return got


_kept: dict[tuple, list[int]] = {}


def find(c: dict, libs: set, seed: str = "") -> list[int]:
    """The ids of the section's titles: in the order they were dragged into, if they were; then the chosen, then the found."""
    with engine._lock:
        ix = engine.index()
        # Home asks on every visit, and the answer only changes with the library, the section or the day.
        key = (id(ix), ix.stamp, repr(c), tuple(sorted(libs)), seed, time.strftime("%Y-%m-%d"))
        if key in _kept:
            return _kept[key]
        out, names = [], set()
        skip = set(c["drop"]) if c["auto"] else set()
        for i in [*c["pick"], *(i for i in (_auto(ix, c, libs, seed) if c["auto"] else []) if i not in skip)]:
            e = ix.entries.get(i)
            if e and e.lib in libs and e.kind in ("movie", "show") and (e.fold, e.year) not in names:
                names.add((e.fold, e.year))          # one film kept in two libraries is one film
                out.append(i)
        if c["order"]:
            place = {i: n for n, i in enumerate(c["order"])}
            out.sort(key=lambda i: place.get(i, len(place)))         # stable: the rest stay as they were, after these
        if len(_kept) > 60:
            _kept.clear()
        _kept[key] = out[:MOST]
        return _kept[key]
