"""Reading RAR and 7z archives through the system's libarchive (1.31.0).

Bulgarian subtitle sites hand out .rar far more often than .zip. Python reads only zip by itself, and every
RAR module for Python shells out to `unrar`, which is not free software and not in Ubuntu's main archive.
libarchive is: it reads RAR 4, RAR 5 and 7z, it is BSD-licensed, and on Ubuntu it is one package
(`libarchive13t64`) that many things already pull in. It is reached through ctypes, so LENTA gains no Python
dependency, and when the library is missing `available()` says so and the upload says to send a .zip.

Only reading, only into memory, and only within the limits the caller gives: an archive is untrusted.
"""
import ctypes
import ctypes.util

ARCHIVE_EOF = 1
ARCHIVE_OK = 0
ARCHIVE_WARN = -20
AE_IFREG = 0o100000

_lib = None
_tried = False


class ArchiveError(Exception):
    pass


def _load():
    global _lib, _tried
    if _tried:
        return _lib
    _tried = True
    for name in (ctypes.util.find_library("archive"), "libarchive.so.13", "libarchive.so"):
        if not name:
            continue
        try:
            lib = ctypes.CDLL(name)
        except OSError:
            continue
        p, i, s, ll = ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_longlong
        sig = {"archive_read_new": ([], p), "archive_read_free": ([p], i),
               "archive_read_support_format_rar": ([p], i), "archive_read_support_format_7zip": ([p], i),
               "archive_read_open_memory": ([p, ctypes.c_char_p, s], i),
               "archive_read_next_header": ([p, ctypes.POINTER(p)], i),
               "archive_read_data": ([p, ctypes.c_char_p, s], ctypes.c_ssize_t),
               "archive_read_data_skip": ([p], i), "archive_error_string": ([p], ctypes.c_char_p),
               "archive_entry_pathname": ([p], ctypes.c_char_p), "archive_entry_filetype": ([p], ctypes.c_uint),
               "archive_entry_size": ([p], ll)}
        try:
            for fn, (args, res) in sig.items():
                f = getattr(lib, fn)
                f.argtypes, f.restype = args, res
        except AttributeError:
            continue
        lib.rar5 = hasattr(lib, "archive_read_support_format_rar5")
        if lib.rar5:
            lib.archive_read_support_format_rar5.argtypes, lib.archive_read_support_format_rar5.restype = [p], i
        lib.encrypted = hasattr(lib, "archive_entry_is_encrypted")
        if lib.encrypted:
            lib.archive_entry_is_encrypted.argtypes, lib.archive_entry_is_encrypted.restype = [p], i
        _lib = lib
        break
    return _lib


def available() -> bool:
    return _load() is not None


def _name(raw: bytes | None) -> str:
    if not raw:
        return ""
    for enc in ("utf-8", "cp1251"):              # an old RAR stores names in the packer's code page
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def members(data: bytes, *, look=300, member_max=5 << 20, total_max=60 << 20, want=lambda name: True):
    """[(name, bytes or None, reason)] for each regular file: bytes when it was read, otherwise a reason
    ("too large", "password protected", "could not be unpacked"). `want(name)` decides which are read at all."""
    lib = _load()
    if lib is None:
        raise ArchiveError("unavailable")
    a = lib.archive_read_new()
    if not a:
        raise ArchiveError("unavailable")
    out, total = [], 0
    buf = ctypes.create_string_buffer(data, len(data))   # kept alive for the whole read
    try:
        lib.archive_read_support_format_rar(a)
        if lib.rar5:
            lib.archive_read_support_format_rar5(a)
        lib.archive_read_support_format_7zip(a)
        if lib.archive_read_open_memory(a, buf, len(data)) != ARCHIVE_OK:
            raise ArchiveError(_err(lib, a))
        entry = ctypes.c_void_p()
        seen = 0
        while seen < look:
            r = lib.archive_read_next_header(a, ctypes.byref(entry))
            if r == ARCHIVE_EOF:
                break
            if r not in (ARCHIVE_OK, ARCHIVE_WARN):
                if not out:
                    raise ArchiveError(_err(lib, a))
                break                                    # a damaged tail: keep what was read
            seen += 1
            if lib.archive_entry_filetype(entry) != AE_IFREG:
                continue
            name = _name(lib.archive_entry_pathname(entry))
            if not want(name):
                continue
            if lib.encrypted and lib.archive_entry_is_encrypted(entry) > 0:
                out.append((name, None, "password protected"))
                continue
            size = lib.archive_entry_size(entry)
            if size > member_max or total + max(size, 0) > total_max:
                out.append((name, None, "too large"))
                continue
            chunks, got, bad = [], 0, False
            piece = ctypes.create_string_buffer(65536)
            while True:                                  # read no more than the limit: a header can lie
                n = lib.archive_read_data(a, piece, 65536)
                if n == 0:
                    break
                if n < 0:
                    bad = True
                    break
                got += n
                if got > member_max or total + got > total_max:
                    bad = "too large"
                    break
                chunks.append(piece.raw[:n])
            if bad:
                out.append((name, None, bad if isinstance(bad, str) else "could not be unpacked"))
                if bad is True:
                    break                                # the stream is out of step after a failed read
                continue
            total += got
            out.append((name, b"".join(chunks), ""))
    finally:
        lib.archive_read_free(a)
    return out


def _err(lib, a) -> str:
    msg = lib.archive_error_string(a)
    return msg.decode("utf-8", "replace") if msg else "not an archive this server can open"
