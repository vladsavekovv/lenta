"""Out Now (outnow.py): what has just come out and is not on this server.

Read by anyone signed in, and since 1.27.1 by an assistant key (Vlad, 30 Nov 2026: "go ahead do it").
Every word on these pages is TMDB's, so a key gets them by the same rule as everywhere else:

  watch key   the list as ids, dates and reasons — enough for "how many new films this week?"
  titles key  the same list with titles, years and pictures, and one title's details

A person's own session gets the page's full answer, as before. The answer a key gets is described in
contract/assistant.json and nothing else is added to it.

1.28.0 — an Out Now title has what a library title has (Vlad: "same options all other tiles have …
no difference. Keep all these things under the same structure we currently use"): the hover preview,
My list, Watched, and for an administrator the same editor — metadata, artwork, trailer, Refresh
Metadata and Fix match. The editor endpoints below mirror `/api/admin/items/{id}/…` one for one, so
`editor.js` drives both with nothing but a different base address. The shapes are the editor's.
"""
from __future__ import annotations

import urllib.error
from datetime import timedelta

from fastapi import Query, APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from . import api_editor, assistant, auth, images, metadata, outnow, safefetch
from .metadata import TMDB, TMDBError

router = APIRouter(prefix="/api/outnow")
admin = APIRouter(prefix="/api/admin/outnow", dependencies=[Depends(auth.admin_user)])


# What a key is given of each title. Titles, years, ratings, genres, pictures and IMDb ids are TMDB's
# and need `titles`. `when` and `rank` (1.29.0) are LENTA's own: which list, and the anticipation order.
KEY_FIELDS = ("media", "tmdb_id", "release_date", "reason", "season", "when", "rank")
TITLE_FIELDS = ("title", "year", "label", "rating", "poster", "backdrop", "genres", "imdb_id", "countries")
DETAIL_FIELDS = ("original_title", "overview", "genres", "tagline", "runtime", "seasons", "cast",
                 "directors", "creators", "networks", "owned", "tmdb_url")
GENRES_MAX = 6


def _for_key(card: dict, titles: bool) -> dict:
    out = {k: card.get(k) for k in KEY_FIELDS}
    if titles:
        out.update({k: card.get(k) for k in TITLE_FIELDS})
        out["genres"] = card.get("genres") or []
        out["page"] = f"#/outnow/{card['media']}/{card['tmdb_id']}"
    return out


def _genres(genre: str) -> list[str]:
    """`genre=Horror,Thriller` — one or more, any of them matches. A name TMDB does not use is refused
    with the names it does, so "any new horror films?" cannot quietly become "nothing" over a typo."""
    asked = [g.strip()[:40] for g in genre.split(",") if g.strip()]
    if len(asked) > GENRES_MAX:
        raise HTTPException(400, f"genre takes at most {GENRES_MAX} names")
    known = outnow.known_genres()
    folded = {k.casefold() for k in known}
    bad = [g for g in asked if folded and g.casefold() not in folded]
    if bad:
        raise HTTPException(400, {"error": f"unknown genre: {', '.join(bad)}", "known": known})
    return asked


COUNTRY_MAX = 12


def _countries(country: str) -> list[str]:
    """1.32.0: `country=US,GB` or a group, `europe` / `america`. Any of them matches. Only the countries
    Out Now fetches are known; anything else is refused with the list, as an unknown genre is."""
    asked = [c.strip()[:12] for c in country.split(",") if c.strip()]
    if len(asked) > COUNTRY_MAX:
        raise HTTPException(400, f"country takes at most {COUNTRY_MAX} codes")
    bad = [c for c in asked if c.lower() not in outnow.GROUPS and c.upper() not in outnow.COUNTRIES]
    if bad:
        raise HTTPException(400, {"error": f"unknown country: {', '.join(bad)}",
                                  "known": sorted(outnow.COUNTRIES), "groups": sorted(outnow.GROUPS)})
    return asked


@router.get("")
def titles(kind: str = "any", days: int | None = None, genre: str = "", year: int | None = None, country: str = "",
           sort: str = "", status: str = "", when: str | None = None, limit: int | None = None,
           q: str = Query("", max_length=200), user: dict = Depends(auth.current_user)) -> dict:
    if kind not in ("any", "movie", "show"):
        raise HTTPException(400, "kind is any, movie or show")
    q = q.strip()
    # 1.30.0: a search by name looks through both lists unless told which (when=any is both).
    when = when or (outnow.ANY if q else outnow.OUT)
    if when not in (*outnow.WHEN, outnow.ANY):
        raise HTTPException(400, "when is out, soon or any")
    span = {outnow.OUT: outnow.WINDOW_DAYS, outnow.SOON: outnow.SOON_DAYS}.get(when)
    if days is not None and (span is None or not 1 <= days <= span):
        raise HTTPException(400, "days goes with when=out (1 to 30) or when=soon (1 to 365)")
    if sort and sort not in outnow.SORTS:
        raise HTTPException(400, f"sort is one of: {', '.join(outnow.SORTS)}")
    if status not in outnow.STATUS:
        raise HTTPException(400, "status is unwatched, watched or mylist")
    if limit is not None and not 1 <= limit <= 200:
        raise HTTPException(400, "limit is 1 to 200")
    key = user.get("key")
    got = outnow.titles(kind, None if key else user["id"], genre=_genres(genre), year=year, sort=sort,
                        status="" if key else status, when=when, q=q, country=_countries(country))
    if days is not None:
        if when == "out":
            since = (outnow.today() - timedelta(days=days - 1)).isoformat()
            got["titles"] = [t for t in got["titles"] if t["release_date"] >= since]
        else:
            until = (outnow.today() + timedelta(days=days)).isoformat()
            got["titles"] = [t for t in got["titles"] if t["release_date"] <= until]
    count = len(got["titles"])
    if limit is not None:
        got["titles"] = got["titles"][:limit]
    if not key:
        return got
    full = assistant.has(user, "titles")
    return {"titles": [_for_key(t, full) for t in got["titles"]], "count": count, "when": when,
            "sort": got["sort"], "days": days or span, "updated": got["updated"], "enabled": got["enabled"]}


# What a key is told about one title beyond the list fields (1.30.0). LENTA's own answers: whether the
# title is on a list today, when TMDB was last asked, and whether the library already has it.
LOOKUP_FIELDS = ("listed", "date_checked_at", "local_release", "on_server", "item_id")


@router.get("/wishes")
def wishes(user: dict = Depends(auth.current_user)) -> dict:
    """My list's Out Now half: what this person put on My list that is not on the server yet."""
    return {"titles": outnow.wishes(user["id"])}


def _kind(kind: str) -> str:
    if kind not in outnow.KINDS:
        raise HTTPException(404, "Not on Out Now")
    return kind


@router.get("/{kind}/{tmdb_id}")
def detail(kind: str, tmdb_id: int, user: dict = Depends(auth.current_user)) -> dict:
    key = user.get("key")
    # 1.30.0: any film or series by its TMDB id — on a list, kept, or neither (then fetched from TMDB
    # and not stored: reading changes nothing). 404 only when TMDB itself has no such title.
    got = outnow.detail(_kind(kind), tmdb_id, None if key else user["id"], user=user, lookup=True)
    if got is None:
        raise HTTPException(404, "TMDB has no such title")
    if not key:
        return got
    # Only a titles key reaches this (assistant.ALLOW); it gets the title's facts, not the page's plumbing.
    out = _for_key(got, True)
    out.update({k: got.get(k) for k in DETAIL_FIELDS})
    out["genres"] = got.get("genres") or []
    out["cast"] = [{"name": c["name"], "character": c.get("character") or ""} for c in got.get("cast") or []]
    for k in ("directors", "creators", "networks"):
        out[k] = got.get(k) or []
    out["trailer"] = bool(got.get("trailer"))
    out["details"] = bool(got.get("details"))
    out.update({k: got.get(k) for k in LOOKUP_FIELDS})
    return out


@router.get("/{kind}/{tmdb_id}/preview")
def preview(kind: str, tmdb_id: int, user: dict = Depends(auth.current_user)) -> dict:
    """What the hover preview needs, in the shape `/api/items/{id}/preview` gives it: the picture, the
    facts, the trailer, and the person's My list and Watched. No `play` — there is nothing to play."""
    got = outnow.detail(_kind(kind), tmdb_id, user["id"], any_age=True)
    if got is None:
        raise HTTPException(404, "Not on Out Now")
    return {**got, "kind": kind, "outnow": {"kind": kind, "tmdb_id": tmdb_id}, "play": None}


class Mark(BaseModel):
    on: bool | None = None
    watched: bool | None = None


def _known(kind: str, tmdb_id: int) -> None:
    if outnow.detail_row(_kind(kind), tmdb_id, any_age=True) is None:
        raise HTTPException(404, "Not on Out Now")


@router.post("/{kind}/{tmdb_id}/watchlist")
def set_watchlist(kind: str, tmdb_id: int, body: Mark, user: dict = Depends(auth.current_user)) -> dict:
    _known(kind, tmdb_id)
    outnow.set_mark(user["id"], kind, tmdb_id, "watchlist", bool(body.on))
    return {"ok": True}


@router.post("/{kind}/{tmdb_id}/watched")
def set_watched(kind: str, tmdb_id: int, body: Mark, user: dict = Depends(auth.current_user)) -> dict:
    _known(kind, tmdb_id)
    outnow.set_mark(user["id"], kind, tmdb_id, "watched", bool(body.watched))
    return {"ok": True}


@admin.post("/refresh")
def refresh() -> dict:
    if not outnow.enabled():
        raise HTTPException(400, "No TMDB key: add one in Settings › Metadata.")
    outnow.request_refresh(force=True)
    return {"ok": True}


# ---- the editor's endpoints, mirroring /api/admin/items/{id}/… ------------------------------------
def _row(kind: str, tmdb_id: int) -> dict:
    r = outnow.detail_row(_kind(kind), tmdb_id, any_age=True)
    if r is None:
        raise HTTPException(404, "Not on Out Now")
    return r


def _pseudo(kind: str, tmdb_id: int) -> dict:
    """An items-shaped row for the artwork and trailer finders, which read only these fields."""
    import json as _json
    r = _row(kind, tmdb_id)
    e = outnow.edit_of(kind, tmdb_id)
    v = outnow.effective(r, e)
    tid = e["match"]["tmdb_id"] if e.get("match") else tmdb_id
    return {"id": None, "kind": kind, "title": v["title"], "original_title": v["original_title"], "year": v["year"],
            "tmdb_id": tid, "extra": _json.dumps({}), "thumb": None,
            "poster": v["poster"], "backdrop": v["backdrop"], "logo": v["logo"]}


@admin.get("/{kind}/{tmdb_id}/metadata")
def get_metadata(kind: str, tmdb_id: int) -> dict:
    r = _row(kind, tmdb_id)
    e = outnow.edit_of(kind, tmdb_id)
    v = outnow.effective(r, e, live=True)
    fields = list(outnow.EDITABLE[kind])
    values = {}
    for f in fields:
        if f == "release_date":
            values[f] = v.get("premiere")
        elif f in api_editor.LIST_FIELDS:
            values[f] = v.get(f) or []
        else:
            values[f] = v.get(f)
    return {"id": f"{kind}-{tmdb_id}", "kind": kind, "fields": fields, "values": values,
            "locked": sorted(e["locked"]), "artwork": {a: images.url(v.get(a)) for a in outnow.ART},
            "tmdb_id": e["match"]["tmdb_id"] if e.get("match") else tmdb_id, "tmdb_kind": "movie" if kind == "movie" else "tv",
            "matched": True, "files": [], "added_at": None, "updated_at": None, "home_trailer": False,
            "outnow": True}


@admin.put("/{kind}/{tmdb_id}/metadata")
def save_metadata(kind: str, tmdb_id: int, body: api_editor.MetadataBody) -> dict:
    _row(kind, tmdb_id)
    e = outnow.edit_of(kind, tmdb_id)
    allowed = outnow.EDITABLE[kind]
    locked = [f for f in body.locked if f in allowed or f in outnow.ART or f == "trailer"]
    vals = {}
    for f in allowed:
        if f in locked and f in body.values:
            value = api_editor._clean(f, body.values[f])
            if f == "title" and not value:
                raise HTTPException(400, "Title can't be empty")
            vals[f] = value
    e["vals"] = vals
    e["locked"] = locked
    e["art"] = {k: v for k, v in e["art"].items() if k in locked}     # unlocking a picture gives TMDB's back
    if "trailer" in body.values:
        key = body.values.get("trailer")
        if key:
            from . import trailer_sources
            if not trailer_sources.valid_key(key):
                raise HTTPException(400, "That isn't a trailer LENTA can play")
            e["extra"].update(trailer=key, trailer_name=str(body.values.get("trailer_name") or "")[:200],
                              trailer_source=body.values.get("trailer_source") if body.values.get("trailer_source")
                              in ("link", "apple", "kinocheck", "youtube") else None)
        else:
            e["extra"].update(trailer="", trailer_name="", trailer_source=None)
        if "trailer" not in locked:
            for k in ("trailer", "trailer_name", "trailer_source"):
                e["extra"].pop(k, None)
    if isinstance(body.values.get("trailer_links"), list):
        from . import trailer_sources
        links = []
        for x in body.values["trailer_links"][:10]:
            k = trailer_sources.youtube_id(str((x or {}).get("key") if isinstance(x, dict) else x))
            if k and all(l["key"] != k for l in links):
                links.append({"key": k, "name": str((x.get("name") if isinstance(x, dict) else "") or "")[:200]})
        if links:
            e["extra"]["trailer_links"] = links
        else:
            e["extra"].pop("trailer_links", None)
    outnow.save_edit(kind, tmdb_id, e)
    return get_metadata(kind, tmdb_id)


@admin.get("/{kind}/{tmdb_id}/artwork")
def artwork_choices(kind: str, tmdb_id: int, type: str) -> dict:
    if type not in outnow.ART:
        raise HTTPException(400, "This title has no such artwork")
    row = _pseudo(kind, tmdb_id)
    choices, report = [], []
    current = row.get(type)
    if current:
        choices.append({"ref": current, "url": images.url(current), "source": "Current"})
    from . import artwork
    seen = {current}
    found, report = artwork.choices(row, type)
    for c in found:
        if c["ref"] not in seen:
            seen.add(c["ref"])
            choices.append({**c, "url": images.url(c["ref"])})
    return {"type": type, "choices": choices, "sources": report}


def _set_art(kind: str, tmdb_id: int, type: str, ref: str) -> dict:
    if type not in outnow.ART:
        raise HTTPException(400, "This title has no such artwork")
    e = outnow.edit_of(kind, tmdb_id)
    e["art"][type] = ref
    e["locked"] = sorted(set(e["locked"]) | {type})
    outnow.save_edit(kind, tmdb_id, e)
    return {"ok": True, "url": images.url(ref)}


@admin.post("/{kind}/{tmdb_id}/artwork")
def set_artwork(kind: str, tmdb_id: int, body: api_editor.ArtBody) -> dict:
    _row(kind, tmdb_id)
    if body.ref:
        if not body.ref.startswith(("tmdb:/", "local:", "web:")):
            raise HTTPException(400, "Unknown image")
        return _set_art(kind, tmdb_id, body.type, body.ref)
    if body.url:
        if not body.url.startswith(("http://", "https://")):
            raise HTTPException(400, "Paste a link that starts with http:// or https://")
        try:
            data, _ctype = safefetch.get(body.url, allow_private=True, limit=25_000_000, timeout=30)
        except safefetch.Blocked as exc:
            raise HTTPException(400, f"That link can't be fetched: {exc}") from exc
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise HTTPException(400, f"Couldn't download that image: {exc}") from exc
        return _set_art(kind, tmdb_id, body.type, api_editor._store_image(data))
    raise HTTPException(400, "Choose an image")


@admin.post("/{kind}/{tmdb_id}/artwork/upload")
async def upload_artwork(kind: str, tmdb_id: int, type: str, request: Request) -> dict:
    _row(kind, tmdb_id)
    data = await request.body()
    if not data:
        raise HTTPException(400, "No file received")
    return _set_art(kind, tmdb_id, type, api_editor._store_image(data))


@admin.get("/{kind}/{tmdb_id}/trailers")
def trailer_choices(kind: str, tmdb_id: int) -> dict:
    """Apple's and KinoCheck's trailers and TMDB's YouTube ones, as for a library title (there is no
    local trailer file — there is no file at all)."""
    row = _pseudo(kind, tmdb_id)
    e = outnow.edit_of(kind, tmdb_id)
    current = e["extra"].get("trailer")
    choices, note = [], None
    tmdb = TMDB()
    if not tmdb.enabled:
        note = "Add a TMDB API key in Settings › Metadata › TMDB and language to see trailers."
    else:
        try:
            choices = tmdb.videos(kind, row["tmdb_id"])[:api_editor.TRAILER_CHOICES]
        except TMDBError as exc:
            note = f"TMDB didn't answer: {exc}"
    from . import kinocheck, trailer_sources
    try:
        apple = trailer_sources.apple_choices(row, wait=True)
    except trailer_sources.Later:
        apple = []
    try:
        kc = kinocheck.choices(row)
    except kinocheck.Later:
        kc = []
    links = [{"key": l["key"], "name": l.get("name") or "Your YouTube link", "type": "Trailer", "source": "link"}
             for l in e["extra"].get("trailer_links") or []]
    own, keys = [], set()
    for c in links + apple + kc:
        if c["key"] not in keys:
            own.append(c)
            keys.add(c["key"])
    choices = own + [{**c, "source": "youtube"} for c in choices if c["key"] not in keys]
    if own and note:
        note = None
    if current and all(c["key"] != current for c in choices):
        choices = [{"key": current, "name": e["extra"].get("trailer_name") or "Current trailer", "type": "Trailer"}] + choices
    if not choices and not note:
        note = "No trailer found on Apple TV, KinoCheck or TMDB."
    return {"current": current, "locked": "trailer" in e["locked"], "choices": choices, "note": note}


@admin.post("/{kind}/{tmdb_id}/trailer-link")
def trailer_link(kind: str, tmdb_id: int, body: dict) -> dict:
    _row(kind, tmdb_id)
    from . import trailer_sources
    key = trailer_sources.youtube_id(str(body.get("url") or ""))
    if not key:
        raise HTTPException(400, "That isn't a YouTube video link. Paste a link like https://www.youtube.com/watch?v=… or https://youtu.be/…")
    check = trailer_sources.youtube_check(key)
    if not check["ok"]:
        raise HTTPException(400, check["error"])
    return {"key": key, "name": check["name"] or "Your YouTube link", "type": "Trailer", "source": "link",
            "unavailable": key in trailer_sources.unavailable()}


@admin.post("/{kind}/{tmdb_id}/refresh-metadata")
def refresh_metadata(kind: str, tmdb_id: int) -> dict:
    """Fetch the title again from TMDB. Edited (locked) fields stay as they are, as for a library title."""
    r = _row(kind, tmdb_id)
    if not TMDB().enabled:
        raise HTTPException(400, "Add a TMDB API key in Settings › Metadata › TMDB and language first")
    e = outnow.edit_of(kind, tmdb_id)
    if not outnow.refresh_row(kind, tmdb_id):
        raise HTTPException(400, "TMDB didn't answer. Try again in a moment.")
    if e.get("match"):
        m = e["match"]
        outnow._details.pop((m.get("kind") or kind, m["tmdb_id"]), None)
        _apply_match(kind, tmdb_id, m["tmdb_id"])
    outnow._live(kind, tmdb_id)
    return {"ok": True, "title": outnow.effective(outnow.detail_row(kind, tmdb_id, any_age=True) or r,
                                                   outnow.edit_of(kind, tmdb_id))["title"]}


@admin.get("/{kind}/{tmdb_id}/match")
def match_search(kind: str, tmdb_id: int, query: str, year: int | None = None) -> list:
    _row(kind, tmdb_id)
    tmdb = TMDB()
    if not tmdb.enabled:
        raise HTTPException(400, "Add a TMDB API key in Settings first")
    try:
        results = tmdb.search(kind, query, year)
    except TMDBError as exc:
        raise HTTPException(400, str(exc))
    return [{**r, "poster": images.url(r["poster"])} for r in results]


def _apply_match(kind: str, tmdb_id: int, target: int) -> None:
    tmdb = TMDB()
    try:
        d = tmdb.movie(target) if kind == "movie" else tmdb.show(target)
    except TMDBError as exc:
        raise HTTPException(400, f"Could not apply that match: {exc}")
    e = outnow.edit_of(kind, tmdb_id)
    e["match"] = None if target == tmdb_id else {
        "kind": kind, "tmdb_id": target,
        "data": {k: d.get(k) for k in ("title", "original_title", "year", "overview", "genres", "rating",
                                       "poster", "backdrop")}}
    outnow.save_edit(kind, tmdb_id, e)


@admin.post("/{kind}/{tmdb_id}/match")
def apply_match(kind: str, tmdb_id: int, body: dict) -> dict:
    """Fix match: this tile is really another TMDB title. What it shows, its trailer and its arrival
    check follow the chosen one; matching it back to its own number clears the fix."""
    _row(kind, tmdb_id)
    target = body.get("tmdb_id")
    if not isinstance(target, int) or target <= 0:
        raise HTTPException(400, "Choose a title")
    _apply_match(kind, tmdb_id, target)
    return {"ok": True}
