"""The data folder's disk goes away while LENTA runs, and comes back (1.38.5).

The outage is made the way a restarted NAS makes it: every file the server has open is dead for good, while the same file
opened anew is fine. On 1.38.4 every page answered "unexpected error" from then on, until somebody restarted LENTA.

    python3 tests/test_storage_away.py            LENTA_ROOT=<tree> runs it against another version
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("LENTA_ROOT", str(Path(__file__).resolve().parents[1]))
ROOT = Path(os.environ["LENTA_ROOT"])
ok = bad = 0


def check(what, good, more=""):
    global ok, bad
    ok, bad = ok + bool(good), bad + (not good)
    print(("  ok  " if good else "FAIL  ") + what + (f"  [{more}]" if more and not good else ""), flush=True)


WORK = textwrap.dedent('''
    import os, sys, json, threading, time, asyncio
    sys.path.insert(0, os.environ["LENTA_ROOT"] + "/server")
    from fastapi.testclient import TestClient
    from lenta import db as D, config
    from lenta.main import app
    config.ensure_dirs(); D.init_db()
    out = {}
    def kill():                       # what a restarted NAS leaves behind: open files that answer nothing any more
        n = 0
        for f in os.listdir("/proc/self/fd"):
            try: at = os.readlink("/proc/self/fd/" + f)
            except OSError: continue
            if at.startswith(str(config.DB_PATH)):
                dead = os.open("/dev/null", os.O_WRONLY); os.dup2(dead, int(f)); os.close(dead); n += 1
        return n
    c = TestClient(app, raise_server_exceptions=False)      # no "with": the background threads stay out of it
    D.set_setting("server_name", "Before")
    out["before"] = c.get("/api/server").status_code
    held = threading.Event(); go = threading.Event(); said = []
    def other():                      # a thread in the middle of its own piece of work when it happens
        try:
            with D.db() as con:
                con.execute("SELECT 1 FROM settings").fetchone(); held.set(); go.wait(10)
                con.execute("UPDATE settings SET value = value")
        except Exception as e: said.append(type(e).__name__)
        try: said.append(D.get_setting("server_name"))
        except Exception as e: said.append(str(e))
    t = threading.Thread(target=other); t.start(); held.wait(5)
    out["dead"] = kill(); go.set(); t.join()
    r = [c.get("/api/server") for _ in range(6)]
    out["codes"] = [x.status_code for x in r]
    out["first"] = [x.json().get("detail") for x in r if x.status_code != 200][:1]
    out["reason"] = [x.headers.get("x-lenta-reason") for x in r if x.status_code != 200][:1]
    out["other"] = said
    try:
        D.set_setting("server_name", "After"); out["write"] = D.get_setting("server_name")
    except Exception as e: out["write"] = str(e)
    def many():
        try: D.set_setting("n", str(time.time())); res.append(1)
        except Exception as e: res.append(str(e))
    res = []; ts = [threading.Thread(target=many) for _ in range(30)]; [x.start() for x in ts]; [x.join() for x in ts]
    out["many"] = sum(x == 1 for x in res)
    print("OUT" + json.dumps(out))
''')

print("1. Every open file dies; the same file opened anew is fine")
with tempfile.TemporaryDirectory() as d:
    p = subprocess.run([sys.executable, "-c", WORK], capture_output=True, text=True, timeout=180,
                       env={**os.environ, "LENTA_DATA_DIR": d})
    m = re.search(r"^OUT(.*)$", p.stdout, re.M)
    o = json.loads(m.group(1)) if m else {}
    if not o:
        print(p.stderr[-1500:])
    check("the server answers before", o.get("before") == 200)
    check("and the outage is a real one", (o.get("dead") or 0) > 0 and any(c != 200 for c in o.get("codes", [])) or o.get("other", [""])[0] not in ("", "After", "Before"), o)
    check("the pages come back by themselves", o.get("codes", [0])[-1] == 200, o.get("codes"))
    check("at the latest at the second try", all(c == 200 for c in o.get("codes", [0])[1:]), o.get("codes"))
    check("a page asked in between is told what is the matter", not o.get("first") or "data folder" in str(o["first"][0]), o.get("first"))
    check("and may try again by itself (503)", all(c in (200, 503) for c in o.get("codes", [0])), o.get("codes"))
    check("a job that was busy at that moment fails, and its thread works again", len(o.get("other", [])) == 2 and o["other"][1] == "Before", o.get("other"))
    check("writing works again", o.get("write") == "After", o.get("write"))
    check("from thirty threads at once as well", o.get("many") == 30, o.get("many"))

print("2. The folder is gone for a while: LENTA waits, says so, and starts anew when it is back")
import shelf                                                                    # noqa: E402
import urllib.request, urllib.error                                             # noqa: E402

os.environ.update(LENTA_STORAGE_LOOK="1", LENTA_STORAGE_SHORT="4", LENTA_STORAGE_UPTIME="3")
s = shelf.Server()


def ask():
    try:
        with urllib.request.urlopen(s.base + "/api/server", timeout=20) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
    except OSError as e:
        return 0, str(e)


try:
    data = Path(shelf.DATA)
    proc = getattr(s, "proc", None) or getattr(s, "p", None)
    pid = proc.pid
    check("the server runs", ask()[0] == 200)
    time.sleep(4)
    away = data.with_name(data.name + "-away")
    data.rename(away)
    time.sleep(9)
    code, said = ask()
    check("a page is told that the data folder does not answer", code == 503 and "data folder" in said, (code, said[:120]))
    check("no empty library is begun in its place", not (data / "lenta.db").exists())
    if data.exists():
        import shutil; shutil.rmtree(data)
    away.rename(data)
    until, back = time.time() + 40, False
    while time.time() < until and not back:
        time.sleep(1)
        back = ask()[0] == 200
    check("it is back without anybody's help", back)
    time.sleep(6)
    text = (data / "log").read_text(errors="replace")
    check("having started anew, as the log says", "starting LENTA anew" in text, text[-300:])
    check("in the same process, so nothing outside has to notice", proc.poll() is None)
    check("and it goes on answering", ask()[0] == 200)
finally:
    s.stop()

print("3. The service: the share is never pinned, and nothing starts without the folder")
unit, sh = (ROOT / "deploy/lenta.service").read_text(), (ROOT / "deploy/datadir.sh").read_text()


def render(folder):
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "env").write_text("")
        script = sh.replace("/etc/systemd/system/lenta.service", t + "/out")
        (Path(t) / "d.sh").write_text(script)
        subprocess.run(["bash", "-c", f'SERVICE_USER=u SERVICE_GROUP=g; source {t}/d.sh; ENV_FILE={t}/env; render_unit "{ROOT}/deploy/lenta.service" "{folder}"'],
                       capture_output=True)
        try:
            return (Path(t) / "out").read_text()
        except OSError:
            return ""


u = render("/mnt/nas/movies/lenta")
check("a share under /mnt is not named", re.search(r"^ReadWritePaths=\s*$", u, re.M), re.findall(r"^ReadWritePaths.*", u, re.M))
check("a folder under /home still is, or it could not be written", "ReadWritePaths=/home/x/lenta" in render("/home/x/lenta"))
check("LENTA starts only when the folder is there", 'ExecStartPre=/usr/bin/test -d "/mnt/nas/movies/lenta"' in u)
check("and is tried again for as long as it takes", "StartLimitIntervalSec=0" in u and "Restart=on-failure" in u)
check("nothing in it is left unfilled", u and "@" not in re.sub(r"@system-service", "", u))

print(f"\n{ok} ok, {bad} failed")
sys.exit(1 if bad else 0)
