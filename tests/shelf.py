"""A small server of its own for a test: invented accounts and a shelf of titles, on its own port and its own data.

The shared test server's shelf changes with every test that ran before; a test that counts what a search
finds needs one that doesn't. Real titles, years and genres, because that is what the matching is about;
nothing in it came from TMDB. LENTA_ROOT points it at another version's tree, to see a test fail there.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(os.environ.get("LENTA_ROOT") or Path(__file__).resolve().parent.parent)
DATA = tempfile.mkdtemp(prefix="lenta-shelf-")
PASSWORD = "secret123"
MOVIES, BOXING, SHOWS, PRIVATE = 1, 2, 3, 4

# library | title | year | rating | genres | director | cast | topics | other names | overview
FILMS = [l.split("|") for l in """
1|The Terminator|1984|7.7|Action,Science Fiction|James Cameron|Arnold Schwarzenegger;Linda Hamilton|cyborg;time travel|Терминатор|
1|Terminator 2: Judgment Day|1991|8.1|Action,Science Fiction|James Cameron|Arnold Schwarzenegger;Edward Furlong|cyborg;time travel|Терминатор 2|
1|Interstellar|2014|8.5|Drama,Science Fiction|Christopher Nolan|Matthew McConaughey;Anne Hathaway|space;wormhole||
1|The Dark Knight|2008|8.5|Action,Crime|Christopher Nolan|Christian Bale;Heath Ledger|superhero;joker||
1|Halloween|1978|7.7|Horror,Thriller|John Carpenter|Jamie Lee Curtis|halloween;slasher|Хелоуин|
1|Hocus Pocus|1993|7.1|Comedy,Family,Fantasy|Kenny Ortega|Bette Midler|halloween;witch||
1|The Thing|1982|8.1|Horror,Science Fiction|John Carpenter|Kurt Russell|monster;alien||
1|The Lost Boys|1987|7.0|Horror,Comedy|Joel Schumacher|Kiefer Sutherland|vampire||
1|Bram Stoker's Dracula|1992|7.4|Romance,Horror|Francis Ford Coppola|Gary Oldman|vampire;love at first sight||
1|Home Alone|1990|7.5|Comedy,Family|Chris Columbus|Macaulay Culkin|christmas;burglar|Сам вкъщи|
1|Elf|2003|6.6|Comedy,Family,Fantasy|Jon Favreau|Will Ferrell|christmas;santa claus||
1|Die Hard|1988|7.8|Action,Thriller|John McTiernan|Bruce Willis|christmas;skyscraper|Умирай трудно|
1|It's a Wonderful Life|1946|8.3|Drama,Fantasy|Frank Capra|James Stewart|christmas;angel||
1|Notting Hill|1999|7.3|Romance,Comedy|Roger Michell|Julia Roberts;Hugh Grant|love;bookshop||
1|Hop|2011|5.7|Animation,Comedy,Family|Tim Hill|Russell Brand|easter bunny;easter||
1|Saving Private Ryan|1998|8.2|War,Drama|Steven Spielberg|Tom Hanks;Matt Damon|world war ii;d-day||
1|Forrest Gump|1994|8.5|Comedy,Drama|Robert Zemeckis|Tom Hanks|vietnam war||
1|Predator|1987|7.5|Science Fiction,Action|John McTiernan|Arnold Schwarzenegger|alien;jungle|Хищникът|
1|John Wick|2014|7.4|Action,Thriller|Chad Stahelski|Keanu Reeves|hitman||
1|Paddington|2014|7.0|Comedy,Family|Paul King|Ben Whishaw|bear;london||A young bear from Peru arrives at a railway station looking for a marmalade sandwich and a home.
2|Rocky|1976|7.8|Drama|John G. Avildsen|Sylvester Stallone|boxing;philadelphia||
2|Rocky II|1979|7.3|Drama|Sylvester Stallone|Sylvester Stallone|boxing||
2|Raging Bull|1980|8.0|Drama|Martin Scorsese|Robert De Niro|boxing||
4|The Santa Clause|1994|6.4|Comedy,Family|John Pasquin|Tim Allen|christmas;santa claus||
""".strip().split("\n")]

SEED = r'''
import json, os, sys, time
from lenta import db, auth
from lenta.config import ensure_dirs
ensure_dirs(); db.init_db()
db.set_setting("net_https_enabled", "0")
films, now = json.load(open(sys.argv[1])), time.time()
with db.db() as c:
    has = {r[1] for r in c.execute("PRAGMA table_info(libraries)")}
    for n, (name, kind) in enumerate([("Movies", "movies"), ("Boxing", "movies"), ("Shows", "shows"), ("Private", "movies")], 1):
        row = {"id": n, "name": name, "kind": kind, "paths": "[]", "position": n, "created_at": now}
        row = {k: v for k, v in row.items() if k in has}
        c.execute(f"INSERT INTO libraries ({','.join(row)}) VALUES ({','.join('?' * len(row))})", tuple(row.values()))
    def item(**k):
        k = {"added_at": now - 9e6, "updated_at": now, "sort_title": k["title"], "matched": 1, **k}
        return c.execute(f"INSERT INTO items ({','.join(k)}) VALUES ({','.join('?' * len(k))})", tuple(k.values())).lastrowid
    for lib, title, year, rating, genres, director, cast, topics, aka, overview in films:
        extra = {"directors": [director], "cast": [{"name": n, "character": "", "profile": f"/{abs(hash(n))}.jpg"} for n in cast.split(";")],
                 "keywords": topics.split(";"), "aka": [a for a in aka.split(";") if a]}
        i = item(library_id=int(lib), kind="movie", key=f"movie:{title}:{year}", title=title, original_title=title, year=int(year), rating=float(rating),
                 genres=json.dumps(genres.split(",")), overview=overview, extra=json.dumps(extra), backdrop=f"/{year}{lib}b.jpg", poster=f"/{year}{lib}p.jpg", runtime=100)
        c.execute("INSERT INTO files (item_id, library_id, path, size, mtime, duration, added_at) VALUES (?,?,?,1,1,6000,?)", (i, int(lib), f"/shelf/{i}.mkv", now))
    s = item(library_id=3, kind="show", key="show:bb", title="The Big Bang Theory", original_title="The Big Bang Theory", year=2007, rating=7.9,
             genres='["Comedy"]', extra=json.dumps({"creators": ["Chuck Lorre"], "cast": [{"name": "Jim Parsons"}], "keywords": ["nerd"]}))
    se = item(library_id=3, kind="season", key="s1", title="Season 1", parent_id=s, parent_index=1, index_number=1)
    e = item(library_id=3, kind="episode", key="e1", title="The Luminous Fish Effect", parent_id=se, parent_index=1, index_number=1, runtime=22)
    c.execute("INSERT INTO files (item_id, library_id, path, size, mtime, duration, added_at) VALUES (?,3,'/shelf/e1.mkv',1,1,1300,?)", (e, now))
'''

# As "python -m lenta", but blind to a TV tuner in the machine the test runs on. A real one became source number 1 before the
# test could put its own there (1.40.2), and a test has no business with it.
START = """
import runpy
from lenta import dvb
dvb.DVB_ROOT = "/nonexistent/dvb"
runpy.run_module("lenta", run_name="__main__", alter_sys=True)
"""


class Server:
    def __init__(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.env = {**os.environ, "LENTA_DATA_DIR": DATA, "LENTA_PORT": str(self.port), "LENTA_HOST": "127.0.0.1", "LENTA_ALLOW_ROOT": "1",
                    "PYTHONPATH": os.pathsep.join(x for x in (str(ROOT / "server"), os.environ.get("SHELF_PATH")) if x), "LENTA_TMDB_KEY": ""}
        films = Path(DATA) / "films.json"
        films.write_text(json.dumps(FILMS))
        subprocess.run([sys.executable, "-c", SEED, str(films)], env=self.env, check=True)
        self.log = open(Path(DATA) / "log", "w")
        self.proc = subprocess.Popen([sys.executable, "-c", START], env=self.env, stdout=self.log, stderr=self.log)
        for _ in range(120):
            try:
                urllib.request.urlopen(self.base + "/api/server", timeout=2)
                break
            except OSError:
                time.sleep(.25)
        self.admin = self.client()
        self.admin("POST", "/api/setup", {"username": "admin", "password": PASSWORD})
        self.admin("POST", "/api/auth/login", {"username": "admin", "password": PASSWORD})
        self.admin("POST", "/api/admin/users", {"username": "guest", "password": PASSWORD, "all_libraries": False, "library_ids": [MOVIES, BOXING, SHOWS]})
        self.guest = self.client()
        self.guest("POST", "/api/auth/login", {"username": "guest", "password": PASSWORD})

    def client(self):
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

        def ask(method, path, body=None, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
            req = urllib.request.Request(self.base + path, method=method, data=data, headers={"content-type": kind})
            try:
                with opener.open(req, timeout=30) as r:
                    raw = r.read()
                    ask.status = r.status
            except urllib.error.HTTPError as e:
                raw, ask.status = e.read(), e.code
            try:
                return json.loads(raw)
            except ValueError:
                return raw
        ask.status = 0
        return ask

    def sql(self, q, params=()):
        import sqlite3
        con = sqlite3.connect(Path(DATA) / "lenta.db", timeout=20)
        with con:
            got = con.execute(q, params).fetchall()
        con.close()
        return got

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
