"""OpenSubtitles drops LENTA's sign-in, and LENTA signs in again (1.26.9).

Vlad's server, 16 Nov 2026: subtitles stopped downloading and Settings › Subtitles › Test said "Invalid
token". The journal: downloads fine until 01:00 (13 of 20 left for the day), then from 12:09 every request
"HTTP 401: Invalid token". Not the daily limit — OpenSubtitles had dropped the sign-in, and LENTA, which
keeps a token for 20 hours, went on sending the dead one until `systemctl restart lenta`.

This runs the real `opensubtitles.OpenSubtitles` against a stand-in service whose sign-ins can be made
invalid at any moment, and holds:
  1. a refused token is forgotten, LENTA signs in again once and the download goes through;
  2. if signing in again fails, the download goes ahead without the account, as a failed sign-in always did;
  3. the Test button signs in afresh every time, so it reports the sign-in as it is now;
  4. nothing else changed: the daily limit is still "limit" and is not mistaken for a sign-in problem, a
     refused API key is still reported, a key with no account still downloads without signing in, and a
     token still valid is reused rather than signing in on every download.
"""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


# ---- the stand-in -----------------------------------------------------------------------------------
S = {"valid": set(), "issued": 0, "logins": 0, "password_ok": True, "download": "ok", "key_ok": True, "calls": []}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _token(self):
        a = self.headers.get("Authorization") or ""
        return a[7:] if a.startswith("Bearer ") else None

    def do_GET(self):
        S["calls"].append(("GET", self.path, self._token()))
        if not S["key_ok"]:
            return self._send(403, {"message": "You cannot consume this service"})
        if self.path.endswith("/infos/formats"):
            return self._send(200, {"data": {"output_formats": ["srt"]}})
        if self.path.endswith("/infos/user"):
            if self._token() not in S["valid"]:
                return self._send(401, {"message": "Invalid token"})
            return self._send(200, {"data": {"username": "saveka", "allowed_downloads": 20, "remaining_downloads": 13}})
        if self.path.startswith("/file/"):
            body = b"1\n00:00:01,000 --> 00:00:02,000\nhello\n"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self._send(404, {"message": "no"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        S["calls"].append(("POST", self.path, self._token()))
        if self.path.endswith("/login"):
            S["logins"] += 1
            if not S["password_ok"]:
                return self._send(401, {"message": "Error, invalid username/password"})
            S["issued"] += 1
            tok = f"T{S['issued']}"
            S["valid"].add(tok)
            return self._send(200, {"token": tok, "user": {"allowed_downloads": 20}})
        if self.path.endswith("/download"):
            tok = self._token()
            if tok is not None and tok not in S["valid"]:
                return self._send(401, {"message": "invalid token"})
            if S["download"] == "limit":
                return self._send(406, {"message": "You have downloaded your allowed 20 subtitles for 24h"})
            port = self.server.server_address[1]
            return self._send(200, {"link": f"http://127.0.0.1:{port}/file/{body.get('file_id')}",
                                    "file_name": "x.srt", "remaining": 12})
        self._send(404, {"message": "no"})


fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=fake.serve_forever, daemon=True).start()
os.environ["LENTA_OPENSUBTITLES_API"] = f"http://127.0.0.1:{fake.server_address[1]}/api/v1"
os.environ.setdefault("LENTA_DATA_DIR", tempfile.mkdtemp(prefix="lenta-ostok-"))
sys.path.insert(0, str(ROOT / "server"))
from lenta import opensubtitles as osub          # noqa: E402

import httpx                                      # noqa: E402


def client(username="saveka", password="secret"):
    c = osub.OpenSubtitles.__new__(osub.OpenSubtitles)     # settings come from the database; set them here
    c.key, c.username, c.password = "test-key", username, password
    c.client = httpx.Client(timeout=10, follow_redirects=True)
    return c


def reset():
    S.update(valid=set(), issued=0, logins=0, password_ok=True, download="ok", key_ok=True, calls=[])
    osub._token.update(value=None, base=None, user=None, expires=0.0)


def attempt(fn, *a):
    """Run one call and hand back (answer, error) — an old version raising must read as red checks, not a traceback."""
    try:
        return fn(*a), None
    except osub.SubtitleError as exc:
        return None, exc


def downloads():
    return [(m, tok) for m, p, tok in S["calls"] if p.endswith("/download")]


print("1. a refused sign-in: forget it, sign in again, download")
reset()
c = client()
got, _ = attempt(c.download, "1001")
data = got and got[0]
check(f"a first download signs in once and works ({S['logins']} sign-in, {downloads()})",
      data and S["logins"] == 1 and downloads() == [("POST", "T1")])
S["calls"].clear()
attempt(c.download, "1002")
check(f"a second download reuses the token, no new sign-in ({S['logins']} sign-ins)", S["logins"] == 1 and downloads() == [("POST", "T1")])
S["valid"].clear()                                 # OpenSubtitles drops the sign-in, as on 16 Nov at 12:09
S["calls"].clear()
try:
    data, _ = c.download("1003")
    err = None
except osub.SubtitleError as exc:
    data, err = None, str(exc)
check(f"after OpenSubtitles drops the sign-in, the download still goes through ({err!r})", bool(data) and err is None)
check(f"…by signing in again once: refused with the old token, then accepted with a new one ({downloads()})",
      downloads() == [("POST", "T1"), ("POST", "T2")] and S["logins"] == 2)
check(f"…and the new token is kept ({osub._token['value']})", osub._token["value"] == "T2")
S["calls"].clear()
attempt(c.download, "1004")
check(f"the next download uses the new token with no further sign-in ({S['logins']}, {downloads()})",
      S["logins"] == 2 and downloads() == [("POST", "T2")])

print("2. signing in again fails: download without the account")
S["valid"].clear()
S["password_ok"] = False
S["calls"].clear()
try:
    data, _ = c.download("1005")
    err = None
except osub.SubtitleError as exc:
    data, err = None, str(exc)
check(f"the download still goes through ({err!r})", bool(data) and err is None)
check(f"…the last attempt carried no token ({downloads()})", downloads() and downloads()[-1] == ("POST", None))

print("3. the Test button signs in afresh")
reset()
c = client()
attempt(c.test)
r2 = attempt(c.test)[0] or {}
check(f"each press signs in ({S['logins']} sign-ins for two presses)", S["logins"] == 2)
check(f"and reports the account ({r2})", r2.get("user") == "saveka" and r2.get("remaining") == 13)
S["valid"].clear()
try:
    r3 = c.test()
    err = None
except osub.SubtitleError as exc:
    r3, err = None, str(exc)
check(f"a dropped sign-in no longer shows as 'Invalid token' ({err!r}, {r3})", err is None and (r3 or {}).get("user") == "saveka")
S["password_ok"] = False
try:
    c.test()
    err = None
except osub.SubtitleError as exc:
    err = str(exc)
check(f"a wrong password is still reported as a failed login ({err!r})",
      err is not None and "login failed" in err)

print("4. what worked before")
reset()
c = client()
S["download"] = "limit"
S["calls"].clear()
try:
    c.download("2001")
    kind = None
except osub.SubtitleError as exc:
    kind = exc.kind
check(f"the daily limit is still 'limit' ({kind})", kind == "limit")
check(f"…and is not taken for a sign-in problem: one download request, one sign-in ({len(downloads())}, {S['logins']})",
      len(downloads()) == 1 and S["logins"] == 1)
reset()
c = client(username="", password="")
got, _ = attempt(c.download, "3001")
data = got and got[0]
check(f"an API key with no account downloads without signing in ({S['logins']} sign-ins, {downloads()})",
      bool(data) and S["logins"] == 0 and downloads() == [("POST", None)])
reset()
S["key_ok"] = False
try:
    client().test()
    err = None
except osub.SubtitleError as exc:
    err = str(exc)
check(f"a refused API key is still reported ({err!r})", err is not None and "consume" in err)

fake.shutdown()
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
raise SystemExit(1 if fails else 0)
