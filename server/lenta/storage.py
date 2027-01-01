"""When the disk under LENTA goes away and comes back (1.38.5).

The data folder can be on another machine. When that machine restarts, every file LENTA holds open on it is dead, and
stays dead after it is back: the database answered "disk I/O error" to every page until LENTA was restarted by hand
(Vlad, 28 Dec, after updating his NAS). Three things together deal with it:

  - db.py throws its connections away on such an error and opens new ones, so a short hiccup heals by itself;
  - pages are told what is the matter (503, tried again by the page itself) instead of "an unexpected error";
  - this watcher looks every few seconds whether the folder answers. After a real outage, once a fresh look at the
    database succeeds, LENTA starts itself anew: jobs that ran into the outage may have ended, and pretending otherwise
    is how one half of a server quietly stops working.
"""
import errno
import logging
import os
import sqlite3
import subprocess
import sys
import threading
import time

from .config import DATA_DIR, DB_PATH

log = logging.getLogger("lenta.storage")

LOOK_EVERY = float(os.environ.get("LENTA_STORAGE_LOOK", "10"))
MIN_UPTIME = float(os.environ.get("LENTA_STORAGE_UPTIME", "120"))   # a disk that keeps failing is not answered with a loop
GIVE_UP = 600           # still nothing after this long: leave it to whatever keeps LENTA running to try from the outside
SHORT = float(os.environ.get("LENTA_STORAGE_SHORT", "20"))     # an outage no longer than this needs no new start
MESSAGE = ("LENTA can't reach its data folder: the disk or network storage it is on does not answer. "
           "It goes on by itself as soon as the storage is back.")

_AWAY = {errno.EIO, errno.ESTALE, errno.ENOTCONN, errno.EHOSTDOWN, errno.EHOSTUNREACH, errno.ENODEV, errno.ENXIO,
         errno.ETIMEDOUT, errno.EREMOTEIO, errno.ENETDOWN, errno.ENETUNREACH}
# IOERR, CANTOPEN, PROTOCOL; and READONLY only when it is said of a file that was moved from under us. Not CORRUPT: a
# damaged database is no outage, and starting again would not mend it.
_CODES = {10, 14, 15}
_READONLY_MOVED = 1032

_started = time.monotonic()
_lock = threading.Lock()
_state = {"since": 0.0, "last": 0.0, "why": ""}


def is_away(exc: BaseException) -> bool:
    if isinstance(exc, sqlite3.Error):
        code = getattr(exc, "sqlite_errorcode", None) or 0
        return (code & 0xFF) in _CODES or code == _READONLY_MOVED
    if not isinstance(exc, OSError) or exc.errno not in _AWAY:
        return False
    # A film can be on a disk of its own, and that one failing says nothing about ours.
    return away() or exc.filename is None or str(exc.filename).startswith(str(DATA_DIR))


def failed(exc: BaseException) -> None:
    """Something could not be read or written because the storage is away."""
    with _lock:
        _state["last"] = time.monotonic()
        _state["why"] = str(exc)
        if _state["since"]:
            return
        _state["since"] = _state["last"]
    log.error("The data folder %s does not answer (%s). Waiting for it to come back.", DB_PATH.parent, exc)


def away() -> bool:
    return bool(_state["since"])


_LOOK = """import sqlite3,sys
c=sqlite3.connect('file:'+sys.argv[1]+'?mode=rw',uri=True,timeout=10)
c.execute('SELECT COUNT(*) FROM settings').fetchone()"""


def _fresh_look() -> bool:
    """Can a program that has nothing open yet read the database? Asked of another process, because one that hangs on
    a dead share cannot be interrupted, and because this one's view may be the stale one."""
    from urllib.parse import quote
    try:
        return subprocess.run([sys.executable, "-I", "-c", _LOOK, quote(str(DB_PATH))], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=30).returncode == 0
    except (subprocess.SubprocessError, OSError):
        return False


def _look() -> None:
    """One look from inside: is the file there, does its disk answer, and does the database?

    Never open() the database here or anywhere else in LENTA, not even to read: closing it gives up every lock this
    process holds on the file, SQLite's too. The next program that looks into the database then takes itself for the
    only one and removes the file our changes are still being written to (1.38.5 to 1.40.1)."""
    from .db import _drop_connections, db
    try:
        os.stat(DB_PATH)
        os.statvfs(DATA_DIR)                        # a share may answer the line above from memory, this one it cannot
        with db() as con:
            con.execute("SELECT value FROM settings LIMIT 1").fetchone()
    except FileNotFoundError as exc:                # the share is not mounted: the folder itself is gone
        failed(exc)
        _drop_connections()                         # what is open still points at the share that was there before
    except (sqlite3.Error, OSError) as exc:
        if is_away(exc):
            failed(exc)


def _step() -> str:
    _look()
    if not away():
        return "fine"
    if not _fresh_look():
        with _lock:
            _state["last"] = time.monotonic()
        # A folder mounted anew outside is not always seen by a program that was running before (a container never
        # sees it). Whoever keeps LENTA running starts it again, as often as it takes.
        kept = os.environ.get("INVOCATION_ID") or os.path.exists("/.dockerenv")
        return "leave" if kept and _state["last"] - _state["since"] > GIVE_UP else "away"
    lasted = time.monotonic() - _state["since"]
    if lasted > SHORT:
        if time.monotonic() - _started < MIN_UPTIME:
            return "away"
        log.warning("The data folder is back after %d s: starting LENTA anew.", lasted)
        return "restart"
    if time.monotonic() - _state["last"] < LOOK_EVERY / 2:
        return "away"                               # this process still fails: look once more before believing it
    log.info("The data folder is back after %d s.", lasted)
    with _lock:
        _state["since"] = 0.0
    return "back"


def _start_anew() -> None:
    from . import livestream, transcode
    for stop in (transcode.stop_all, livestream.stop_all):
        t = threading.Thread(target=stop, daemon=True)      # neither may keep us from starting
        t.start()
        t.join(8)
    for h in logging.getLogger().handlers:
        try:
            h.flush()
        except (OSError, ValueError):
            pass
    # The same process, begun again: works under systemd, in a container and by hand alike.
    os.execv(sys.executable, [sys.executable, *sys.orig_argv[1:]])


def _watch() -> None:
    while True:
        time.sleep(LOOK_EVERY)
        try:
            what = _step()
            if what == "restart":
                _start_anew()
            elif what == "leave":
                log.error("The data folder has not answered for %d minutes. Stopping, to be started again.", GIVE_UP / 60)
                os._exit(75)
        except Exception:                           # the one thread that must outlive everything
            log.exception("Looking after the data folder failed")


def start() -> None:
    threading.Thread(target=_watch, name="lenta-storage", daemon=True).start()
