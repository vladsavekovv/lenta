"""Online subtitles: search and download from OpenSubtitles, automatic download during playback, and
(1.31.0) subtitles a person uploads: one file, or a .zip of them."""
import hashlib
import io
import re
import time
import zipfile
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel

from . import activity, archive, auth, languages, logs, metadata, opensubtitles, subtitles
from .api_library import get_item
from .api_playback import _file_row
from .config import DATA_DIR
from .db import db, now

router = APIRouter(prefix="/api/subtitles")
log = logs.get("subtitles")
_misses: dict[tuple[int, str], float] = {}     # (file, language) -> time a search found nothing
MISS_TTL = 6 * 3600


def _context(item_id: int, file_id: int | None, user: dict) -> tuple[dict, dict, dict]:
    """Item, file row and the search parameters that identify it on OpenSubtitles."""
    item = get_item(item_id, user)
    if item["kind"] not in ("movie", "episode"):
        raise HTTPException(400, "Subtitles are for movies and episodes")
    with db() as con:
        if file_id:
            row = con.execute("SELECT id FROM files WHERE id = ? AND item_id = ?", (file_id, item_id)).fetchone()
        else:
            row = con.execute("SELECT id FROM files WHERE item_id = ? ORDER BY height DESC LIMIT 1",
                              (item_id,)).fetchone()
        if not row:
            raise HTTPException(404, "No file for this title")
        f = _file_row(row["id"])
        params = {"moviehash": opensubtitles.movie_hash(f["path"])}
        if item["kind"] == "episode":
            show = con.execute("SELECT sh.* FROM items se JOIN items sh ON sh.id = se.parent_id WHERE se.id = ?",
                               (item["parent_id"],)).fetchone()
            params.update(kind="episode", parent_tmdb_id=show["tmdb_id"] if show else None,
                          query=(show["original_title"] or show["title"]) if show else None,
                          season=item["parent_index"], episode=item["index_number"])
        else:
            params.update(kind="movie", tmdb_id=item["tmdb_id"] if metadata.tmdb_kind_of(item) == "movie" else None, query=item["original_title"] or item["title"],
                          year=item["year"])
    return item, f, params


def _client() -> opensubtitles.OpenSubtitles:
    client = opensubtitles.OpenSubtitles()
    if not client.enabled:
        raise HTTPException(400, "Online subtitles are off. An administrator can add an OpenSubtitles API key "
                                 "in Settings › Subtitles.")
    return client


def _entry(sub: dict) -> dict:
    return {"key": sub["key"], "codec": sub.get("codec"), "language": sub.get("language"),
            "lang": languages.normalize(sub.get("language")), "title": sub.get("title"),
            "forced": sub.get("forced"), "text": sub.get("text"), "image": sub.get("image"),
            "external": True, "downloaded": True, "dl_id": sub.get("dl_id"),
            "hearing_impaired": sub.get("hearing_impaired", False), "provider": sub.get("provider")}


@router.get("/search")
def search(item_id: int, language: str, file_id: int | None = None, user: dict = Depends(auth.current_user)):
    lang = languages.normalize(language)
    if lang not in languages.CODES:
        raise HTTPException(400, "Choose a language")
    item, f, params = _context(item_id, file_id, user)
    client = _client()
    try:
        results = client.search(language=lang, **params)
        if not results and (params.get("tmdb_id") or params.get("parent_tmdb_id")):
            # Some subtitles are only indexed by title: try once more by name.
            fallback = {**params, "tmdb_id": None, "parent_tmdb_id": None}
            results = client.search(language=lang, **fallback)
    except opensubtitles.SubtitleError as exc:
        raise HTTPException(502, str(exc))
    except Exception as exc:
        log.warning("Subtitle search failed: %s", exc)
        raise HTTPException(502, "OpenSubtitles could not be reached. Check the server's internet connection.")
    with db() as con:
        have = {r["provider_id"] for r in con.execute(
            "SELECT provider_id FROM subtitle_downloads WHERE file_id = ?", (f["id"],))}
    for r in results:
        r["have"] = r["provider_id"] in have
    return {"file_id": f["id"], "language": lang, "results": results[:40]}


class DownloadBody(BaseModel):
    item_id: int
    file_id: int | None = None
    provider_id: str
    language: str
    release: str | None = None
    hearing_impaired: bool = False


def _store(f: dict, user: dict, provider_id: str, language: str, release: str | None, hi: bool,
           client: opensubtitles.OpenSubtitles) -> dict:
    with db() as con:
        existing = con.execute("SELECT id FROM subtitle_downloads WHERE file_id = ? AND provider_id = ?",
                               (f["id"], provider_id)).fetchone()
    if existing:
        return next(s for s in subtitles.downloaded(f["id"]) if s["dl_id"] == existing["id"])
    # `provider_id` comes from the client and becomes a filename below. It is the provider's numeric
    # id and nothing else: `../../x` would otherwise escape the data directory outright, and the only
    # thing stopping it was an int() conversion inside opensubtitles.download.
    if not re.fullmatch(r"[0-9]{1,20}", str(provider_id)):
        raise HTTPException(400, "That is not a subtitle id")
    data, name = client.download(provider_id)
    ext = (name.rsplit(".", 1)[-1] if "." in name else "srt").lower()
    if ext not in ("srt", "vtt", "ass", "ssa"):
        ext = "srt"
    folder = DATA_DIR / "subtitles" / str(f["id"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{provider_id}.{ext}"
    path.write_bytes(data)
    with db() as con:
        cur = con.execute("INSERT INTO subtitle_downloads(file_id, language, path, provider, provider_id, release, "
                          "hearing_impaired, created_by, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                          (f["id"], languages.normalize(language), str(path), "opensubtitles", provider_id,
                           release, int(hi), user["id"], now()))
    activity.tell("did", user_id=user["id"], key=user.get("key"), what="download", item_id=f["item_id"], detail=languages.normalize(language))
    return next(s for s in subtitles.downloaded(f["id"]) if s["dl_id"] == cur.lastrowid)


@router.post("/download")
def download(body: DownloadBody, user: dict = Depends(auth.current_user)):
    item, f, _ = _context(body.item_id, body.file_id, user)
    client = _client()
    try:
        sub = _store(f, user, body.provider_id, body.language, body.release, body.hearing_impaired, client)
    except opensubtitles.SubtitleError as exc:
        raise HTTPException(502, str(exc))
    except Exception as exc:
        log.warning("Subtitle download failed: %s", exc)
        raise HTTPException(502, "OpenSubtitles could not be reached. Check the server's internet connection.")
    _misses.pop((f["id"], languages.normalize(body.language)), None)
    return {"subtitle": _entry(sub)}


class AutoBody(BaseModel):
    item_id: int
    file_id: int | None = None
    language: str
    # 1.26.8: "the next one" — skip every result already downloaded for this file (by anyone, by hand
    # too) and fetch the best of the rest, even though a track in this language is already there.
    next: bool = False


@router.post("/auto")
def auto(body: AutoBody, user: dict = Depends(auth.current_user)):
    """Make sure a subtitle in this language exists for the file: use one we have, else fetch the best match."""
    lang = languages.normalize(body.language)
    item, f, params = _context(body.item_id, body.file_id, user)
    if not body.next:
        for s in f["subtitles"]:
            if s.get("text") and languages.same(s.get("language"), lang) and not s.get("forced"):
                return {"status": "existing", "subtitle": None}
    client = opensubtitles.OpenSubtitles()
    if not client.enabled:
        return {"status": "disabled", "subtitle": None}
    if time.time() - _misses.get((f["id"], lang), 0) < MISS_TTL:
        return {"status": "none", "subtitle": None}
    try:
        results = client.search(language=lang, **params)
        if not results and (params.get("tmdb_id") or params.get("parent_tmdb_id")):
            results = client.search(language=lang, **{**params, "tmdb_id": None, "parent_tmdb_id": None})
        results = [r for r in results if not r["machine_translated"]] or results
        if not results:
            _misses[(f["id"], lang)] = time.time()
            return {"status": "none", "subtitle": None}
        tried = 0
        if body.next:
            with db() as con:
                have = {str(r["provider_id"]) for r in con.execute(
                    "SELECT provider_id FROM subtitle_downloads WHERE file_id = ?", (f["id"],))}
            tried = sum(1 for r in results if str(r["provider_id"]) in have)
            results = [r for r in results if str(r["provider_id"]) not in have]
            if not results:
                return {"status": "none_left", "subtitle": None, "tried": tried, "of": tried}
        best = results[0]
        sub = _store(f, user, best["provider_id"], lang, best["release"], best["hearing_impaired"], client)
        log.info("Auto-downloaded %s subtitles for '%s' (%s)", lang, item["title"],
                 "hash match" if best["hash_match"] else f"{best['downloads']} downloads")
        # release and downloads (1.26.6) let a remote command say which subtitles it set.
        out = {"status": "downloaded", "subtitle": _entry(sub), "hash_match": best["hash_match"],
               "release": best["release"], "downloads": best["downloads"]}
        if body.next:                       # "the 3rd of 5": this one counted among those tried
            out.update(tried=tried + 1, of=tried + len(results))
        return out
    except opensubtitles.SubtitleError as exc:
        # reason (1.26.6): "limit", "rejected" or "service" — the message stays for people, the reason for programs
        return {"status": "error", "subtitle": None, "message": str(exc), "reason": exc.kind}
    except Exception as exc:
        log.warning("Automatic subtitle download failed: %s", exc)
        return {"status": "error", "subtitle": None, "message": "OpenSubtitles could not be reached",
                "reason": "unreachable"}


@router.delete("/{dl_id}")
def remove(dl_id: int, user: dict = Depends(auth.current_user)):
    with db() as con:
        row = con.execute("SELECT * FROM subtitle_downloads WHERE id = ?", (dl_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Subtitle not found")
        if row["created_by"] != user["id"] and not user["is_admin"]:
            raise HTTPException(403, "Only the person who downloaded it or an administrator can remove it")
        con.execute("DELETE FROM subtitle_downloads WHERE id = ?", (dl_id,))
    try:
        from pathlib import Path
        Path(row["path"]).unlink(missing_ok=True)
    except OSError:
        pass
    return {"ok": True}


# ---- uploaded by hand (1.31.0) ----------------------------------------------------------------------
# Vlad, 2 Dec 2026: "we need to add Upload option where I upload a zip file with subtitles and Lenta adds
# them". A file, or an archive of them (.zip; .rar and .7z through libarchive, since that is how Bulgarian
# sites hand them out); each becomes a track beside the online downloads (same table, same
# folder, provider "upload"), so playing, choosing and removing it need nothing new. The limits keep a
# hostile or broken archive from filling the disk: the body, each member and the unpacked total.
UPLOAD_MAX = 20 * 1024 * 1024
MEMBER_MAX = 5 * 1024 * 1024
UNPACKED_MAX = 60 * 1024 * 1024
MEMBERS_MAX = 300                  # entries looked at in one archive
TAKE_MAX = 40                      # subtitles added from one archive
SUB_EXT = ("srt", "vtt", "ass", "ssa", "sub")
# a language named in the file name: "Film.2024.bg.srt", "Film [Bulgarian].srt", "film_bul.sub"
LANG_WORDS = {"bulgarian": "bg", "български": "bg", "english": "en", "russian": "ru", "german": "de",
              "french": "fr", "spanish": "es", "italian": "it", "greek": "el", "turkish": "tr",
              "serbian": "sr", "romanian": "ro", "macedonian": "mk", "ukrainian": "uk", "polish": "pl",
              "czech": "cs", "portuguese": "pt", "dutch": "nl", "hungarian": "hu", "croatian": "hr"}
EPISODE = re.compile(r"(?i)(?:s(\d{1,2})[ ._-]?e(\d{1,3})|\b(\d{1,2})x(\d{2,3})\b)")


def _lang_in_name(name: str) -> str | None:
    """A language the file's name states. A full name counts anywhere ("[Bulgarian]"); a code only at the end,
    where release names put it ("Film.2024.bg.srt", "Film.bul.sdh.srt") — "It.Follows.2014.srt" is not Italian."""
    toks = [t for t in re.split(r"[\s._\-\[\]()]+", PurePosixPath(name).stem.casefold()) if t]
    for tok in toks:
        if tok in LANG_WORDS:
            return LANG_WORDS[tok]
    tail = [t for t in toks if t not in ("sdh", "hi", "cc", "forced", "full", "srt")][-1:]
    for tok in tail:
        if len(tok) in (2, 3) and tok.isalpha() and len(toks) > 1:
            code = languages.normalize(tok)
            if code in languages.CODES and len(code) == 2 and tok in (code, _three(code)):
                return code
    return None


def _three(code: str) -> str:
    return {"bg": "bul", "en": "eng", "ru": "rus", "de": "ger", "fr": "fre", "es": "spa", "it": "ita",
            "el": "gre", "tr": "tur", "sr": "srp", "ro": "rum", "mk": "mac", "uk": "ukr", "pl": "pol",
            "cs": "cze", "pt": "por", "nl": "dut", "hu": "hun", "hr": "hrv"}.get(code, "")


def _is_subtitle(ext: str, data: bytes) -> bool:
    """Text that really is a subtitle of that kind. A .sub may also be a VobSub picture file (binary,
    with an .idx beside it), which this cannot play — so it must look like MicroDVD or SubViewer."""
    text = subtitles._decode(data[:65536], "und")
    if ext == "srt":
        return "-->" in text
    if ext == "vtt":
        return "-->" in text
    if ext in ("ass", "ssa"):
        return "[Events]" in text or "Dialogue:" in text
    if ext == "sub":
        return bool(re.search(r"(?m)^\s*\{\d+\}\{\d*\}", text) or
                    re.search(r"(?m)^\d{2}:\d{2}:\d{2}\.\d{2},\d{2}:\d{2}:\d{2}\.\d{2}", text))
    return False


IGNORED_EXT = ("txt", "nfo", "jpg", "jpeg", "png", "url", "idx", "htm", "html", "diz")


def _member_kind(name: str) -> tuple[str, str]:
    """(base name, extension) of an archive member, or ("", "") for one to pass over without a word."""
    path = name.replace("\\", "/")
    base = PurePosixPath(path).name
    if not base or path.startswith("__MACOSX/") or base.startswith("._"):
        return "", ""
    return base, (base.rsplit(".", 1)[-1].lower() if "." in base else "")


def _from_zip(data: bytes) -> tuple[list[tuple[str, bytes]], list[dict]]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise HTTPException(400, "That .zip could not be opened")
    found, skipped, total = [], [], 0
    for info in zf.infolist()[:MEMBERS_MAX]:
        base, ext = _member_kind(info.filename)
        if info.is_dir() or not base:
            continue
        if ext not in SUB_EXT:
            if ext not in IGNORED_EXT:
                skipped.append({"name": base, "reason": "not a subtitle file"})
            continue
        if info.file_size > MEMBER_MAX or total + info.file_size > UNPACKED_MAX:
            skipped.append({"name": base, "reason": "too large"})
            continue
        try:
            with zf.open(info) as fh:                  # read no more than claimed: a header can lie
                body = fh.read(MEMBER_MAX + 1)
        except RuntimeError:
            skipped.append({"name": base, "reason": "password protected"})
            continue
        except (zipfile.BadZipFile, NotImplementedError, OSError, EOFError):
            skipped.append({"name": base, "reason": "could not be unpacked"})
            continue
        if len(body) > MEMBER_MAX:
            skipped.append({"name": base, "reason": "too large"})
            continue
        total += len(body)
        found.append((base, body))
    return found, skipped


def _from_archive(data: bytes, kind: str) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """RAR or 7z, through libarchive (archive.py)."""
    if not archive.available():
        raise HTTPException(400, f"This server cannot open {kind} archives: libarchive is not installed "
                                 "(the installer adds it). Send a .zip, or the subtitle file itself.")
    found, skipped = [], []

    def want(name):
        base, ext = _member_kind(name)
        if base and ext not in SUB_EXT and ext not in IGNORED_EXT:
            skipped.append({"name": base, "reason": "not a subtitle file"})
        return bool(base) and ext in SUB_EXT

    try:
        got = archive.members(data, look=MEMBERS_MAX, member_max=MEMBER_MAX, total_max=UNPACKED_MAX, want=want)
    except archive.ArchiveError:
        raise HTTPException(400, f"That {kind} archive could not be opened")
    for name, body, why in got:
        base, _ = _member_kind(name)
        if body is None:
            skipped.append({"name": base, "reason": why})
        else:
            found.append((base, body))
    return found, skipped


ARCHIVES = ((b"PK\x03\x04", "zip"), (b"Rar!\x1a\x07", "RAR"), (b"7z\xbc\xaf\x27\x1c", "7z"))


def _candidates(data: bytes, name: str) -> tuple[list[tuple[str, bytes]], list[dict], bool]:
    """(name, bytes) of every subtitle in what was sent, what was passed over and why, and whether it was
    an archive. Recognised by its first bytes, not by the name it was sent under."""
    for magic, kind in ARCHIVES:
        if data.startswith(magic):
            return (*(_from_zip(data) if kind == "zip" else _from_archive(data, kind)), True)
    base = PurePosixPath(name.replace("\\", "/")).name or "subtitle.srt"
    ext = base.rsplit(".", 1)[-1].lower() if "." in base else ""
    if ext in ("zip", "rar", "7z"):
        raise HTTPException(400, f"That .{ext} could not be opened")
    if ext not in SUB_EXT:
        raise HTTPException(400, "Send a subtitle file (.srt, .vtt, .ass, .ssa or .sub) or an archive of them (.zip, .rar or .7z)")
    return [(base, data)], [], False


@router.post("/upload")
async def upload(request: Request, item_id: int, language: str = "", name: str = "",
                 file_id: int | None = None, user: dict = Depends(auth.current_user)):
    """Add subtitles from a file or a .zip. The body is the file itself; `name` its file name, `language`
    the one to use where a file's own name does not say (Film.bg.srt says Bulgarian)."""
    if int(request.headers.get("content-length") or 0) > UPLOAD_MAX:
        raise HTTPException(413, "That file is larger than 20 MB")
    data = bytearray()
    async for chunk in request.stream():          # stop reading at the limit, whatever the header said
        data += chunk
        if len(data) > UPLOAD_MAX:
            raise HTTPException(413, "That file is larger than 20 MB")
    return await run_in_threadpool(_upload, bytes(data), item_id, language, name, file_id, user)


def _upload(data: bytes, item_id: int, language: str, name: str, file_id: int | None, user: dict) -> dict:
    item, f, _ = _context(item_id, file_id, user)
    fallback = languages.normalize(language) if language else ""
    if fallback and fallback not in languages.CODES:
        raise HTTPException(400, "Choose a language")
    if not data:
        raise HTTPException(400, "No file received")
    found, skipped, packed = _candidates(data, name)
    good = []
    for base, body in found:
        ext = base.rsplit(".", 1)[-1].lower()
        if _is_subtitle(ext, body):
            good.append((base, ext, body))
        else:
            skipped.append({"name": base, "reason": "picture-based (VobSub) or not a subtitle" if ext == "sub"
                            else "does not look like a subtitle"})
    # A season's worth in one archive, on an episode: keep only this episode's, when the names say which.
    # A bare file is taken as chosen — whoever picked one file for this episode meant it.
    if item["kind"] == "episode" and packed:
        tagged = [(g, EPISODE.search(g[0])) for g in good]
        if any(m for _, m in tagged):
            want = (item["parent_index"], item["index_number"])
            mine = [g for g, m in tagged if m and (int(m.group(1) or m.group(3)), int(m.group(2) or m.group(4))) == want]
            for g, m in tagged:
                if g not in mine:
                    skipped.append({"name": g[0], "reason": "for another episode"})
            good = mine
    if len(good) > TAKE_MAX:
        for g in good[TAKE_MAX:]:
            skipped.append({"name": g[0], "reason": f"more than {TAKE_MAX} in one archive"})
        good = good[:TAKE_MAX]
    if not good:
        detail = skipped[0]["reason"] if len(skipped) == 1 else "no subtitle in it could be used"
        raise HTTPException(400, f"Nothing was added: {detail}")
    folder = DATA_DIR / "subtitles" / str(f["id"])
    folder.mkdir(parents=True, exist_ok=True)
    added, ids = [], []
    for base, ext, body in good:
        lang = _lang_in_name(base) or fallback
        if not lang:
            raise HTTPException(400, f"Which language is {base}? Choose one and send it again.")
        digest = hashlib.sha1(body).hexdigest()[:16]
        pid = f"up{digest}"
        with db() as con:
            if con.execute("SELECT 1 FROM subtitle_downloads WHERE file_id = ? AND provider_id = ?",
                           (f["id"], pid)).fetchone():
                skipped.append({"name": base, "reason": "already added"})
                continue
            path = folder / f"up-{digest}.{ext}"
            path.write_bytes(body)
            hi = bool(re.search(r"(?i)\b(sdh|hi|cc|hearing)\b", base))
            cur = con.execute("INSERT INTO subtitle_downloads(file_id, language, path, provider, provider_id, "
                              "release, hearing_impaired, created_by, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                              (f["id"], lang, str(path), "upload", pid, base[:120], int(hi), user["id"], now()))
            ids.append(cur.lastrowid)
    for sub in subtitles.downloaded(f["id"]):
        if sub["dl_id"] in ids:
            added.append(_entry(sub))
    if added:
        _misses.pop((f["id"], added[0]["lang"]), None)
        log.info("%s uploaded %d subtitle file(s) for '%s'", user["username"], len(added), item["title"])
    return {"file_id": f["id"], "added": added, "skipped": skipped}
