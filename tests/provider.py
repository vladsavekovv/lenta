"""A pretend internet television provider, as strict as the real one: an address on the list is good for one opening, reading
the list again ends whatever was being watched with it, and the list and the channel must be asked for by the same player.
It writes down everybody who ever speaks to it, which is what the tests are after."""
import http.server
import re
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

DIR = Path(tempfile.mkdtemp(prefix="lenta-provider-"))
PNG = __import__("base64").b64decode("iVBORw0KGgoAAAANSUhEUgAAAIwAAAA4CAIAAACg+YcKAAAACXBIWXMAAAABAAAAAQBPJcTWAAAArElEQVR4nO3RQQ2AMAAEwWpBAv4dVAg2UEAIn9JN5rICLplx2fYbfx+w90EKDFJgkAKDFBikwCAF9og0j1OLgxQIUiBIgSAFghQIUiBIgSAFghQIUiBIgSAFghQIUiBIgSAFghQIUiBIgSAFghQIUiBIgSAFghQIUiBIgSAFghQIUiBIgSAFghQIUiBIgSAFghQIUiBIgT4j2T6DFBikwCAFBikwSIFBCgxSYDcZjS/teVC1JgAAAABJRU5ErkJggg==")
CHANNELS = [  # group, name, guide, what is sent
    ("Политематични", "БНТ 1", "bnt1", "h264"), ("Политематични", "Нова", "nova", "h264"), ("Спорт", "RING BG", "ring", "h264"),
    ("Политематични", "БНТ 1 HD", "bnt1", "h264"), ("Политематични", "Nova HD", "nova", "h264"), ("Спорт", "RING BG HD", "ring", "h264"),
    ("Спорт", "Eurosport", "euro", "mpeg2"), ("Спорт", "Diema Sport 2 4K", "ds2", "h264"), ("Спорт", "Diema Sport 2 HD", "ds2", "h264"),
    ("Документални", "Travel TV", "ttv", "h264"), ("Документални", "Travel Channel HD", "tch", "h264"), ("Документални", "Discovery Channel", "disc", "h264"),
    ("Документални", "Discovery HD", "disc", "h264"), ("Политематични", "Nova HD 50p test", "nova", "h264"),
    ("За ниска скорост", "bTV LQ", "btv", "h264"), ("За възрастни", "Night HD", "n", "h264"), ("Кино", 'Кино, "Арена"', "kino", "h264"),
    ("Кино", "Breaks", "brk", "breaks"), ("Кино", "Closed", "cls", "closed"), ("Кино", "Inside", "ins", "inside")]


def make():
    for name, codec, sound in (("h264", ["-c:v", "libx264", "-preset", "ultrafast", "-g", "25", "-b:v", "800k", "-pix_fmt", "yuv420p"], "mp2"),
                               ("mpeg2", ["-c:v", "mpeg2video", "-g", "12", "-b:v", "1500k"], "mp2")):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=640x360:r=25", "-f", "lavfi", "-i", "sine=f=440:r=48000", "-t", "90",
                        *codec, "-c:a", sound, "-ac", "2", "-f", "mpegts", str(DIR / f"{name}.ts")], check=True)

    # The same picture with damage in every tenth frame. A browser gives up at the first one it meets; FFmpeg mends it and goes on.
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(DIR / "h264.ts"), "-map", "0", "-c", "copy", "-bsf:v", "noise=amount='if(not(mod(n,10)),60,0)'",
                    "-f", "mpegts", str(DIR / "picky.ts")], check=True)


class Provider:
    def __init__(self, tokens=("AA:01", "AA:02")):
        make()
        self.ip = next((a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET) if not a[4][0].startswith("127.")), "")
        if not self.ip:
            self.ip = subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split()[0]
        self.tokens, self.met, self.keys, self.lists, self.live, self.n = set(tokens), [], {}, {t: 0 for t in tokens}, {}, 0
        self.lock = threading.Lock()
        self.extra = []
        # Going back (1.40.0): which channels can, as the list says it; and how the past is sent: "whole" hours, or only up to
        # "now", or not at all ("none"). `asked` is every moment that was asked for.
        self.back, self.archive, self.asked = {}, "whole", []
        self.burst, self.join = 4, 0          # seconds sent at once before it goes on as broadcast; where in the broadcast a viewer comes in
        self.guide_after_list, self.listed = False, False          # NetTV on 28 Dec: a guide asked for without the list first came empty
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):
                pass

            def answer(self, code, body=b"", kind="text/plain"):
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                with me.lock:
                    me.met.append({"path": self.path, **{k.lower(): v for k, v in self.headers.items()}})
                m = re.match(r"/(m|x|logo|play)/([^/]+)", self.path)
                try:
                    return getattr(self, m[1])(m[2]) if m else self.answer(404)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def m(self, token):
                if token not in me.tokens:
                    return self.answer(401, b"Well, no access granted!")
                with me.lock:
                    me.lists[token] += 1
                    me.listed = True
                    me.keys = {k: v for k, v in me.keys.items() if v[0] != token}
                    out = [f'#EXTM3U url-tvg="{me.base}/x/{token}"']
                    for group, name, guide, sent in CHANNELS + me.extra:
                        me.n += 1
                        key = f"K{me.n}"
                        me.keys[key] = (token, sent, name, self.headers.get("User-Agent"), me.lists[token])
                        safe = name.replace('"', "'")
                        where = "http://127.0.0.1:9/secret" if sent == "inside" else f"{me.base}/play/{key}?t={token}"
                        back = me.back.get(name)
                        if back == "default":
                            more = f' catchup="default" catchup-days="7" tvg-rec="7" catchup-source="{where}&utc=${{start}}&lutc=${{timestamp}}&duration=${{duration}}"'
                        else:
                            more = {"append": ' catchup="append" catchup-days="2" catchup-source="?utc={utc}&lutc={lutc}"', "shift": ' catchup="shift" catchup-days="0.5"',
                                    "other": ' catchup="flussonic" catchup-days="3"'}.get(back, "")
                        out += [f'#EXTINF:-1 tvg-id="{guide}" tvg-name="{safe}" tvg-logo="{me.base}/logo/{guide}.png" group-title="{group}"{more},{name}', where]
                self.answer(200, "\n".join(out).encode())

            def x(self, _token):
                was, me.listed = me.listed, False
                if me.guide_after_list == "never" or me.guide_after_list and not was:
                    return self.answer(200, b'<?xml version="1.0" encoding="UTF-8"?><tv></tv>')
                now = time.time()
                t = lambda s: time.strftime("%Y%m%d%H%M%S +0200", time.gmtime(s + 7200))
                rows = "".join(f'<programme start="{t(now - 1800 + i * 3600)}" stop="{t(now + 1800 + i * 3600)}" channel="{g}"><title lang="bg">Предаване {g} {i}</title>'
                               f"<desc>За какво &amp; защо</desc></programme>" for g in ("bnt1", "nova", "ring") for i in range(5))
                rows = '<programme start="00000000000000 +0200" stop="00000000000000 +0200" channel="nova"><title>Без дата</title></programme>' + rows      # sent on 28 Dec
                self.answer(200, __import__("gzip").compress(f'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE tv SYSTEM "xmltv.dtd"><tv>{rows}</tv>'.encode()))

            def logo(self, _name):
                self.answer(200, PNG, "image/png")

            def play(self, key):
                key = key.split("?")[0]
                past = dict(re.findall(r"[?&](utc|lutc|duration)=([^&]*)", self.path))
                with me.lock:
                    got = me.keys.pop(key, None)                     # good for one opening
                if not got or got[1] == "closed" or got[3] != self.headers.get("User-Agent"):
                    return self.answer(403)
                token, sent, name, _ua, read = got
                if past:
                    me.asked.append((name, past))
                    if me.archive == "none" or not all(v.isdigit() for v in past.values()):
                        return self.answer(404)
                self.send_response(200)
                self.send_header("Content-Type", "video/mp2t")
                self.end_headers()
                with me.lock:
                    me.live[key] = name
                try:
                    data = (DIR / (f"{sent}.ts" if sent in ("mpeg2", "picky") else "h264.ts")).read_bytes()
                    step, t0, at = len(data) // 900, time.time(), int(len(data) * me.join / 90) // 188 * 188
                    came, stop, burst = at, len(data), me.burst
                    if past:                              # a day is an hour is ninety seconds here: the same moment is the same picture
                        whole, utc = len(data) / 90, int(past["utc"])
                        at = came = int(utc % 60 * whole) // 188 * 188
                        left = min(int(past.get("duration", 3600)), 29) if me.archive == "whole" else min(29, time.time() - utc)
                        stop, burst = min(len(data), int(at + left * whole)), 20
                    while at < stop and me.lists[token] == read:     # the list was read again: this one is over
                        if sent == "breaks" and at > step * 60 and me.lists[token] < 90 and not me.__dict__.get("mended"):
                            me.mended = True
                            return
                        self.wfile.write(data[at:at + step])
                        at += step
                        ahead = (at - came) / len(data) * 90 - burst - (time.time() - t0)     # so much at once, then as it is broadcast
                        if ahead > 0:
                            time.sleep(ahead)
                finally:
                    with me.lock:
                        me.live.pop(key, None)

        class S(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *a):
                pass
        self.server = S((self.ip, 0), H)
        self.base = f"http://{self.ip}:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def address(self, token="AA:01"):
        return f"{self.base}/m/{token}"

    def on(self):
        with self.lock:
            return sorted(self.live.values())
