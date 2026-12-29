"""Subtitles uploaded by hand: one file, or a .zip of them (1.31.0).

Vlad, 2 Dec 2026: "there is no way I can manually upload subtitles … we currently have available subtitles
that comes with the movie + online search - we also need to add Upload option where I upload a zip file with
subtitles and Lenta adds them". Bulgarian subtitle sites hand out archives, often with a whole season in one,
often in Windows-1251, sometimes MicroDVD .sub counted in frames.

What this holds:
  1. a .zip with two languages, a readme, macOS junk and a VobSub picture .sub: the two text files become
     tracks, the language read from each file's name, the picture file left out with a reason;
  2. the tracks are in the film's answer as provider "upload", play as WebVTT, and Windows-1251 Cyrillic
     arrives as readable text;
  3. one bare .srt takes the language chosen; with none chosen and none in its name it is refused;
  4. MicroDVD .sub plays at the film's own frame rate, short files included;
  5. a season's .zip on an episode keeps only that episode's file;
  6. the same file twice is not added twice;
  7. a damaged archive, a non-subtitle file, text that is not a subtitle, a body over 20 MB and a member
     over 5 MB are refused; a member's path cannot leave the subtitle folder; .rar (4 and 5) and .7z are
     opened through libarchive, and without libarchive a RAR is refused with the way round it;
  8. permissions: a viewer cannot upload to a library he cannot see, can remove his own upload, cannot
     remove the administrator's; no assistant key can upload (Jarvis only reads);
  9. an uploaded track counts as "existing" for the automatic search, and Remove deletes the file;
 10. the browser: the subtitle dialog adds a file and lists it as Uploaded; the player's menu offers
     Upload… — and does not on a television, which has no file to pick.
Needs /tmp/claude-0/intro/uplive.sh. It is an environment dependency, not part of the repo.
"""
import asyncio
import io
import json
import os
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get("LENTA_TEST_BASE", "http://127.0.0.1:8597")
DB = Path(os.environ.get("LENTA_TEST_DB", "/tmp/claude-0/intro/data/lenta.db"))
fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


if BASE.endswith(":8597"):
    subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], timeout=180, stdout=subprocess.DEVNULL,
                   env={k: v for k, v in os.environ.items() if k != "LENTA_DATA_DIR"})


def http(method, path, body=None, headers=None, opener=None, raw=None, timeout=60):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    kind = "application/octet-stream" if raw is not None else "application/json"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": kind, **(headers or {})})
    try:
        with (opener or urllib.request.build_opener()).open(req, timeout=timeout) as r:
            text = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(text) if text else {}
            except ValueError:
                return r.status, text
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except ValueError:
            return e.code, {}
    except Exception as e:                                # noqa: BLE001 — a dead server is a red check
        return 0, {"detail": str(e)}


def signed_in(user):
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    ok = http("POST", "/api/auth/login", {"username": user, "password": "secret123"}, opener=op)[0] == 200
    return op, ok


def zipped(members):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members:
            z.writestr(name, data)
    return buf.getvalue()


def rar4(files):
    """A RAR 4 archive with the files stored, built by hand: nothing here can write RAR."""
    import struct
    import zlib

    def block(kind, flags, body):
        raw = struct.pack("<BHH", kind, flags, 7 + len(body)) + body
        return struct.pack("<H", zlib.crc32(raw) & 0xffff) + raw
    out = b"Rar!\x1a\x07\x00" + block(0x73, 0, b"\x00" * 6)
    for name, data in files:
        n = name.encode()
        head = struct.pack("<IIBIIBBHI", len(data), len(data), 3, zlib.crc32(data), 0x5a210000, 20, 0x30, len(n), 0o100644)
        out += block(0x74, 0x8000, head + n) + data
    return out + block(0x7b, 0x4000, b"")


def sevenz(files):
    """A 7z archive, written by libarchive itself."""
    import ctypes
    import ctypes.util
    lib = ctypes.CDLL(ctypes.util.find_library("archive") or "libarchive.so.13")
    p = ctypes.c_void_p
    lib.archive_write_new.restype = lib.archive_entry_new.restype = p
    for fn in ("archive_write_set_format_7zip", "archive_write_close", "archive_write_free", "archive_entry_free"):
        getattr(lib, fn).argtypes = [p]
    lib.archive_write_open_memory.argtypes = [p, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    lib.archive_entry_set_pathname.argtypes = [p, ctypes.c_char_p]
    lib.archive_entry_set_size.argtypes = [p, ctypes.c_longlong]
    lib.archive_entry_set_filetype.argtypes = lib.archive_entry_set_perm.argtypes = [p, ctypes.c_uint]
    lib.archive_write_header.argtypes = [p, p]
    lib.archive_write_data.argtypes = [p, ctypes.c_char_p, ctypes.c_size_t]
    a = lib.archive_write_new()
    lib.archive_write_set_format_7zip(a)
    buf, used = ctypes.create_string_buffer(16 << 20), ctypes.c_size_t()
    lib.archive_write_open_memory(a, buf, len(buf), ctypes.byref(used))
    for name, data in files:
        e = lib.archive_entry_new()
        lib.archive_entry_set_pathname(e, name.encode())
        lib.archive_entry_set_size(e, len(data))
        lib.archive_entry_set_filetype(e, 0o100000)
        lib.archive_entry_set_perm(e, 0o644)
        lib.archive_write_header(a, e)
        lib.archive_write_data(a, data, len(data))
        lib.archive_entry_free(e)
    lib.archive_write_close(a)
    lib.archive_write_free(a)
    return buf.raw[:used.value]


def detail(r):
    d = r.get("detail") if isinstance(r, dict) else None
    return d if isinstance(d, str) else json.dumps(d)


con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
FILM = con.execute("SELECT i.id, f.id AS fid, i.library_id FROM items i JOIN files f ON f.item_id = i.id "
                   "WHERE i.kind = 'movie' ORDER BY i.id LIMIT 1").fetchone()
EP = con.execute("SELECT i.id, f.id AS fid, i.library_id, i.parent_index, i.index_number FROM items i "
                 "JOIN files f ON f.item_id = i.id WHERE i.kind = 'episode' AND i.parent_index = 1 "
                 "AND i.index_number = 2 ORDER BY i.id LIMIT 1").fetchone()
check(f"a film ({FILM and FILM['id']}) and an episode S01E02 ({EP and EP['id']}) to work on", bool(FILM and EP))
if not (FILM and EP):
    sys.exit(1)
before = {r[0] for r in con.execute("SELECT id FROM subtitle_downloads")}

admin, ok = signed_in("admin")
check("the administrator signs in", ok)
A = lambda m, p, b=None, raw=None: http(m, p, b, opener=admin, raw=raw)       # noqa: E731


def up(item, raw, name, language="", who=None, fid=None):
    q = urllib.parse.urlencode({k: v for k, v in (("item_id", item), ("name", name), ("language", language),
                                                   ("file_id", fid)) if v not in (None, "")})
    return http("POST", f"/api/subtitles/upload?{q}", raw=raw, opener=who or admin)


SRT_EN = b"1\r\n00:00:01,000 --> 00:00:02,500\r\nHello there\r\n\r\n2\r\n00:00:03,000 --> 00:00:04,000\r\nSecond line\r\n"
SRT_BG = "1\n00:00:01,000 --> 00:00:02,500\nЗдравей, свят\n\n2\n00:00:03,000 --> 00:00:04,000\nВтори ред\n".encode("cp1251")
VOBSUB = b"\x00\x00\x01\xba" + bytes(range(256)) * 8


def vtt(fid, key):
    return A("GET", f"/api/subs/{fid}/{key}.vtt")


try:
    print("1. a .zip with two languages and things that are not subtitles")
    pack = zipped([("Real.Film.2011.1080p.bg.srt", SRT_BG), ("Real.Film.2011.1080p.en.srt", SRT_EN),
                   ("readme.txt", b"from subs site"), ("__MACOSX/._Real.Film.2011.bg.srt", b"junk"),
                   ("Real.Film.2011.idx", b"# VobSub index file"), ("Real.Film.2011.sub", VOBSUB)])
    code, r = up(FILM["id"], pack, "Real.Film.2011.zip")
    added = r.get("added", []) if isinstance(r, dict) else []
    check(f"it is accepted ({code} {'' if code == 200 else detail(r)})", code == 200)
    check(f"two tracks added, Bulgarian and English from the file names ({sorted(a.get('lang') for a in added)})",
          sorted(a.get("lang") for a in added) == ["bg", "en"])
    skipped = r.get("skipped", []) if isinstance(r, dict) else []
    check(f"the picture-based .sub is left out and says why ({skipped})",
          any(s["name"] == "Real.Film.2011.sub" and "VobSub" in s["reason"] for s in skipped))
    check("the readme, the index and the macOS junk are passed over quietly",
          not any(s["name"] in ("readme.txt", "Real.Film.2011.idx") or s["name"].startswith("._") for s in skipped))
    check("each added track is marked provider upload", added and all(a.get("provider") == "upload" for a in added))

    print("2. they are the film's tracks and play")
    code, item = A("GET", f"/api/items/{FILM['id']}")
    subs = [s for f in (item.get("files") or []) for s in f.get("subtitles", [])] if isinstance(item, dict) else []
    ups = [s for s in subs if s.get("provider") == "upload"]
    check(f"the film's answer lists both ({len(ups)})", len(ups) == 2)
    bg = next((a for a in added if a.get("lang") == "bg"), {})
    code, text = vtt(FILM["fid"], bg.get("key"))
    check(f"the Bulgarian track plays as WebVTT ({code})", code == 200 and isinstance(text, str) and text.startswith("WEBVTT"))
    check("Windows-1251 Cyrillic arrives readable", isinstance(text, str) and "Здравей, свят" in text)

    print("3. one bare .srt")
    other = SRT_EN.replace(b"Hello there", b"Bare file, chosen language")
    code, r = up(FILM["id"], other, "Film.srt", language="de")
    check(f"the chosen language is used when the name says none ({[a.get('lang') for a in r.get('added', [])] if code == 200 else detail(r)})",
          code == 200 and [a.get("lang") for a in r["added"]] == ["de"])
    code, r = up(FILM["id"], SRT_EN.replace(b"Hello", b"Nobody said"), "Film.srt")
    check(f"with no language anywhere it asks which ({code}: {detail(r)})", code == 400 and "language" in detail(r).lower())
    code, r = up(FILM["id"], SRT_EN.replace(b"Hello", b"Name wins"), "It.Follows.2014.srt", language="fr")
    check("a title word is not taken for a language code (It.Follows → the chosen French)",
          code == 200 and [a.get("lang") for a in r["added"]] == ["fr"])

    print("4. MicroDVD .sub plays at the film's frame rate")
    fps = con.execute("SELECT fps FROM files WHERE id = ?", (FILM["fid"],)).fetchone()[0]
    mdvd = f"{{{int(fps)}}}{{{int(fps * 2)}}}Frame-counted line\n".encode()
    code, r = up(FILM["id"], mdvd, "Film.bg.sub")
    key = r["added"][0]["key"] if code == 200 and r.get("added") else None
    check(f"a one-line MicroDVD file is accepted ({code} {'' if code == 200 else detail(r)})", bool(key))
    code, text = vtt(FILM["fid"], key) if key else (0, "")
    check(f"…and its frame {int(fps)} lands on second 1 at the film's {fps:g} fps ({(text or '')[:80]!r})",
          code == 200 and "00:01.000 --> 00:02.000" in (text or ""))

    print("5. a season's .zip on an episode")
    season = zipped([(f"Show.S01E0{n}.720p.bul.srt", SRT_BG.replace("Здравей".encode("cp1251"), f"Епизод {n}".encode("cp1251")))
                     for n in range(1, 5)])
    code, r = up(EP["id"], season, "Show.Season.1.zip")
    names = [a.get("title") for a in r.get("added", [])] if code == 200 else []
    check(f"only S01E02's file is added ({names or detail(r)})", names == ["Show.S01E02.720p.bul.srt"])
    check("the other three are listed as for another episode",
          code == 200 and sum(1 for s in r["skipped"] if s["reason"] == "for another episode") == 3)
    code, r = up(EP["id"], zipped([("Show.S01E03.bg.srt", SRT_BG)]), "e3.zip")
    check(f"a .zip holding only another episode adds nothing ({code}: {detail(r)})", code == 400 and "another episode" in detail(r))

    print("6. the same file twice")
    code, r = up(FILM["id"], pack, "again.zip")
    check(f"nothing is added the second time ({len(r.get('added', [])) if isinstance(r, dict) else '?'})",
          code == 200 and r["added"] == [] and sum(1 for s in r["skipped"] if s["reason"] == "already added") == 2)

    print("7. what is refused")
    code, r = up(FILM["id"], b"Rar!\x1a\x07\x00" + b"x" * 200, "subs.rar")
    check(f"a damaged RAR archive ({code}: {detail(r)})", code == 400 and "RAR" in detail(r))
    code, r = up(FILM["id"], b"MZ\x90\x00", "setup.exe", language="bg")
    check(f"a file that is not a subtitle ({code}: {detail(r)})", code == 400)
    code, r = up(FILM["id"], b"just some words\nno timings\n", "notes.srt", language="bg")
    check(f"an .srt with no timings in it ({code}: {detail(r)})", code == 400)
    code, r = up(FILM["id"], b"PK\x03\x04broken", "broken.zip", language="bg")
    check(f"a .zip that cannot be opened ({code}: {detail(r)})", code == 400)
    # The server answers 413 from the headers and does not read the rest, so send the headers and a little.
    import socket
    host, port = urllib.parse.urlparse(BASE).hostname, urllib.parse.urlparse(BASE).port
    cookie = "; ".join(f"{c.name}={c.value}" for h in admin.handlers if isinstance(h, urllib.request.HTTPCookieProcessor)
                       for c in h.cookiejar)
    with socket.create_connection((host, port), timeout=20) as sk:
        sk.sendall((f"POST /api/subtitles/upload?item_id={FILM['id']}&language=bg&name=huge.srt HTTP/1.1\r\n"
                    f"Host: {host}\r\nCookie: {cookie}\r\nContent-Type: application/octet-stream\r\n"
                    f"Content-Length: {20 * 1024 * 1024 + 10}\r\n\r\n").encode() + b"0" * 65536)
        head = sk.recv(200).decode("latin-1")
    check(f"a body over 20 MB, refused before it is read ({head.splitlines()[0] if head else 'no answer'})", " 413 " in head)
    big = SRT_EN + b"\n" + b"3\n00:00:05,000 --> 00:00:06,000\n" + b"z" * (5 * 1024 * 1024 + 100)
    code, r = up(FILM["id"], zipped([("big.en.srt", big), ("small.es.srt", SRT_EN.replace(b"Hello", b"Hola"))]), "mix.zip")
    check(f"a member over 5 MB is left out and the rest still added ({code}: {r.get('skipped') if isinstance(r, dict) else ''})",
          code == 200 and [a.get("lang") for a in r["added"]] == ["es"] and any(s["reason"] == "too large" for s in r["skipped"]))
    code, r = up(FILM["id"], zipped([("../../../../tmp/escape.it.srt", SRT_EN.replace(b"Hello", b"Ciao"))]), "evil.zip")
    paths = [row[0] for row in con.execute("SELECT path FROM subtitle_downloads WHERE provider = 'upload' AND file_id = ?", (FILM["fid"],))]
    check(f"a member's path cannot leave the subtitle folder ({code})",
          code == 200 and all(f"/subtitles/{FILM['fid']}/up-" in p for p in paths) and not Path("/tmp/escape.it.srt").exists())

    print("7b. .rar and .7z, as Bulgarian sites hand them out")
    sys.path.insert(0, str(ROOT / "server"))
    try:
        from lenta import archive, api_subtitles as subs_api
    except ImportError as e:                                  # an older tree has no archive.py: red, not a traceback
        archive = None
        check(f"LENTA has an archive reader ({e})", False)
    if archive:
        check("libarchive is on this machine (the installer adds it)", archive.available())
        rar = rar4([("Filmat.2011.BG.srt", SRT_BG.replace("Здравей".encode("cp1251"), "От RAR".encode("cp1251"))),
                    ("Info.nfo", b"release notes"), ("setup.exe", b"MZ"), ("../../../../tmp/escape-rar.ro.srt", SRT_EN.replace(b"Hello", b"Salut"))])
        code, r = up(FILM["id"], rar, "Filmat.rar")
        got = sorted(a.get("lang") for a in r.get("added", [])) if code == 200 else []
        check(f"a RAR 4 archive is opened: Bulgarian and Romanian added ({got or detail(r)})", got == ["bg", "ro"])
        check("…the .exe in it is named as not a subtitle, the .nfo passed over",
              code == 200 and [x["name"] for x in r["skipped"]] == ["setup.exe"])
        bgkey = next((a["key"] for a in r.get("added", []) if a.get("lang") == "bg"), None)
        code, text = vtt(FILM["fid"], bgkey) if bgkey else (0, "")
        check("…and the Bulgarian one plays, readable", code == 200 and "От RAR" in (text or ""))
        check("…and its path did not leave the subtitle folder", not Path("/tmp/escape-rar.ro.srt").exists())
        sz = sevenz([("Season/Show.S01E02.bul.srt", SRT_BG), ("Season/Show.S01E05.bul.srt", SRT_BG)])
        code, r = up(EP["id"], sz, "Show.7z")
        check(f"a 7z of a season on S01E02 keeps that episode's file ({[a.get('title') for a in r.get('added', [])] if code == 200 else detail(r)})",
              code == 200 and [a.get("title") for a in r["added"]] == ["Show.S01E02.bul.srt"])
        big5 = SRT_EN + b"z" * (5 * 1024 * 1024 + 100)
        code, r = up(FILM["id"], sevenz([("huge.en.srt", big5), ("ok.sv.srt", SRT_EN.replace(b"Hello", b"Hej"))]), "mix.7z")
        check(f"a member over 5 MB inside a 7z is left out, the rest added ({code})",
              code == 200 and [a.get("lang") for a in r["added"]] == ["sv"] and r["skipped"] == [{"name": "huge.en.srt", "reason": "too large"}])
        RAR5 = Path("/tmp/claude-0/rarsrc/rarfile-4.5/test/files/rar5-blake.rar")    # RAR 5 cannot be written here
        if RAR5.exists():
            found = archive.members(RAR5.read_bytes())
            check(f"RAR 5 is read too ({[(n, len(b or b'')) for n, b, _ in found]})", [n for n, b, _ in found if b] == ["stest1.txt", "stest2.txt"])
        else:
            print("  (skipped: no RAR 5 sample at /tmp/claude-0/rarsrc — rarfile's test files)")
        PSW = RAR5.with_name("rar3-comment-psw.rar")
        if PSW.exists():
            check("a password-protected member is reported, not read", [w for _, _, w in archive.members(PSW.read_bytes())] == ["password protected"])
        saved = (archive._lib, archive._tried)
        archive._lib, archive._tried = None, True
        try:
            subs_api._candidates(rar, "x.rar")
            check("without libarchive a RAR is refused with the way round it", False)
        except Exception as e:                                    # noqa: BLE001
            check(f"without libarchive a RAR is refused with the way round it ({getattr(e, 'detail', e)})",
                  getattr(e, "status_code", 0) == 400 and ".zip" in str(getattr(e, "detail", "")))
        finally:
            archive._lib, archive._tried = saved

    print("8. who may")
    guest_id = con.execute("SELECT id FROM users WHERE username = 'guest'").fetchone()[0]
    saved = [r[0] for r in con.execute("SELECT library_id FROM user_libraries WHERE user_id = ?", (guest_id,))]
    con.execute("DELETE FROM user_libraries WHERE user_id = ?", (guest_id,))
    con.execute("INSERT INTO user_libraries(user_id, library_id) VALUES(?, ?)", (guest_id, FILM["library_id"]))
    con.commit()
    try:
        guest, ok = signed_in("guest")
        check("the viewer signs in", ok)
        code, r = up(EP["id"], SRT_EN, "x.en.srt", who=guest)
        check(f"not to a library he cannot see ({code})", code in (403, 404))
        code, r = up(FILM["id"], SRT_EN.replace(b"Hello", b"Guest's"), "g.nl.srt", who=guest)
        mine = r["added"][0]["dl_id"] if code == 200 and r.get("added") else None
        check(f"to one he can ({code})", bool(mine))
        theirs = bg.get("dl_id")
        check("he cannot remove the administrator's upload",
              http("DELETE", f"/api/subtitles/{theirs}", opener=guest)[0] == 403)
        check("he can remove his own", mine and http("DELETE", f"/api/subtitles/{mine}", opener=guest)[0] == 200)
    finally:
        con.execute("DELETE FROM user_libraries WHERE user_id = ?", (guest_id,))
        con.executemany("INSERT INTO user_libraries(user_id, library_id) VALUES(?, ?)", [(guest_id, l) for l in saved])
        con.commit()
    code, made = A("POST", "/api/admin/assistant-keys", {"name": "upload test", "scopes": ["watch", "titles", "library", "admin"]})
    key = made.get("key") if isinstance(made, dict) else None
    if key:
        code, r = http("POST", f"/api/subtitles/upload?item_id={FILM['id']}&language=en&name=k.srt", raw=SRT_EN,
                       headers={"Authorization": f"Bearer {key}"})
        check(f"no assistant key can upload, whatever its scopes — Jarvis only reads ({code})", code == 403)
        A("DELETE", f"/api/admin/assistant-keys/{made.get('id')}")
    else:
        check("an assistant key to try with", False)

    print("9. with the rest of subtitles")
    code, r = A("POST", "/api/subtitles/auto", {"item_id": FILM["id"], "language": "bg"})
    check(f"the automatic search counts an uploaded track as there already ({r.get('status') if isinstance(r, dict) else r})",
          isinstance(r, dict) and r.get("status") == "existing")
    p = con.execute("SELECT path FROM subtitle_downloads WHERE id = ?", (bg.get("dl_id"),)).fetchone()
    code, _ = A("DELETE", f"/api/subtitles/{bg.get('dl_id')}")
    check("Remove takes it off the film and deletes the file",
          code == 200 and p and not Path(p[0]).exists()
          and not any(s.get("dl_id") == bg.get("dl_id") for f in A("GET", f"/api/items/{FILM['id']}")[1].get("files", []) for s in f["subtitles"]))

    print("10. in the browser")
    SAMPLE = Path("/tmp/claude-0/upload-sample/Real.Film.pt.srt")
    SAMPLE.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE.write_bytes(SRT_EN.replace(b"Hello there", b"Ola, do navegador"))

    async def browser():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            b = await pw.chromium.launch()
            for tv in (False, True):
                pg = await b.new_page(viewport={"width": 1280, "height": 800})
                errors = []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                await pg.goto(BASE + ("/?tv=1" if tv else "/"), wait_until="load")
                await pg.wait_for_timeout(600)
                await pg.click('[data-user="admin"]')
                if await pg.query_selector("#lp"):
                    await pg.fill("#lp", "secret123")
                    await pg.click("#login button.primary")
                await pg.wait_for_selector(".card, .page", timeout=45000)
                if not tv:
                    await pg.evaluate(f"location.hash = '#/item/{FILM['id']}'")
                    await pg.wait_for_selector("#subs-btn", timeout=20000)
                    await pg.click("#subs-btn")
                    await pg.wait_for_selector("#sd-upload input[type=file]", state="attached", timeout=10000)
                    await pg.select_option("#sd-upload select", "en")
                    await pg.set_input_files("#sd-upload input[type=file]", str(SAMPLE))
                    await pg.wait_for_function("document.querySelector('#sd-upload .sub-up-out')?.textContent.includes('added')", timeout=15000)
                    have = await pg.evaluate("document.querySelector('#sd-have').innerText")
                    check("the subtitle dialog adds the file, by its own name's language (Portuguese)",
                          "português" in have.lower() or "portuguese" in have.lower())
                    check("…and lists it as Uploaded", "Uploaded" in have)
                    await pg.click(".modal [data-close]")
                await pg.evaluate(f"location.hash = '#/play/{FILM['id']}?t=0'")
                await pg.wait_for_selector("#pv", timeout=30000)
                await pg.wait_for_timeout(2000)
                await pg.mouse.move(640, 400)
                await pg.evaluate("document.querySelector('[data-dk=\"settings\"]')?.click()")
                await pg.wait_for_selector(".pset", timeout=10000)
                await pg.evaluate("document.querySelector('.pset-dd[data-ps=\"subs\"]').click()")
                await pg.wait_for_selector(".menu", timeout=5000)
                labels = await pg.evaluate("[...document.querySelectorAll('.menu button')].map(b => b.textContent)")
                if tv:
                    check(f"on a television the menu offers no upload ({len(labels)} entries)", not any("Upload" in l for l in labels))
                else:
                    check("the player's subtitle menu offers Upload…", any("Upload…" in l for l in labels))
                    check("…and names the uploaded track as uploaded", any("uploaded" in l for l in labels))
                    await pg.evaluate("[...document.querySelectorAll('.menu button')].find(b => b.textContent.includes('Upload…')).click()")
                    await pg.wait_for_selector("#psubupload input[type=file]", state="attached", timeout=5000)
                    check("…which opens the upload panel in the player", True)
                check(f"no script errors{' on a television' if tv else ''}{'' if not errors else ': ' + errors[0][:120]}", not errors)
                await pg.close()
            await b.close()

    try:
        asyncio.run(browser())
    except Exception as e:                                    # noqa: BLE001 — a red check, not a traceback
        check(f"the browser part ran through ({type(e).__name__}: {str(e)[:160]})", False)
finally:
    left = [r[0] for r in con.execute("SELECT id FROM subtitle_downloads") if r[0] not in before]
    for i in left:
        A("DELETE", f"/api/subtitles/{i}")
    con.close()

print(f"\n{'FAILED: ' + str(len(fails)) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
