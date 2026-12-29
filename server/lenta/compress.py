"""Pages, styles, scripts and lists go out compressed (1.35.0).

LENTA sent everything as it was: the script a 2017 television starts with is 659 KB and its styles 261 KB, and
gzip makes 208 and 45 of them. Only text that is complete in one answer is touched. Film, pictures, stream
pieces, playlists and the live event stream pass through exactly as they were, untouched and unbuffered.
"""
import gzip
import logging
from collections import OrderedDict

log = logging.getLogger("lenta")

FILES = {"text/javascript", "application/javascript", "text/css", "text/html", "image/svg+xml",
         "application/manifest+json", "text/markdown"}
LISTS = {"application/json"}
SMALLEST = 1400            # it already fits in one packet
LARGEST = 4 * 1024 * 1024
KEPT = 40                  # files whose compressed copy is kept, so each is compressed once


class Compress:
    def __init__(self, app):
        self.app = app
        self.kept: OrderedDict[tuple, bytes] = OrderedDict()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "GET":
            return await self.app(scope, receive, send)
        asked = {k: v for k, v in scope["headers"] if k in (b"accept-encoding", b"range")}
        if b"gzip" not in asked.get(b"accept-encoding", b"") or b"range" in asked:
            return await self.app(scope, receive, send)

        start = None           # the answer's first message, held back until we know what to do with it
        parts: list[bytes] = []
        kind = None            # "file", "list" or None: pass it through

        async def watch(message):
            nonlocal start, kind
            if message["type"] == "http.response.start":
                headers = {k.lower(): v for k, v in message["headers"]}
                ctype = headers.get(b"content-type", b"").split(b";")[0].decode("latin-1").strip()
                size = int(headers.get(b"content-length", b"0") or 0)
                fits = SMALLEST <= size <= LARGEST            # a length means it is complete: a stream has none
                if message["status"] == 200 and fits and b"content-encoding" not in headers:
                    kind = "file" if ctype in FILES else "list" if ctype in LISTS else None
                if kind is None:
                    return await send(message)
                start = message
                return None
            if message["type"] != "http.response.body" or kind is None:
                return await send(message)
            parts.append(message.get("body", b""))
            if message.get("more_body"):
                return None
            body = self.squeeze(b"".join(parts), kind, scope["path"], start["headers"])
            headers = []
            for k, v in start["headers"]:
                low = k.lower()
                if low == b"content-length":
                    continue
                if low == b"etag" and not v.startswith(b"W/"):
                    v = b"W/" + v                              # the same file, not the same bytes
                headers.append((k, v))
            headers += [(b"content-encoding", b"gzip"), (b"content-length", str(len(body)).encode()), (b"vary", b"Accept-Encoding")]
            await send({**start, "headers": headers})
            await send({"type": "http.response.body", "body": body})

        await self.app(scope, receive, watch)

    def squeeze(self, body: bytes, kind: str, path: str, headers) -> bytes:
        if kind == "list":
            return gzip.compress(body, 4, mtime=0)
        tag = next((v for k, v in headers if k.lower() == b"etag"), b"")
        key = (path, tag, len(body))
        if tag and key in self.kept:
            self.kept.move_to_end(key)
            return self.kept[key]
        small = gzip.compress(body, 9, mtime=0)
        if tag:
            self.kept[key] = small
            while len(self.kept) > KEPT:
                self.kept.popitem(last=False)
        return small
