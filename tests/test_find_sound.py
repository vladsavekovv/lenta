"""A name said in Bulgarian sounds: „Биг Бенг Теори" finds The Big Bang Theory (1.26.10).

Jarvis, 16–17 Nov 2026: „пусни ми Биг Бенг Теори сезон 4 епизод 5" found nothing in `/api/find`, while
"The Big Bang Theory" found it at once, so every such request needed Claude to translate one name. Vlad
says English titles the way they sound; in Latin letters that is "big beng teori", and "beng" is not
"bang" while "teori" is 0.73 of "theory" against a bar of 0.8.

1.26.10 adds a second pass, used only when the words were Cyrillic and nothing matched: both sides become
a rough sound key and are compared exactly. This file holds:
  1. the key on its own — the names Vlad and Jarvis gave, and the folds behind them;
  2. against a library made for this test (and removed after): the Big Bang episode by season and number,
     names that sound alike answer `ambiguous` rather than a guess, a sequel is still not its first film,
     a year still narrows, and `by_sound` says when the match was by sound;
  3. **what matches today matches exactly as before** — „Хищникът", „Терминатор", English names — with
     `by_sound` false, and the sound pass is not used for Latin words at all;
  4. the answer is still ids, counts and flags: `by_sound` is a flag, and no title is in any answer;
  5. the contract and the capabilities say so;
  6. (1.26.11) Jarvis's two reports of 17 Nov: „тенес и уиски" (the song Tennessee Whiskey) started Dirty
     Dancing, because 1.26.10 compared sounds against every translated title and let two short keys sit
     inside a longer name; and "Terminator 2" tied Terminator 2: Judgment Day with Class of 1999 II
     through a translated title of the second. Now a sound match is the whole name and only the film's
     own names, and translations are looked at only when no film matches by its own.

Needs /tmp/claude-0/intro/uplive.sh. It is an environment dependency, not part of the repo.
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path("/home/claude/lenta")
BASE = "http://127.0.0.1:8597"
DB = Path("/tmp/claude-0/intro/data/lenta.db")
os.environ.setdefault("LENTA_DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, str(ROOT / "server"))

fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


class Client:
    """A signed-in account; every answer read defensively, so an older server gives red checks."""

    def __init__(self, user):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        self.ok = self.post("/api/auth/login", {"username": user, "password": "secret123"})[0] == 200

    def _do(self, req):
        try:
            with self.op.open(req, timeout=60) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")
        except Exception as e:                       # noqa: BLE001
            return 0, str(e)

    def post(self, path, data):
        return self._do(urllib.request.Request(BASE + path, data=json.dumps(data).encode(), method="POST",
                                               headers={"Content-Type": "application/json"}))

    def get(self, path):
        code, body = self._do(urllib.request.Request(BASE + path))
        try:
            return json.loads(body) if code == 200 else {}
        except ValueError:
            return {}


# ---------------------------------------------------------------------------------------------------
print("1. the sound key")
try:
    from lenta import find as F
except Exception as e:                                # noqa: BLE001
    print(f"  (the find module does not load: {e})")
    F = None
has_key = bool(F and hasattr(F, "sound_tokens"))
check("find has a sound key", has_key)


def same(said, title):
    if not has_key:
        return False
    small = getattr(F, "SOUND_NAME_FILLER", set())         # 1.26.11: a title's "the"/"of" are not sounds
    return F.score_sound(F.sound_tokens(said, spoken=True),
                         [F.sound_key(w) for w in F.tokens(title) if w not in small]) > 0


PAIRS = [("Биг Бенг Теори", "The Big Bang Theory"), ("Биг Банг Теори", "The Big Bang Theory"),
         ("Брейкинг Бед", "Breaking Bad"), ("Гейм ъф Тронс", "Game of Thrones"),
         ("Странджър Тингс", "Stranger Things"), ("Уичър", "The Witcher"), ("Годфадър", "The Godfather"),
         ("Хаус ъф дъ Драгън", "House of the Dragon"), ("Пийки Блайндърс", "Peaky Blinders"),
         ("Файт Клъб", "Fight Club"), ("Пълп Фикшън", "Pulp Fiction"), ("Инсепшън", "Inception"),
         ("Ейлиън", "Alien"), ("Джокър", "Joker"), ("Шерлок", "Sherlock"), ("Роки 2", "Rocky II")]
for said, title in PAIRS:
    check(f"„{said}\" sounds like {title}", same(said, title))
check("„Гладиатор\" is not The Godfather (keys compared exactly, not by likeness)",
      has_key and not same("Гладиатор", "The Godfather") and same("Гладиатор", "Gladiator"))
check("„Роки\" is not Rocky II (an unsaid number is still a different film)",
      has_key and not same("Роки", "Rocky II") and same("Роки", "Rocky"))
check("„Ейлиън\" is not Aliens", has_key and not same("Ейлиън", "Aliens"))
check("a one-letter word is skipped, not required („Хаус и Драгън\")",
      has_key and F.sound_tokens("Хаус и Драгън", spoken=True) == F.sound_tokens("Хаус Драгън", spoken=True))

# ---------------------------------------------------------------------------------------------------
print("\n2. against a library made for this test")
# The server must not inherit this script's own LENTA_DATA_DIR (a temporary folder for its imports): if
# this is the run that starts it, it would come up on an empty database and nobody could sign in.
subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL,
               env={k: v for k, v in os.environ.items() if k != "LENTA_DATA_DIR"})

FILMS = "Sound test films (temporary)"
SHOWS = "Sound test shows (temporary)"
CLIPS = Path(tempfile.mkdtemp(prefix="lenta-sound-"))
made = {}
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row


def tidy():
    for name in (FILMS, SHOWS):
        con.execute("DELETE FROM items WHERE library_id IN (SELECT id FROM libraries WHERE name = ?)", (name,))
        con.execute("DELETE FROM files WHERE library_id IN (SELECT id FROM libraries WHERE name = ?)", (name,))
        con.execute("DELETE FROM libraries WHERE name = ?", (name,))
    con.commit()


tidy()
lib = con.execute("INSERT INTO libraries(name, kind, paths) VALUES(?, 'movies', '[]')", (FILMS,)).lastrowid
slib = con.execute("INSERT INTO libraries(name, kind, paths) VALUES(?, 'shows', '[]')", (SHOWS,)).lastrowid


def item(key, title, year=None, kind="movie", library=None, parent=None, aka=None, season=None, number=None,
         file=True):
    extra = {"parsed_title": title}
    if aka:
        extra["aka"] = aka
    iid = con.execute(
        "INSERT INTO items(library_id, kind, parent_id, key, title, sort_title, year, genres, extra, "
        "parent_index, index_number, added_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (library or lib, kind, parent, f"soundtest:{key}", title, title, year, json.dumps(["Comedy"]),
         json.dumps(extra), season, number, time.time())).lastrowid
    if file:
        path = CLIPS / f"{key}.mp4"
        path.write_bytes(b"")
        con.execute("INSERT INTO files(item_id, library_id, path) VALUES(?,?,?)", (iid, library or lib, str(path)))
    made[key] = iid
    return iid


item("pred", "Predator", 1987, aka=["Хищникът"])
item("term", "The Terminator", 1984, aka=["Терминатор"])
item("glad", "Gladiator", 2000)
item("god", "The Godfather", 1972)
item("rocky", "Rocky", 1976)
item("rocky2", "Rocky II", 1979)
item("heat", "Heat", 1995)
item("hit", "Hit", 2019)
item("joker", "Joker", 2019)
# Jarvis, 17 Nov: a film whose translations hold both of the song's sounds, and a second film whose
# foreign name reads like the first one's title. Invented translations, real shapes.
item("dirty", "Dirty Dancing", 1987, aka=["Dirty Dancing – kuuma tanssi ja iski", "Мръсни танци"])
item("bigfish", "Big Fish", 2003)
item("t2", "Terminator 2: Judgment Day", 1991, aka=["Терминатор 2: Денят на страшния съд"])
item("c99", "Class of 1999 II: The Substitute", 1994, aka=["Terminator 2 Das Original"])
show = item("tbbt", "The Big Bang Theory", 2007, kind="show", library=slib, file=False)
seasons = {}
for s in (1, 4):
    seasons[s] = item(f"s{s}", f"Season {s}", kind="season", library=slib, parent=show, season=s, file=False)
    for e in (1, 4, 5):
        item(f"e{s}{e}", f"Episode {e}", kind="episode", library=slib, parent=seasons[s], season=s, number=e)
con.commit()
check("a library of invented copies, made for this test", len(made) == 22)

admin = Client("admin")
check("the administrator signs in", admin.ok)
LIBS = f"{lib},{slib}"


def find(**params):
    return admin.get("/api/find?" + urllib.parse.urlencode({"library": LIBS, **params}))


r = find(q="Биг Бенг Теори", kind="show", season=4, episode=5)
check(f"„Биг Бенг Теори\" season 4 episode 5 is that episode ({r.get('item_id')}, {made['e45']})",
      r.get("item_id") == made["e45"] and r.get("show_id") == show)
check(f"…and says the match was by sound ({r.get('by_sound')})", r.get("by_sound") is True)
r = find(q="Биг Банг Теори", kind="show", season=1, episode=4)
check(f"„Биг Банг Теори\" season 1 episode 4, the 16 Nov request ({r.get('item_id')})", r.get("item_id") == made["e14"])
r = find(q="Биг Бенг Теори 2007", kind="show")
check(f"a year still narrows a match by sound ({r.get('show_id')}, {r.get('matches')})",
      r.get("show_id") == show and r.get("by_sound") is True)
r = find(q="Биг Бенг Теори 1995", kind="show")
check(f"…and a wrong year still finds nothing ({r.get('item_id')}, {r.get('matches')})",
      r.get("item_id") is None and r.get("matches") == 0)
check("„Годфадър\" is The Godfather", find(q="Годфадър").get("item_id") == made["god"])
check("„Гладиатор\" is Gladiator, by sound", find(q="Гладиатор").get("item_id") == made["glad"])
check("„Роки\" is the first film", find(q="Роки").get("item_id") == made["rocky"])
check("„Роки 2\" is the sequel", find(q="Роки 2").get("item_id") == made["rocky2"])
check("„Роки втора част\" is the sequel", find(q="Роки втора част").get("item_id") == made["rocky2"])
check("„Джокър\" is Joker", find(q="Джокър").get("item_id") == made["joker"])
r = find(q="Хийт")
check(f"„Хийт\" sounds like Heat and Hit: a question, not a guess ({r.get('item_id')}, {r.get('ambiguous')})",
      r.get("item_id") is None and r.get("ambiguous") is True
      and sorted(r.get("candidate_ids") or []) == sorted([made["heat"], made["hit"]]))
check("…and that answer is by sound too", r.get("by_sound") is True)
r = find(q="Зъглбърт")
check(f"a Cyrillic word that sounds like nothing finds nothing ({r.get('matches')}, {r.get('by_sound')})",
      r.get("item_id") is None and r.get("matches") == 0 and r.get("by_sound") is False)
r = find(q="Биг Бенг Теори", random=1, kind="show")
check("a random pick by sound still picks the one show", r.get("show_id") == show)

# ---------------------------------------------------------------------------------------------------
print("\n3. what matches today matches as before")
for said, key in (("Хищникът", "pred"), ("Терминатор", "term"), ("Predator", "pred"),
                  ("The Big Bang Theory", "tbbt"), ("big bang theory", "tbbt"), ("Gladiator", "glad")):
    r = find(q=said)
    got = r.get("show_id") if key == "tbbt" else r.get("item_id")
    check(f"„{said}\" → {key}, matched as today (by_sound {r.get('by_sound')})",
          got == made[key] and r.get("by_sound") is False)
r = find(q="big beng teori")
check(f"Latin words are not compared by sound ({r.get('matches')})", r.get("matches") == 0 and not r.get("by_sound"))
src = (ROOT / "server/lenta/find.py").read_text()
check("the sound pass runs only when nothing matched and the words were Cyrillic",
      "if not scored and CYRILLIC.search(" in src)

# ---------------------------------------------------------------------------------------------------
print("\n4. ids, counts and flags only")
answers = [find(q="Биг Бенг Теори", kind="show", season=4, episode=5), find(q="Хийт"), find(q="Годфадър"),
           find(q="Зъглбърт"), find(q="Хищникът"), find(q="Nova", kind="channel")]
KEYS = {"item_id", "kind", "show_id", "action", "matches", "ambiguous", "candidate_ids", "channel_id", "by_sound"}
seen = set().union(*(a.keys() for a in answers if a))
check(f"no key beyond the agreed ones ({sorted(seen - KEYS)})", seen <= KEYS)
check("every answer carries by_sound as true or false", all(isinstance(a.get("by_sound"), bool) for a in answers))
text = json.dumps(answers, ensure_ascii=False)
names = [t for t in ("Big Bang", "Godfather", "Gladiator", "Heat", "Predator") if t in text]
check(f"no title in any answer ({names})", not names)

# ---------------------------------------------------------------------------------------------------
print("\n6. the two reports of 17 Nov")
r = find(q="тенес и уиски")
check(f"„тенес и уиски\" starts nothing — not Dirty Dancing ({r.get('item_id')}, {made['dirty']}, {r.get('matches')})",
      r.get("item_id") is None and r.get("matches") == 0 and r.get("by_sound") is False)
r = find(q="Биг")
check(f"a bare „Биг\" is not part of a longer name by sound ({r.get('matches')}, {r.get('candidate_ids')})",
      r.get("matches") == 0)
check("„Мръсни танци\" — its Bulgarian name, as written — still finds Dirty Dancing",
      find(q="Мръсни танци").get("item_id") == made["dirty"])
r = find(q="Terminator 2")
check(f"\"Terminator 2\" is Terminator 2 alone, not a tie with Class of 1999 II ({r.get('item_id')}, "
      f"{r.get('ambiguous')}, {r.get('candidate_ids')})",
      r.get("item_id") == made["t2"] and r.get("ambiguous") is False)
r = find(q="Терминатор 2")
check(f"„Терминатор 2\" by its Bulgarian name is Terminator 2 ({r.get('item_id')})", r.get("item_id") == made["t2"])
r = find(q="Terminator 2 Das Original")
check(f"a name only a translation has still finds its film ({r.get('item_id')}, {made['c99']})",
      r.get("item_id") == made["c99"])
r = find(q="Class of 1999 II")
check(f"and the second film's own title still finds it ({r.get('item_id')})", r.get("item_id") == made["c99"])

# ---------------------------------------------------------------------------------------------------
print("\n5. contract and capabilities")
contract = json.loads((ROOT / "server/lenta/contract/assistant.json").read_text())
blob = json.dumps(contract)
check("the contract describes by_sound", '"by_sound"' in blob)
caps = admin.get("/api/capabilities").get("features", {}).get("find", {}) or \
    admin.get("/api/capabilities").get("find", {})
check(f"find's version rose to 5 ({caps.get('version')})", caps.get("version") == 5)
check(f"and names the sound match ({caps.get('sound')})", caps.get("sound") == ["bg"])

con.execute("DELETE FROM watch_state WHERE item_id IN (%s)" % ",".join(str(v) for v in made.values()))
tidy()
con.close()
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
raise SystemExit(1 if fails else 0)
