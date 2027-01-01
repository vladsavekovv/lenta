"""Playback: the direct-play / remux / transcode decision, streams, HLS, subtitles, progress."""
import json
import math
import mimetypes
import os
import re
import subprocess
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel

from . import activity, auth, subtitles, transcode
from .api_library import get_item, next_episode_id
from .config import DEV_VP9, FFMPEG, FFPROBE
from .db import db, jloads, now
from .serialize import EPISODE_JOIN, file_info

router = APIRouter(prefix="/api")

# Who is watching what right now (fed by progress reports).
now_playing: dict[str, dict] = {}
_np_lock = threading.Lock()

BROWSER_CONTAINERS = {"mp4": "mp4", "mov": "mp4", "m4v": "mp4", "webm": "webm"}


class Caps(BaseModel):
    video: list[str] = ["h264"]
    audio: list[str] = ["aac", "mp3"]
    containers: list[str] = ["mp4"]
    hdr: bool = False
    # What this screen can decode, as opposed to which codecs it knows. A television has a ceiling on
    # each of these, and Samsung say what happens above it: "Media with higher bit or frame rate than
    # specifications can cause video or audio playback to stall." A stall, not an error — so the file is
    # handed over, nothing complains, and the screen stays black. Zero means "no ceiling", which is what
    # every browser sends and what every client sent before 1.18.0, so nothing changes unless it is set.
    max_height: int = 0
    max_bitrate: int = 0
    max_level: int = 0           # the codec's own number: H.264 4.1 is 41 (HEVC counts in thirtieths)
    max_refs: int = 0


class PlaybackBody(BaseModel):
    item_id: int
    file_id: int | None = None
    quality: str = "original"
    start: float = 0
    audio_index: int | None = None
    subtitle_key: str | None = None
    caps: Caps = Caps()
    replace_session: str | None = None
    convert: bool = False        # the picture did not come up when it was only repackaged: re-encode it (1.38.5)


def _file_row(file_id: int) -> dict:
    with db() as con:
        row = con.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
    if not row:
        raise HTTPException(404, "That file is no longer available")
    f = dict(row)
    f["audio"] = jloads(f["audio"])
    f["subtitles"] = jloads(f["subtitles"]) + subtitles.downloaded(f["id"])
    return f


def _stamp(pkt: dict) -> float | None:
    try:
        return float(pkt.get("pts_time") or pkt.get("dts_time"))
    except (TypeError, ValueError):
        return None


def _probe_at(path: str, interval: str) -> tuple[list[float], float, bool]:
    """(the keyframes ffprobe read there, the file's start_time, whether the very first packet was a keyframe)."""
    out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-read_intervals", interval,
                          "-show_entries", "packet=pts_time,dts_time,flags:format=start_time", "-of", "json", path],
                         capture_output=True, timeout=30)
    said = json.loads(out.stdout or b"{}")
    packets = said.get("packets", [])
    keys = [_stamp(p) for p in packets if "K" in (p.get("flags") or "")]
    return ([k for k in keys if k is not None], float(said.get("format", {}).get("start_time") or 0),
            bool(packets) and "K" in (packets[0].get("flags") or ""))


def _stream_start(path: str, t: float) -> tuple[float, float]:
    """(keyframe, origin): the last video keyframe at or before t, and the file's start_time.

    An HLS stream can only begin on a keyframe, so the stream (copied video in a remux, copied audio
    in a transcode) really starts there, not at t. The keyframe is the player's first estimate of
    where the stream begins; the player then reads the exact time from the stream itself (it carries
    the film's own timestamps, see transcode.build_command) and subtracts origin.
    ffprobe's read window uses absolute timestamps while -ss counts from start_time, so both are
    converted.

    1.38.5: the file's own index is asked first, for one single packet. Until then fifteen seconds of film were
    read from the disk every time, and the file was opened once more only for its start_time.
    """
    origin = 0.0
    try:
        keys, origin, first = _probe_at(path, f"{max(t, 0):.6f}%+#1")
        if t <= 0:
            return 0.0, origin
        if origin:                                  # the first question was asked in the wrong place
            keys, origin, first = _probe_at(path, f"{origin + t:.6f}%+#1")
        if first and keys and keys[0] <= origin + t + 1e-6:
            return _from_start(keys[0], origin, t), origin
    except (subprocess.SubprocessError, OSError, ValueError):
        if t <= 0:
            return 0.0, origin
    keys = _keyframes_before(path, origin + t)      # no index to ask (a .ts recording): look for it
    return (_from_start(max(keys), origin, t) if keys else t), origin


def _from_start(key: float, origin: float, t: float) -> float:
    return min(t, max(0.0, math.ceil((key - origin) * 1e6) / 1e6))


def _keyframes_before(path: str, target: float) -> list[float]:
    """The keyframes at or before target (absolute), from the nearest stretch of film that has any."""
    try:
        for window in (15, 60, 300):
            keys, _, _ = _probe_at(path, f"{max(target - window, 0):.6f}%{target + 0.5:.6f}")
            keys = [k for k in keys if k <= target + 1e-6]
            if keys or target - window <= 0:
                return keys
    except (subprocess.SubprocessError, OSError, ValueError):
        pass
    return []


# ---- a start that can be decoded (1.38.5) --------------------------------------------------------------------------
# Many films, Blu-ray copies above all, are made with "open groups": the pictures after a keyframe may still speak of
# pictures before it. Played from the beginning that is no matter. Begun in the middle, some of those keyframes cannot be
# played by a browser at all: Chrome stops at the second picture and shows nothing. FFmpeg, told to be as strict, stops at
# the same ones, so it is asked before the browser is, and such a start is converted. (Beginning one keyframe earlier does
# not help: the browser jumps to the place asked for by way of the nearest keyframe, which is the bad one again.)
CHECK_FRAMES = 40


def _starts_cleanly(path: str, key: float) -> bool:
    if key <= 0 or transcode.no_index(path):
        return True                                 # there FFmpeg comes in somewhere before the keyframe: it always objects
    try:
        # -xerror: stop at the first objection. Without it FFmpeg 8.1 repeats the same one without end, the time below ran
        # out, and every place nobody can begin at passed for a good one (1.38.5 to 1.40.1).
        out = subprocess.run([FFMPEG, "-v", "error", "-xerror", "-nostdin", "-err_detect", "explode",
                              "-ss", f"{transcode.seek_to(path, key):.6f}", "-i", path, "-map", "0:v:0", "-an", "-sn",
                              "-frames:v", str(CHECK_FRAMES), "-f", "null", "-"], capture_output=True, timeout=4)
    except (subprocess.SubprocessError, OSError):
        return True                                 # not able to tell is not a no: go on as before
    return b"unref short failure" not in out.stderr and b"Error submitting packet" not in out.stderr


def _beyond(f: dict, caps: Caps) -> str | None:
    """Why this screen would stall on this file, or None if it would not.

    Every ceiling is skipped when the client did not give one (0) or when the file never recorded the
    number (NULL — a row scanned before 1.18.0). Unknown is never treated as too much: a library that
    has not been rescanned goes on behaving exactly as it did, and only a file we have measured against
    a limit we were told can be refused.
    """
    if caps.max_height and (f.get("height") or 0) > caps.max_height:
        return f"This screen stops at {caps.max_height}p and the file is {f['height']}p"
    if caps.max_bitrate and (f.get("bitrate") or 0) > caps.max_bitrate:
        return (f"This screen stops at {caps.max_bitrate // 1_000_000} Mbps and the file is "
                f"{(f['bitrate'] or 0) // 1_000_000} Mbps")
    # The level is the codec's own number and the two codecs count differently — H.264 level 4.1 is 41,
    # HEVC level 4.1 is 123 — so a ceiling given for one is never applied to the other.
    if caps.max_level and f.get("level") and f.get("video_codec") == "h264" and f["level"] > caps.max_level:
        return (f"This screen stops at H.264 level {caps.max_level / 10:.1f} and the file is "
                f"level {f['level'] / 10:.1f}")
    if caps.max_refs and (f.get("refs") or 0) > caps.max_refs:
        return f"This screen manages {caps.max_refs} reference frames and the file uses {f['refs']}"
    return None


def clamp_quality(caps: Caps, quality: str, height: int = 0) -> str:
    """The quality to encode at, never above what the screen says it can take.

    Deciding to convert a file is only half of it. "original" keeps the source height and works out a
    bitrate from it, so a 4K film sent to a Full HD set would be re-encoded at 4K and stall exactly as
    the original would have. A screen that stated its height gets an encode that fits inside it.

    `height` is the source's, and only matters for "original", which has no height of its own: a film
    already inside the ceiling is encoded at its own size rather than being pushed down a step.
    """
    if not caps.max_height:
        return quality
    asked = transcode.QUALITIES.get(quality)
    fits = (asked[0] if asked else height) <= caps.max_height
    if fits:
        return quality                      # what was asked for already fits: leave it exactly as asked
    for name in ("1080p", "720p", "480p"):  # above the ceiling: down to the largest size that fits
        if transcode.QUALITIES[name][0] <= caps.max_height:
            return name
    return "480p"


def decide(f: dict, body: PlaybackBody) -> tuple[str, str]:
    """Return (mode, reason)."""
    caps = body.caps
    audio = f["audio"]
    first_audio = audio[0]["index"] if audio else None
    chosen_audio = next((a for a in audio if a["index"] == body.audio_index), audio[0] if audio else None)
    burn = None
    if body.subtitle_key:
        sub = next((s for s in f["subtitles"] if s["key"] == body.subtitle_key), None)
        if sub and sub.get("image"):
            burn = sub
    container = BROWSER_CONTAINERS.get(f["container"] or "", f["container"])
    if (body.quality == "original" and not burn
            and container in caps.containers
            and f["video_codec"] in caps.video
            and (not f["hdr"] or caps.hdr)
            and (chosen_audio is None or (chosen_audio["index"] == first_audio and chosen_audio["codec"] in caps.audio))):
        too_hard = _beyond(f, caps)
        if not too_hard:
            return "direct", "Your browser plays this file as it is"
        # The codec and container are fine and the screen still cannot manage the stream. Repackaging
        # would not help — a remux copies the video through untouched, same level, same bitrate, same
        # stall — so this has to be re-encoded. The reason names the number, because "it does not play"
        # is how this was reported and it explains nothing.
        return "transcode", too_hard
    if burn:
        return "transcode", "Picture subtitles have to be drawn into the video"
    target = transcode.QUALITIES.get(body.quality)
    h264_ok = (f["video_codec"] == "h264" and (f["pix_fmt"] or "yuv420p") in ("yuv420p", "yuvj420p")
               and not f["hdr"])
    fits = target is None or ((f["height"] or 0) <= target[0] and (f["bitrate"] or 0) <= target[1] * 1.3)
    # The same ceiling again, and for the same reason: a remux hands the video stream over exactly as it
    # is. A file the screen would stall on must be re-encoded whichever route it took to get here, so
    # the remux shortcut is closed for it too — otherwise an MKV above the ceiling would be repackaged
    # into MP4 and stall just the same.
    if h264_ok and fits and _beyond(f, caps):
        return "transcode", _beyond(f, caps)
    if h264_ok and fits:
        if container not in caps.containers:
            return "remux", f"The {f['container'].upper()} container is repackaged; video is not re-encoded"
        return "remux", "The audio track is converted; video is not re-encoded"
    if f["video_codec"] not in caps.video:
        return "transcode", f"Your browser can't decode {str(f['video_codec']).upper()} video"
    if f["hdr"]:
        return "transcode", "HDR is tone-mapped to SDR for this screen"
    return "transcode", f"Converted to {body.quality}"


@router.post("/playback")
def start_playback(body: PlaybackBody, user: dict = Depends(auth.current_user)):
    item = get_item(body.item_id, user)
    if item["kind"] not in ("movie", "episode"):
        raise HTTPException(400, "Pick a movie or an episode to play")
    with db() as con:
        if body.file_id:
            frow = con.execute("SELECT id FROM files WHERE id = ? AND item_id = ?", (body.file_id, item["id"])).fetchone()
        else:
            frow = con.execute("SELECT id FROM files WHERE item_id = ? ORDER BY height DESC, size DESC LIMIT 1",
                               (item["id"],)).fetchone()
        if not frow:
            raise HTTPException(404, "No playable file for this title")
        meta = None
        if item["kind"] == "episode":
            meta = con.execute(f"{EPISODE_JOIN} WHERE e.id = ?", (item["id"],)).fetchone()
    f = _file_row(frow["id"])
    if not os.path.exists(f["path"]):
        raise HTTPException(410, "The file is missing from disk. Is the drive or network share mounted?")

    mode, reason = decide(f, body)
    if DEV_VP9 and mode == "remux":
        mode, reason = "transcode", "Development VP9 mode"
    if body.convert and mode == "remux":
        mode, reason = "transcode", "The film as it is did not come up on this screen, so it is converted"
    # The quality the encoder is actually given. Only a converted stream is ours to size: a direct play
    # is the file itself and a remux copies the picture, so neither has a quality to clamp.
    quality = (clamp_quality(body.caps, body.quality, f["height"] or 0)
               if mode == "transcode" else body.quality)
    if quality != body.quality:
        reason = f"{reason} — converted to {quality}, which is as much as this screen takes"
    if body.replace_session:
        # Only your own, and an administrator's anyone's — the same rule `DELETE /api/hls/{sid}` applies
        # eleven lines further down. This one simply did not ask, which made it one line away from
        # being the correct version of itself. The id is 72 random bits and only the administrator's
        # overview lists them, so this was never easy; it was just unchecked.
        victim = transcode.sessions.get(body.replace_session)
        if victim and (victim.user_id == user["id"] or user["is_admin"]):
            transcode.stop_session(body.replace_session)
    display = item["title"]
    subtitle = None
    if meta:
        display = f"{meta['show_title']} · S{meta['parent_index']}:E{meta['index_number']} {item['title']}"
        subtitle = f"S{meta['parent_index']}:E{meta['index_number']} · {item['title']}"
    result = {
        "mode": mode, "reason": reason, "file": file_info({**f, "audio": json.dumps(f["audio"]),
                                                          "subtitles": json.dumps([s for s in f["subtitles"]
                                                                                   if not s.get("downloaded")])}),
        "duration": f["duration"], "item_id": item["id"],
        "title": meta["show_title"] if meta else item["title"], "subtitle": subtitle,
        "next_id": next_episode_id(item["id"]) if item["kind"] == "episode" else None,
        "audio_index": body.audio_index if body.audio_index is not None else (f["audio"][0]["index"] if f["audio"] else None),
        "quality": quality, "encoder": transcode.hw["encoder"] if mode == "transcode" else None,
    }
    if mode == "direct":
        result.update(url=f"/api/stream/file/{f['id']}", offset=0, session_id=None)
        return result

    wanted = max(0.0, min(body.start, (f["duration"] or 0) - 2)) if body.start else 0.0
    # Begin the stream on the keyframe at or before the wanted position (see _stream_start);
    # the player then skips the few seconds of lead-in, so playback still starts exactly where asked.
    start, origin = _stream_start(f["path"], wanted)
    # Two questions to the file, asked at the same time: does its sound go on to the end, and can it be begun here.
    chosen = next((a for a in f["audio"] if a["index"] == body.audio_index), f["audio"][0] if f["audio"] else None)
    sound = threading.Thread(target=transcode.sound_end, args=(f["path"], chosen["index"], float(f["duration"] or 0), origin),
                             daemon=True) if chosen else None
    if sound:
        sound.start()
    clean = mode != "remux" or _starts_cleanly(f["path"], start)
    if sound:
        sound.join(transcode.SOUND_END_TIME + 0.5)
    if not clean:
        mode, reason = "transcode", "This film can't be started at this point as it is, so it is converted"
        result.update(mode=mode, reason=reason, encoder=transcode.hw["encoder"])
    burn = None
    if body.subtitle_key:
        sub = next((s for s in f["subtitles"] if s["key"] == body.subtitle_key), None)
        if sub and sub.get("image"):
            burn = sub["index"]
    session = transcode.start_session(user=user, item={**item, "display_title": display}, f=f, mode=mode,
                                      quality=quality, start=start, audio_index=body.audio_index,
                                      burn_sub_index=burn, origin=origin)
    session.lead = max(0.0, wanted - start)
    result.update(url=f"/api/hls/{session.id}/index.m3u8", offset=start, lead=round(wanted - start, 3), origin=origin,
                  session_id=session.id,
                  burned_subtitle=body.subtitle_key if burn is not None else None)
    return result


# ---- direct streaming with HTTP range support ------------------------------------

_RANGE = re.compile(r"bytes=(\d*)-(\d*)")
CHUNK = 1024 * 1024


def _ranged_file(request: Request, path: str, media_type: str, download_name: str | None = None):
    size = os.path.getsize(path)
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "no-cache"}
    if download_name:
        headers["Content-Disposition"] = f'attachment; filename="{download_name}"'
    header = request.headers.get("range")
    m = _RANGE.match(header or "")
    if not m or (not m.group(1) and not m.group(2)):
        return FileResponse(path, media_type=media_type, headers=headers)
    if m.group(1):
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else size - 1
    else:  # suffix range: last N bytes
        start = max(size - int(m.group(2)), 0)
        end = size - 1
    end = min(end, size - 1)
    if start > end or start >= size:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})

    def body():
        with open(path, "rb") as fh:
            fh.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                data = fh.read(min(CHUNK, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    headers.update({"Content-Range": f"bytes {start}-{end}/{size}", "Content-Length": str(end - start + 1)})
    return StreamingResponse(body(), status_code=206, media_type=media_type, headers=headers)


def _guess_type(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return {".mkv": "video/x-matroska", ".m4v": "video/mp4", ".webm": "video/webm", ".flac": "audio/flac",
            ".m4a": "audio/mp4", ".m4b": "audio/mp4", ".opus": "audio/ogg", ".ogg": "audio/ogg", ".mp3": "audio/mpeg",
            ".wav": "audio/wav"}.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream"


@router.get("/stream/file/{file_id}")
def stream_file(file_id: int, request: Request, download: int = 0, user: dict = Depends(auth.current_user)):
    f = _file_row(file_id)
    auth.check_item_access(user, f["library_id"])
    if not os.path.exists(f["path"]):
        raise HTTPException(410, "The file is missing from disk")
    return _ranged_file(request, f["path"], _guess_type(f["path"]),
                        os.path.basename(f["path"]) if download else None)


@router.get("/stream/track/{item_id}")
def stream_track(item_id: int, request: Request, transcode_audio: int = 0, file: int = 0, start: float = 0,
                 user: dict = Depends(auth.current_user)):
    """A song, or one part of an audiobook (file=the part's id; start=seconds into it, only when converting)."""
    item = get_item(item_id, user)
    with db() as con:
        if file:
            row = con.execute("SELECT * FROM files WHERE item_id = ? AND id = ?", (item["id"], file)).fetchone()
        else:
            row = con.execute("SELECT * FROM files WHERE item_id = ?", (item["id"],)).fetchone()
    if not row or not os.path.exists(row["path"]):
        raise HTTPException(410, "The file is missing from disk")
    if not transcode_audio:
        return _ranged_file(request, row["path"], _guess_type(row["path"]))
    seek = ["-ss", f"{max(0.0, start):.2f}"] if start > 0 else []
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", *seek, "-i", row["path"], "-vn", "-map", "0:a:0",
           "-c:a", "libmp3lame", "-b:a", "256k", "-f", "mp3", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def body():
        try:
            while True:
                data = proc.stdout.read(64 * 1024)
                if not data:
                    break
                yield data
        finally:
            proc.kill()

    return StreamingResponse(body(), media_type="audio/mpeg")


# ---- HLS ------------------------------------------------------------------------

def _session_for(sid: str, user: dict) -> transcode.Session:
    session = transcode.sessions.get(sid)
    if not session or (session.user_id != user["id"] and not user["is_admin"]):
        raise HTTPException(404, "This stream has ended. Press play again.")
    return session


@router.get("/hls/{sid}/index.m3u8")
def hls_playlist(sid: str, user: dict = Depends(auth.current_user)):
    session = _session_for(sid, user)
    transcode.touch(session)
    path = session.directory / "index.m3u8"
    if not transcode.wait_for(session, path, timeout=45):
        detail = session.error or "The server could not start this stream in time"
        raise HTTPException(500, detail[-400:])
    transcode.first_list(session, path)
    return PlainTextResponse(path.read_text(), media_type="application/vnd.apple.mpegurl",
                             headers={"Cache-Control": "no-cache"})


@router.get("/hls/{sid}/{segment}")
def hls_segment(sid: str, segment: str, user: dict = Depends(auth.current_user)):
    m = re.fullmatch(r"seg(\d{5})\.(ts|m4s)|init\.mp4", segment)
    if not m:
        raise HTTPException(404, "Unknown segment")
    session = _session_for(sid, user)
    transcode.touch(session, int(m.group(1)) if m.group(1) else None)
    path = session.directory / segment
    if not transcode.wait_for(session, path, timeout=40):
        raise HTTPException(404, "Segment not ready")
    media = "video/mp2t" if segment.endswith(".ts") else "video/mp4"
    return FileResponse(path, media_type=media, headers={"Cache-Control": "no-cache"})


@router.delete("/hls/{sid}")
def hls_stop(sid: str, user: dict = Depends(auth.current_user)):
    session = transcode.sessions.get(sid)
    if session and (session.user_id == user["id"] or user["is_admin"]):
        transcode.stop_session(sid)
    return {"ok": True}


# ---- subtitles ------------------------------------------------------------------

@router.get("/subs/{file_id}/{key}.vtt")
def subtitle_vtt(file_id: int, key: str, user: dict = Depends(auth.current_user)):
    f = _file_row(file_id)
    auth.check_item_access(user, f["library_id"])
    sub = next((s for s in f["subtitles"] if s["key"] == key), None)
    if not sub or not sub.get("text"):
        raise HTTPException(404, "Subtitle track not found")
    text = subtitles.to_vtt(f, sub)
    if text is None:
        raise HTTPException(500, "This subtitle track could not be converted")
    return PlainTextResponse(text, media_type="text/vtt; charset=utf-8")


# ---- progress / now playing -------------------------------------------------------

class ProgressBody(BaseModel):
    item_id: int
    position: float
    duration: float | None = None
    state: str = "playing"           # playing | paused | stopped
    play_id: str | None = None
    mode: str | None = None
    quality: str | None = None
    # 1.26.13: the name this device was given (Settings › Media pages), kept with the watch state so the
    # history can say where a title was watched. Optional — an older page sends none, and nothing changes.
    # Trimmed, never refused: a refused report would stop progress being saved at all.
    device: str | None = None


@router.post("/progress")
def report_progress(body: ProgressBody, user: dict = Depends(auth.current_user)):
    item = get_item(body.item_id, user)
    # Namespaced to the caller. `play_id` comes from the client, so without the prefix one viewer could
    # name another's key and delete or overwrite their entry in the administrator's Now Playing panel.
    key = f"{user['id']}:{body.play_id}" if body.play_id else f"{user['id']}-{body.item_id}"
    with _np_lock:
        if body.state == "stopped":
            now_playing.pop(key, None)
        else:
            now_playing[key] = {"user": user["username"], "item_id": item["id"], "title": item["title"],
                                "kind": item["kind"], "position": body.position, "duration": body.duration,
                                "state": body.state, "mode": body.mode, "quality": body.quality,
                                "updated": time.time()}
        for k in [k for k, v in now_playing.items() if time.time() - v["updated"] > 60]:
            now_playing.pop(k, None)
    if item["kind"] in ("track", "book"):         # films and channels are measured by the check-ins (players.py)
        activity.tell("listen", user_id=user["id"], device=(body.device or "").strip()[:40], item_id=item["id"],
                      state=body.state or "playing", position=body.position, duration=body.duration or 0)
    if item["kind"] not in ("movie", "episode", "book") or not body.duration:
        return {"ok": True}
    # Finished at 92 %, or inside the last two minutes (end credits) of anything longer than 20 minutes.
    # A book has no credits: finished in its last half minute.
    if item["kind"] == "book":
        done = body.position / body.duration >= 0.97 and body.duration - body.position < 60
    else:
        done = body.position / body.duration >= 0.92 or (body.duration > 1200 and body.duration - body.position < 120)
    device = (body.device or "").strip()[:40] or None
    with db() as con:
        prev = con.execute("SELECT completed FROM watch_state WHERE user_id = ? AND item_id = ?",
                           (user["id"], item["id"])).fetchone()
        if done:
            con.execute("INSERT INTO watch_state(user_id, item_id, position, duration, completed, play_count, updated_at, device) "
                        "VALUES(?, ?, 0, ?, 1, 1, ?, ?) ON CONFLICT(user_id, item_id) DO UPDATE SET position = 0, "
                        "duration = excluded.duration, completed = 1, updated_at = excluded.updated_at, "
                        "play_count = play_count + (completed = 0), device = COALESCE(excluded.device, device)",
                        (user["id"], item["id"], body.duration, now(), device))
        elif body.position > 15 or prev:
            con.execute("INSERT INTO watch_state(user_id, item_id, position, duration, completed, updated_at, device) "
                        "VALUES(?, ?, ?, ?, 0, ?, ?) ON CONFLICT(user_id, item_id) DO UPDATE SET "
                        "position = excluded.position, duration = excluded.duration, completed = 0, "
                        "updated_at = excluded.updated_at, device = COALESCE(excluded.device, device)",
                        (user["id"], item["id"], body.position, body.duration, now(), device))
    if done and not (prev and prev["completed"]):
        from . import events                       # 1.26.0: "finished", once, the moment it becomes true
        events.publish("finished", {"item_id": item["id"], "kind": item["kind"]},
                       user_id=user["id"], library_id=item.get("library_id"))
    return {"ok": True, "completed": done}


def current_now_playing() -> list[dict]:
    with _np_lock:
        return sorted(({"play_id": k, **v} for k, v in now_playing.items()
                       if time.time() - v["updated"] < 60), key=lambda v: v["user"])
