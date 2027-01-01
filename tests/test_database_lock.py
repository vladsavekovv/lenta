"""Another program opens LENTA's database while LENTA runs, and nothing LENTA saves afterwards is lost (1.40.2).

On Linux a program that closes a file gives up every lock it holds on that file, also those SQLite took through another
handle (sqlite.org, "How To Corrupt An SQLite Database File", 2.2). From 1.38.5 LENTA opened lenta.db as a plain file every
ten seconds, to see whether its disk was there. The next program that looked into the database then believed it was alone,
and removed the file LENTA was still writing its changes to: saved, answered with "ok", and gone.

Section 1 shows it with SQLite 3.45 (Ubuntu 24.04), not with 3.53. Section 2 shows it with any version.

    python3 tests/test_database_lock.py            LENTA_ROOT=<tree> runs it against another version
"""
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("LENTA_ROOT", str(Path(__file__).resolve().parents[1]))
ok = bad = 0


def check(what, good, more=""):
    global ok, bad
    ok, bad = ok + bool(good), bad + (not good)
    print(("  ok  " if good else "FAIL  ") + what + (f"  [{more}]" if more != "" and not good else ""), flush=True)


# Written down by the server itself: every time its own code opens the database or what belongs to it as a plain file.
# SQLite's own handles are not seen here, and they are the ones that are allowed.
HOOK = tempfile.mkdtemp(prefix="lenta-opens-")
OPENED = Path(HOOK) / "opened"
(Path(HOOK) / "sitecustomize.py").write_text(textwrap.dedent(f'''
    import os, sys
    def _see(event, args):
        if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            name = os.fsdecode(args[0])
            if os.path.basename(name) in ("lenta.db", "lenta.db-wal", "lenta.db-shm"):
                f, where = sys._getframe(1), []
                while f and len(where) < 4:
                    where.append(os.path.basename(f.f_code.co_filename) + ":" + f.f_code.co_name); f = f.f_back
                fd = os.open({str(OPENED)!r}, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                os.write(fd, (" < ".join(where) + "\\n").encode()); os.close(fd)
    sys.addaudithook(_see)
'''))
os.environ.update(SHELF_PATH=HOOK, LENTA_STORAGE_LOOK="0.5")
import shelf                                                                    # noqa: E402

DB = Path(shelf.DATA) / "lenta.db"
OTHER = ("import sqlite3,sys; c=sqlite3.connect(sys.argv[1],timeout=20); "
         "r=c.execute(\"SELECT value FROM settings WHERE key='server_name'\").fetchone(); c.close(); print(r[0] if r else '')")


def other():
    """What a program of its own finds in the database: opens it, reads, closes."""
    p = subprocess.run([sys.executable, "-I", "-c", OTHER, str(DB)], capture_output=True, text=True, timeout=60)
    return p.stdout.strip() or p.stderr.strip()[-200:]


def held(pid):
    """Files of the database this process still has open although they were deleted."""
    gone = set()
    for f in os.listdir(f"/proc/{pid}/fd"):
        try:
            at = os.readlink(f"/proc/{pid}/fd/{f}")
        except OSError:
            continue
        if at.startswith(str(DB)) and at.endswith("(deleted)"):
            gone.add(os.path.basename(at))
    return sorted(gone)


print(f"1. Another program looks into the database, and LENTA goes on saving (SQLite {sqlite3.sqlite_version})")
s = shelf.Server()
try:
    lost = []
    for n in range(1, 6):
        time.sleep(1.2)                                 # LENTA has looked after its disk at least once since
        other()
        s.admin("PUT", "/api/admin/settings", {"server_name": f"Name {n}"})
        if s.admin.status != 200:
            lost.append(f"{n}: refused with {s.admin.status}")
        elif (found := other()) != f"Name {n}":
            lost.append(f"{n}: others see {found!r}")
    check("every change LENTA said it saved is there for others, five times of five", not lost, lost)
    check("LENTA writes to no file that was deleted under it", not held(s.proc.pid), held(s.proc.pid))

    print("2. LENTA itself never opens the live database as a plain file")
    for path in ("/api/system", "/api/admin/overview", "/api/admin/settings", "/api/livetv/settings", "/api/libraries"):
        s.admin("GET", path)
    time.sleep(1.2)
    who = sorted(set(OPENED.read_text().splitlines())) if OPENED.exists() else []
    check("not once, on any page or in any job of its own", not who, who)
    # That the list above would not be empty for another reason:
    probe = subprocess.run([sys.executable, "-c", f"open({str(DB)!r},'rb').close()"], env={**os.environ, "PYTHONPATH": HOOK})
    check("and it would have been noticed", probe.returncode == 0 and OPENED.exists() and len(OPENED.read_text()) > 0)

    s.proc.terminate(); s.proc.wait(15)
    check("what was saved last is still there after LENTA has stopped", other() == "Name 5", other())
finally:
    s.stop()

WORK = textwrap.dedent('''
    import builtins, errno, json, os, sys
    sys.path.insert(0, os.environ["LENTA_ROOT"] + "/server")
    from lenta import config, db as D, storage as S
    config.ensure_dirs(); D.init_db()
    out = {}
    def fresh(): S._state.update(since=0.0, last=0.0, why="")
    S._look(); out["fine"] = S.away()
    # A share whose server has gone. What the system still remembers it goes on answering: the file is listed, and the page
    # of the database asked for is in memory. Only what has to go to the other machine fails.
    here, said = str(config.DATA_DIR), OSError(errno.EHOSTDOWN, "Host is down")
    real = {"open": builtins.open, "statvfs": os.statvfs}
    def gone(name):
        def f(path, *a, **k):
            if str(path).startswith(here): raise OSError(errno.EHOSTDOWN, "Host is down", str(path))
            return real[name](path, *a, **k)
        return f
    builtins.open, os.statvfs = gone("open"), gone("statvfs")
    S._look(); out["gone"] = S.away()
    builtins.open, os.statvfs = real["open"], real["statvfs"]
    fresh(); S._look(); out["again"] = S.away()
    os.rename(here, here + "-away"); S._look(); out["unmounted"] = S.away(); out["made"] = os.path.exists(here)
    os.rename(here + "-away", here); fresh(); S._look(); out["back"] = S.away()
    print("OUT" + json.dumps(out))
''')
print("3. And it still notices when the disk goes away")
with tempfile.TemporaryDirectory() as d:
    p = subprocess.run([sys.executable, "-c", WORK], capture_output=True, text=True, timeout=120,
                       env={**os.environ, "LENTA_DATA_DIR": d + "/data", "PYTHONPATH": ""})
    m = re.search(r"^OUT(.*)$", p.stdout, re.M)
    o = json.loads(m.group(1)) if m else {}
    if not o:
        print(p.stderr[-1500:])
    check("a disk that answers is fine", o.get("fine") is False, o)
    check("a share whose server is gone is noticed, although the system still remembers the file", o.get("gone") is True, o)
    check("and is fine again afterwards", o.get("again") is False, o)
    check("a share that is not mounted is noticed", o.get("unmounted") is True and o.get("made") is False, o)
    check("and is fine again afterwards", o.get("back") is False, o)

print(f"\n{ok} ok, {bad} failed")
sys.exit(1 if bad else 0)
