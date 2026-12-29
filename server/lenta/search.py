"""The search page's index (1.33.0): every title, episode, song and person in memory, by word.

Until 1.33.0 a search was five `LIKE '%words%'` queries over the whole library: exact letters only, no
directors, genres, years or topics, and the people query opened every title's JSON to look inside.

One rule now decides what matches: **every word that was typed has to be found somewhere in what is
known about a title** — its name, the people in it, its genre, its year, its topics. Where a word was
found decides the order. So "80s horror", "nolan space" and "hanks war" need no special handling; they
are three searches like any other.

If nothing matches, the net is widened a step at a time, and only as far as it takes:
  1. names in other languages (first of all when the words are Cyrillic)
  2. spelling: "terminater" → terminator
  3. how it sounds: „Биг Бенг Теори" (find.py's rule, unchanged)
A search that found only a little also gets the titles whose description holds the words, at the end.

`/api/find` (Vlad's voice assistant) has its own stricter matcher in find.py and does not use this file.
`/api/search` keeps every field it had; the new ones are beside them.

The index follows the library by itself: a query first asks SQLite whether anything changed (three
numbers, all from indexes) and re-reads only the rows that did. Ids that come out of here are always
read again from the database with the caller's own library filter, so it can never show a title that
has gone, or one the caller may not see.
"""
import bisect
import re
import threading
import time
from collections import defaultdict

from . import logs
from .db import db, jloads
from .find import (CYRILLIC, FILLER, GENRE_WORDS, NUMBER_WORDS, SOUND_NAME_FILLER, _fold, score_sound,
                   sound_key, sound_tokens)

log = logs.get("search")

TITLES = ("movie", "show", "album", "book", "photoalbum")
KINDS = TITLES + ("episode", "track")
FULL_EVERY = 1800            # some writers change a row without stamping it; a full look catches those
FEW = 8                      # fewer titles than this and the descriptions are looked at too

# Where a word was found, and what that is worth.
TITLE, OTHER_NAME, SERIES, COLLECTION, PERSON, GENRE, YEAR, TOPIC, STUDIO, PLACE, AKA, TEXT = range(12)
WORTH = {TITLE: 100, OTHER_NAME: 85, SERIES: 75, COLLECTION: 62, PERSON: 60, GENRE: 50, YEAR: 50, TOPIC: 42,
         STUDIO: 32, PLACE: 30, AKA: 34, TEXT: 8}
NARROW = frozenset(range(AKA))                      # everything but the last two
CREW = (("directors", "Director"), ("creators", "Creator"), ("writers", "Writer"), ("composer", "Music"),
        ("cinematography", "Cinematography"), ("producers", "Producer"), ("editors", "Editor"))

# Words said around a search rather than in it; left out as long as something else was typed.
STOP = {"of", "and", "in", "on", "to", "for", "from", "with", "by", "about", "starring", "directed", "featuring",
        "и", "на", "от", "за", "в", "с", "със", "по"}
KIND_WORDS = {"movies": "movie", "films": "movie", "film": "movie", "movie": "movie", "филм": "movie", "филми": "movie",
              "show": "show", "shows": "show", "series": "show", "tv": "show", "сериал": "show", "сериали": "show"}
SAME = {   # one word for another, either because it is short for it or because it is Bulgarian for it
    "xmas": "christmas", "scifi": "science", "коледа": "christmas", "коледен": "christmas", "коледни": "christmas",
    "коледна": "christmas", "хелоуин": "halloween", "великден": "easter", "бокс": "boxing", "вампири": "vampire",
    "комедии": "comedy", "екшъни": "action", "трилъри": "thriller", "драми": "drama", "уестърни": "western",
    "анимации": "animation", "eighties": "80s", "nineties": "90s", "seventies": "70s", "sixties": "60s",
    "cartoon": "animation", "cartoons": "animation", "biopic": "biography", "docs": "documentary",
}
GENRE_ALSO = {"science fiction": ("scifi", "sci", "fi"), "sci fi fantasy": ("scifi", "science", "fiction")}
for _bg, _en in GENRE_WORDS.items():
    if " " not in _bg:
        GENRE_ALSO[_en.lower()] = GENRE_ALSO.get(_en.lower(), ()) + (_bg,)

LETTERS_LATIN = "abcdefghijklmnopqrstuvwxyz"
LETTERS_CYR = "абвгдежзийклмнопрстуфхцчшщъьюя"


def words_of(text: str) -> list[str]:
    """The words of a name, with its numbers as digits as well: "Rocky II" is found by "rocky 2"."""
    out = []
    for w in _fold(text).split():
        out.append(w)
        if w in NUMBER_WORDS:
            out.append(str(NUMBER_WORDS[w]))
    return out


class Entry:
    __slots__ = ("id", "kind", "lib", "year", "rating", "fold", "folds", "joined", "people", "topics", "genres",
                 "text", "posts", "sounds", "names")


class Index:
    def __init__(self):
        self.entries: dict[int, Entry] = {}
        self.posts: dict[str, dict[int, int]] = {}    # word → {item id: best field it is in}
        self.vocab: list[str] = []
        self.vocab_stale = True
        self.people: dict[str, dict] = {}             # folded name → {name, profile, ids: {item id: role}}
        self.called: dict[str, set[str]] = {}         # one word of a name → the folded names it is in
        self.stamp = None
        self.full_at = 0.0

    # ---- keeping up with the library

    def add(self, r) -> None:
        self.remove(r["id"])
        ex = jloads(r["extra"], {}) or {}
        e = Entry()
        e.id, e.kind, e.lib, e.year, e.rating = r["id"], r["kind"], r["library_id"], r["year"], r["rating"] or 0
        e.fold = _fold(r["title"])
        others = [r["original_title"], ex.get("parsed_title")] + [n[0] for n in ex.get("parsed_alt") or [] if n and n[0]]
        others = [n for n in others if n]
        e.names = [r["title"], *others]
        e.folds = list(dict.fromkeys([e.fold, *(_fold(n) for n in others)]))
        e.joined = [f.replace(" ", "") for f in e.folds]
        e.genres = {_fold(g) for g in jloads(r["genres"], []) or []}
        e.topics = [_fold(k) for k in ex.get("keywords") or []]
        e.text = _fold(" ".join(x for x in (r["tagline"], r["overview"]) if x)) if r["kind"] in ("movie", "show", "book") else ""
        e.sounds = None
        e.people = []
        posts: dict[str, int] = {}

        def put(words, field):
            for w in words:
                if field < posts.get(w, 99):
                    posts[w] = field

        put(words_of(r["title"]), TITLE)
        for n in others:
            put(words_of(n), OTHER_NAME)
        for n in (r["artist"], ex.get("series"), ex.get("narrator"), r["container"]):
            if n:
                put(words_of(n), SERIES)
        if ex.get("collection"):
            c = ex["collection"]
            put(words_of(c.get("name") if isinstance(c, dict) else str(c)), COLLECTION)
        if r["kind"] in ("movie", "show"):
            for c in ex.get("cast") or []:
                if isinstance(c, dict) and c.get("name"):
                    self._person(e, c["name"], "Actor", c.get("profile"))
            for key, role in CREW:
                for name in ex.get(key) or []:
                    if isinstance(name, str) and name:
                        self._person(e, name, role, None)
            for p in e.people:
                put(p.split(), PERSON)
        for g in e.genres:
            put(g.split(), GENRE)
            put(GENRE_ALSO.get(g, ()), GENRE)
        if e.year and r["kind"] != "episode":
            decade = e.year // 10 * 10
            put((str(e.year), f"{decade}s", f"{decade % 100:02d}s"), YEAR)
        for k in e.topics:
            put(k.split(), TOPIC)
        for n in ex.get("companies") or []:
            put(_fold(n if isinstance(n, str) else (n or {}).get("name", "")).split(), STUDIO)
        for n in [*(ex.get("countries") or []), ex.get("original_language")]:
            if isinstance(n, str) and _fold(n) != "english":
                put(_fold(n).split(), PLACE)
        for n in ex.get("aka") or []:
            put(words_of(n), AKA)
        put((w for w in e.text.split() if len(w) > 2), TEXT)

        e.posts = tuple(posts)
        for w, field in posts.items():
            slot = self.posts.get(w)
            if slot is None:
                slot = self.posts[w] = {}
                self.vocab_stale = True
            slot[e.id] = field
        self.entries[e.id] = e

    def _person(self, e: Entry, name: str, role: str, profile) -> None:
        f = _fold(name)
        if not f:
            return
        p = self.people.get(f)
        if p is None:
            p = self.people[f] = {"name": name, "profile": None, "ids": {}}
            for w in f.split():
                self.called.setdefault(w, set()).add(f)
        p["profile"] = p["profile"] or profile
        p["ids"].setdefault(e.id, role)
        if f not in e.people:
            e.people.append(f)

    def remove(self, item_id: int) -> None:
        e = self.entries.pop(item_id, None)
        if not e:
            return
        for w in e.posts:
            slot = self.posts.get(w)
            if slot:
                slot.pop(item_id, None)
                if not slot:
                    del self.posts[w]
                    self.vocab_stale = True
        for f in e.people:
            p = self.people.get(f)
            if p:
                p["ids"].pop(item_id, None)
                if not p["ids"]:
                    del self.people[f]
                    for w in f.split():
                        self.called.get(w, set()).discard(f)

    def words(self) -> list[str]:
        if self.vocab_stale:
            self.vocab, self.vocab_stale = sorted(self.posts), False
        return self.vocab

    def starting(self, word: str):
        """The library's words that begin with this one and go on."""
        vocab = self.words()
        at = bisect.bisect_right(vocab, word)
        while at < len(vocab) and vocab[at].startswith(word):
            yield vocab[at]
            at += 1

    # ---- one typed word

    def hits(self, word: str, fields: frozenset, exact: bool = False) -> dict[int, tuple[float, int, str]]:
        """{item id: (worth, field, the word it matched)} for one typed word."""
        out: dict[int, tuple[float, int, str]] = {}

        def take(w, factor):
            for i, field in self.posts.get(w, {}).items():
                if field in fields:
                    worth = WORTH[field] * factor
                    if worth > out.get(i, (0,))[0]:
                        out[i] = (worth, field, w)

        take(word, 1.0)
        if exact:
            return out
        for w in _stems(word):
            take(w, 0.92)
        if len(word) >= 2:
            digits = word.isdigit()
            for w in self.starting(word):
                # "19" must not bring up everything made since 1900: a year is typed whole.
                factor = 0.55 + 0.35 * len(word) / len(w)
                for i, field in self.posts[w].items():
                    if field in fields and field != TEXT and not (digits and field == YEAR):
                        worth = WORTH[field] * factor
                        if worth > out.get(i, (0,))[0]:
                            out[i] = (worth, field, w)
        return out

    def near(self, word: str) -> list[str]:
        """Words in the library one or two slips of the keyboard away from this one."""
        if len(word) < 4 or word.isdigit():
            return []
        letters = LETTERS_CYR if CYRILLIC.search(word) else LETTERS_LATIN
        known = lambda ws: {w for w in ws if any(f != TEXT for f in self.posts.get(w, {}).values())}
        one = _edits(word, letters)
        got = known(one)
        if not got and 7 <= len(word) <= 14:
            got = known(x for e in one for x in _edits(e, letters))
        # The first letter is rarely the wrong one, so a word that keeps it goes first.
        return sorted(got, key=lambda w: (w[0] != word[0], abs(len(w) - len(word)), -len(self.posts[w])))[:6]


def _stems(word: str) -> list[str]:
    if len(word) < 5 or not word.endswith("s"):
        return []
    out = [word[:-1]]
    if word.endswith("ies"):
        out.append(word[:-3] + "y")
    elif word.endswith("es"):
        out.append(word[:-2])
    return out


def _edits(word: str, letters: str) -> set[str]:
    cut = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    out = {a + b[1:] for a, b in cut if b}
    out |= {a + b[1] + b[0] + b[2:] for a, b in cut if len(b) > 1}
    out |= {a + c + b[1:] for a, b in cut if b for c in letters}
    out |= {a + c + b for a, b in cut for c in letters}
    out.discard(word)
    return out


# ---------------------------------------------------------------- the one index, and following the library

_index = Index()
_lock = threading.RLock()
_rebuilding = threading.Event()

_SELECT = ("SELECT i.id, i.kind, i.library_id, i.title, i.original_title, i.artist, i.year, i.rating, i.genres, "
           "i.tagline, i.overview, i.extra, CASE i.kind WHEN 'episode' THEN g.title WHEN 'track' THEN p.title END AS container "
           "FROM items i LEFT JOIN items p ON p.id = i.parent_id AND i.kind IN ('episode', 'track') "
           "LEFT JOIN items g ON g.id = p.parent_id AND i.kind = 'episode' "
           f"WHERE i.kind IN ({','.join(repr(k) for k in KINDS)})")


def _stamp(con) -> tuple:
    return (con.execute("SELECT COUNT(*) FROM items").fetchone()[0],
            con.execute("SELECT MAX(updated_at) FROM items").fetchone()[0] or 0,
            con.execute("SELECT MAX(id) FROM items").fetchone()[0] or 0)


def _build() -> Index:
    fresh = Index()
    with db() as con:
        fresh.stamp = _stamp(con)
        for r in con.execute(_SELECT):
            fresh.add(r)
    fresh.words()
    fresh.full_at = time.time()
    return fresh


def _rebuild_later() -> None:
    if _rebuilding.is_set():
        return
    _rebuilding.set()

    def run():
        global _index
        try:
            fresh = _build()
            with _lock:
                _index = fresh
        except Exception as exc:                 # the index in use stays; the next query tries again
            log.warning("Search index was not refreshed: %s", exc)
        finally:
            _rebuilding.clear()

    threading.Thread(target=run, name="search-index", daemon=True).start()


def warm() -> None:
    """At start-up, so the first search is as quick as the rest."""
    _rebuild_later()


def index() -> Index:
    """The index, up to date. Call with the lock held."""
    global _index
    if not _index.full_at:
        _index = _build()
        return _index
    with db() as con:
        now = _stamp(con)
        if now != _index.stamp:
            count, changed, newest = _index.stamp
            # Two minutes back as well: a scan stamps a row when it writes it and commits a while later.
            for r in con.execute(_SELECT + " AND (i.updated_at >= ? OR i.id > ?)", (changed - 120, newest)).fetchall():
                _index.add(r)
            here = {r[0] for r in con.execute(f"SELECT id FROM items WHERE kind IN ({','.join(repr(k) for k in KINDS)})")}
            for gone in [i for i in _index.entries if i not in here]:
                _index.remove(gone)
            _index.stamp = now
    if time.time() - _index.full_at > FULL_EVERY:
        _rebuild_later()
    return _index


# ---------------------------------------------------------------- a search

def _typed(q: str) -> tuple[list[str], str | None]:
    """The words that have to be found, and the kind asked for ("horror films"), if any."""
    text = re.sub(r"\b(\d{2}|\d{4}) ?(те|s)\b", r"\1s", _fold(q))
    raw = text.split()
    kind = None
    words = [w for w in raw if w not in STOP and w not in FILLER and w not in KIND_WORDS]
    if words:
        kind = next((KIND_WORDS[w] for w in raw if w in KIND_WORDS), None)
    else:
        words = raw
    return [SAME.get(w, w) for w in words], kind


class Found:
    __slots__ = ("id", "score", "fields", "words")

    def __init__(self, i, score, fields, words):
        self.id, self.score, self.fields, self.words = i, score, fields, words


def _all_words(ix: Index, per_word: list[dict]) -> list[Found]:
    """Items every word was found in, with the score of the places it was found."""
    if not per_word:
        return []
    per_word = sorted(per_word, key=len)
    ids = set(per_word[0])
    for hits in per_word[1:]:
        ids &= hits.keys()
        if not ids:
            return []
    out = []
    for i in ids:
        got = [h[i] for h in per_word]
        fields = {g[1] for g in got}
        if fields == {PERSON} and len(got) > 1:
            # "Tom Hanks" is one person, not a film with a Tom and a different Hanks in it.
            said = [g[2] for g in got]
            if not any(all(w in p.split() for w in said) for p in ix.entries[i].people):
                continue
        out.append(Found(i, sum(g[0] for g in got) / len(got), fields, [g[2] for g in got]))
    return out


def _rank(ix: Index, found: list[Found], q: str, words: list[str], kind: str | None) -> list[Found]:
    said, bare = _fold(q), set(words)
    tight = said.replace(" ", "")
    for f in found:
        e = ix.entries[f.id]
        name = [w for w in e.fold.split() if w not in FILLER]
        if said in e.folds or name == words or tight in e.joined:
            f.score += 220
        elif any(x.startswith(said) for x in e.folds) or name[:len(words)] == words:
            f.score += 90
        elif said and any(said in x for x in e.folds):
            f.score += 40
        if name and TITLE in f.fields:
            f.score += 30 * len(bare & set(name)) / len(name)
        if kind and e.kind == kind:
            f.score += 25
        f.score += min(e.rating, 10) * 1.6            # between equals, the better one first
    found.sort(key=lambda f: (-f.score, -(ix.entries[f.id].year or 0), f.id))
    return found


def _substring(ix: Index, q: str) -> list[int]:
    """What the old search found: the letters as typed, anywhere in a name — "minator", "spiderman"."""
    said = _fold(q)
    if not said:
        return []
    tight = said.replace(" ", "")
    raw = q.casefold()
    return [i for i, e in ix.entries.items()
            if any(said in f for f in e.folds) or (len(tight) >= 4 and any(tight in j for j in e.joined))
            or any(raw in n.casefold() for n in e.names)]


def _people(ix: Index, q: str, words: list[str], options: list[list[str]] | None, libs: set | None) -> list[dict]:
    said = _fold(q)
    fits: dict[str, int] = {}
    # Every word in the one name, whatever order they were typed in; then the letters as typed, anywhere.
    names: set[str] | None = None
    for alt in options or [[w] for w in words]:
        got = set().union(*(ix.called.get(a, ()) for a in alt))
        if not options and len(alt[0]) > 1:
            for w in ix.starting(alt[0]):
                got |= ix.called.get(w, set())
        names = got if names is None else names & got
    for f in names or ():
        fits[f] = 0
    if said:
        for f in ix.people:
            if said in f:
                fits[f] = 5 if f == said else 2 if f.startswith(said) else 1
    out = []
    for f, fit in fits.items():
        p = ix.people[f]
        ids = [i for i in p["ids"] if libs is None or ix.entries[i].lib in libs]
        if ids:
            roles: dict[str, int] = defaultdict(int)
            for i in ids:
                roles[p["ids"][i]] += 1
            out.append({"name": p["name"], "profile": p["profile"], "count": len(ids),
                        "role": max(roles, key=roles.get), "fit": fit})
    out.sort(key=lambda p: (-p.pop("fit"), -p["count"], p["name"]))
    return out


def search(q: str, libs: set | None) -> dict:
    """Everything that matches, best first: {titles, episodes, tracks: [Found], people, corrected}."""
    with _lock:
        ix = index()
        words, kind = _typed(q)
        cyr = bool(CYRILLIC.search(_fold(q)))
        fields = NARROW | {AKA} if cyr else NARROW
        allowed = lambda f: (libs is None or ix.entries[f.id].lib in libs)

        def run(options=None, fields=fields, exact=False):
            per = []
            for n, w in enumerate(words):
                hits = ix.hits(w, fields, exact)
                for alt in (options[n] if options else []):
                    if alt != w:
                        for i, h in ix.hits(alt, fields, True).items():
                            worth = h[0] * 0.7
                            if worth > hits.get(i, (0,))[0]:
                                hits[i] = (worth, h[1], h[2])
                per.append(hits)
            got = [f for f in _all_words(ix, per) if allowed(f)]
            # An episode or a song has to be named by at least one of the words: "friends" is a
            # search for the show, not for its two hundred episodes.
            return [f for f in got if ix.entries[f.id].kind in TITLES or TITLE in f.fields]

        found = run()
        have = {f.id for f in found}
        for i in _substring(ix, q):
            if i not in have:
                f = Found(i, WORTH[TITLE] * 0.5, {TITLE}, [])
                if allowed(f):
                    found.append(f)
        options, corrected = None, None
        people = _people(ix, q, words, None, libs)
        if not found and not people:
            if not cyr:
                found = run(fields=NARROW | {AKA}, exact=True)
            if not found:
                options = [[w, *ix.near(w)] for w in words]
                if any(len(o) > 1 for o in options):
                    found = run(options)
                    people = _people(ix, q, words, options, libs)
                if not found and not people:
                    options = None
            if not found and not people and cyr:
                key = sound_tokens(q, spoken=True)
                for e in ix.entries.values():
                    if e.kind in TITLES and (libs is None or e.lib in libs):
                        if e.sounds is None:
                            e.sounds = [[k for k in (sound_key(w) for w in f.split() if w not in SOUND_NAME_FILLER) if k]
                                        for f in e.folds]
                        if any(score_sound(key, s) for s in e.sounds):
                            found.append(Found(e.id, 60, {OTHER_NAME}, []))
        found = _rank(ix, found, q, words, kind)
        if options:
            # Say what was looked for instead: the words the best answer really has.
            best = found[0].words if found else None
            if best:
                new = [next((a for a in o if a in best), o[0]) for o in options]
            else:
                name = _fold(people[0]["name"]).split()
                new = [next((a for a in o if a in name), o[0]) for o in options]
            if new != words:
                corrected = " ".join(new)
                found = _rank(ix, found, corrected, new, kind)      # "interstelar" is Interstellar by its full name
        titles = [f for f in found if ix.entries[f.id].kind in TITLES]
        if words and len(titles) < FEW and not options:
            have = {f.id for f in found}
            more = [f for f in run(fields=NARROW | {AKA, TEXT}, exact=True)
                    if f.id not in have and ix.entries[f.id].kind in TITLES]
            titles += _rank(ix, more, q, words, kind)
        return {"titles": titles, "people": people, "corrected": corrected,
                "episodes": [f for f in found if ix.entries[f.id].kind == "episode"],
                "tracks": [f for f in found if ix.entries[f.id].kind == "track"],
                "kinds": {f.id: ix.entries[f.id].kind for f in titles}}


def reason(f: Found, row: dict) -> dict | None:
    """Why a title is in the list, when its name does not say so: {type, text} for the line under it."""
    ex = jloads(row.get("extra"), {}) or {}
    said = set(f.words)
    if not said or TITLE in f.fields and len(f.fields) == 1:
        return None
    if PERSON in f.fields:
        best = None
        crew = [(n, role) for key, role in CREW[:4] for n in ex.get(key) or [] if isinstance(n, str)]
        cast = [(c["name"], c.get("character") or "") for c in ex.get("cast") or [] if isinstance(c, dict) and c.get("name")]
        for n, role in [*crew[:12], *((n, None) for n, _ in cast)]:
            n_words = len(said & set(_fold(n).split()))
            if n_words and (best is None or n_words > best[0]):
                best = (n_words, n, role)
        if best:
            return {"type": "person", "text": best[1], "role": best[2]}
    if OTHER_NAME in f.fields or COLLECTION in f.fields:
        c = ex.get("collection")
        name = c.get("name") if isinstance(c, dict) else c
        if name and said & set(_fold(name).split()):
            return {"type": "collection", "text": name}
        if row.get("original_title") and row["original_title"] != row["title"]:
            return {"type": "name", "text": row["original_title"]}
    if TOPIC in f.fields:
        for k in ex.get("keywords") or []:
            if said & set(_fold(k).split()):
                return {"type": "topic", "text": k}
    if STUDIO in f.fields:
        for n in ex.get("companies") or []:
            n = n if isinstance(n, str) else (n or {}).get("name", "")
            if said & set(_fold(n).split()):
                return {"type": "studio", "text": n}
    if AKA in f.fields:
        for n in ex.get("aka") or []:
            if said <= set(words_of(n)):
                return {"type": "name", "text": n}
    if TEXT in f.fields:
        return {"type": "description", "text": "In the description"}
    return None


def start(libs: set | None, genres: int = 14, people: int = 12) -> dict:
    """What the page offers before anything is typed: the genres there are most of and the faces seen most."""
    with _lock:
        ix = index()
        n: dict[str, list[int]] = defaultdict(list)
        seen: dict[int, int] = {}
        for e in ix.entries.values():
            if e.kind in ("movie", "show") and (libs is None or e.lib in libs):
                seen[e.id] = 1
                for g in e.genres:
                    n[g].append(e.id)
        top = sorted(n, key=lambda g: (-len(n[g]), g))[:genres]
        best = {g: sorted(n[g], key=lambda i: (-ix.entries[i].rating, i))[:40] for g in top}
        faces = []
        for p in ix.people.values():
            if p["profile"]:
                count = sum(1 for i in p["ids"] if i in seen)
                if count > 1:
                    faces.append({"name": p["name"], "profile": p["profile"], "count": count})
        faces.sort(key=lambda p: (-p["count"], p["name"]))
        return {"genres": [{"key": g, "count": len(n[g]), "best": best[g]} for g in top], "people": faces[:people]}


def in_genre(genre: str, libs: set | None) -> dict:
    """A genre's films and series, best rated first, in the shape `search` answers with."""
    key = _fold(genre)
    with _lock:
        ix = index()
        got = [Found(e.id, e.rating, {GENRE}, []) for e in ix.entries.values()
               if e.kind in ("movie", "show") and key in e.genres and (libs is None or e.lib in libs)]
        got.sort(key=lambda f: (-f.score, f.id))
        return {"titles": got, "episodes": [], "tracks": [], "people": [], "corrected": None,
                "kinds": {f.id: ix.entries[f.id].kind for f in got}}
