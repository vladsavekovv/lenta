"""Search (1.33.0): what it understands, what it still does exactly as before, and the page.

Until 1.32.3 the search compared the letters typed with the letters of a title. "terminater", "nolan space",
"80s horror" and "умирай трудно" found nothing. The new one must find those — and must not lose one single
thing the old one found, or change one field Jarvis reads.

Runs a server of its own (tests/shelf.py). LENTA_ROOT=<tree> runs it against another version.
"""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shelf                                                                  # noqa: E402

fails = []


def check(name, ok, more=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({more})' if more and not ok else ''}")
    if not ok:
        fails.append(name)


srv = shelf.Server()
admin, guest = srv.admin, srv.guest
from urllib.parse import quote                                                # noqa: E402


def ask(q, who=admin, **more):
    got = who("GET", f"/api/search?q={quote(q)}" + "".join(f"&{k}={quote(str(v))}" for k, v in more.items()))
    return got if isinstance(got, dict) else {}


def names(q, who=admin, **more):
    return [t["title"] for t in ask(q, who, **more).get("titles", [])]


try:
    print("1. it understands what was meant")
    for q, first in [("terminater", "Terminator"), ("jhon wick", "John Wick"), ("knight dark", "The Dark Knight"), ("judgment terminator", "Terminator 2"),
                     ("nolan space", "Interstellar"), ("hanks war", "Saving Private Ryan"), ("rocky 2", "Rocky II"), ("умирай трудно", "Die Hard"),
                     ("хищник", "Predator"), ("dracula", "Bram Stoker's Dracula")]:
        got = names(q)
        check(f"“{q}” → {first}", bool(got) and got[0].startswith(first) or (q == "terminater" and got and "Terminator" in got[0]), got[:3])
    got = names("80s horror")
    check("“80s horror” is horror from the eighties and nothing else", set(got) == {"The Thing", "The Lost Boys"}, got)
    check("“nolan” brings his films", set(names("nolan")) >= {"Interstellar", "The Dark Knight"})
    check("a word only in the description finds the film", names("marmalade") == ["Paddington"])
    r = ask("terminater")
    check("and it says what it searched for instead", r.get("corrected") == "terminator", r.get("corrected"))
    check("a right spelling is not corrected", ask("terminator").get("corrected") is None)
    r = ask("nolan")
    check("a title that doesn't carry the word says why it is there",
          any((t.get("match") or {}).get("text") == "Christopher Nolan" for t in r.get("titles", [])))
    check("the director is offered as a person", any(p["name"] == "Christopher Nolan" and p.get("role") == "Director" for p in r.get("people", [])))
    check("a film named exactly is the top result, with its play button",
          (ask("interstellar").get("top") or {}).get("title") == "Interstellar" and bool((ask("interstellar").get("top") or {}).get("play")))
    check("and so is one with a letter missing", (ask("interstelar").get("top") or {}).get("title") == "Interstellar")
    check("nonsense finds nothing rather than something", names("qxzzvkw") == [])

    print("2. nothing the old search found is lost")
    rows = srv.sql("SELECT id, title, original_title FROM items WHERE kind IN ('movie','show')")
    lost = []
    probes = ["terminator", "ter", "ar", "the", "ell", "rock", "II", "big bang", "o", "wick", "'s", "2:", "ll", "privat", "lost", "HALLO"]
    probes += [t[1][i:i + 4] for t in rows for i in range(0, max(1, len(t[1]) - 3), 3)]
    for q in probes:
        said = q.strip()
        if len(said) < 2:
            continue
        old = {i for i, t, o in rows if said.lower() in t.lower() or said.lower() in (o or "").lower()}
        new = {t["id"] for t in ask(q, limit=300).get("titles", [])}
        if not old <= new:
            lost.append((q, len(old - new)))
    check(f"every part of every title still finds it ({len(probes)} searches)", not lost, lost[:5])
    check("an episode by its name", [e["title"] for e in ask("luminous").get("episodes", [])] == ["The Luminous Fish Effect"])
    check("an actor by part of a name", any(p["name"] == "Arnold Schwarzenegger" for p in ask("schwarz").get("people", [])))

    print("3. Jarvis: the same address, the same fields")
    key = admin("POST", "/api/admin/assistant-keys", {"name": "Jarvis", "scopes": ["watch", "titles"]}).get("key")
    import json
    import urllib.request

    def jarvis(path):
        try:
            with urllib.request.urlopen(urllib.request.Request(srv.base + path, headers={"Authorization": f"Bearer {key}"}), timeout=20) as x:
                return x.status, json.loads(x.read())
        except urllib.error.HTTPError as e:
            return e.code, {}
    code, r = jarvis("/api/search?q=terminator")
    check("a titles key may still search", code == 200)
    check("the five fields are there", all(k in r for k in ("query", "titles", "episodes", "tracks", "people")))
    card = r["titles"][0]
    check("a title carries everything it did", all(k in card for k in ("id", "kind", "title", "year", "rating", "genres", "overview", "poster", "backdrop",
                                                                       "library_id")), sorted(card))
    check("a person carries name, profile and count", all(k in p for p in jarvis("/api/search?q=arnold")[1]["people"] for k in ("name", "profile", "count")))
    code, r = jarvis("/api/find?q=terminator%202&kind=film")
    check("/api/find answers as before", code == 200 and r.get("item_id"), r)
    code, r = jarvis("/api/capabilities")
    check("and he is told the search is new", r.get("features", {}).get("browse") == 2, r.get("features", {}).get("browse"))
    check("he cannot reach the theme editor", jarvis("/api/home/collection/c-x")[0] == 403)

    print("4. permissions, and staying up to date")
    check("a film in a library the viewer hasn't got is not found", "The Santa Clause" in names("santa") and "The Santa Clause" not in names("santa", guest))
    check("while the ones he has are", len(names("terminator", guest)) == 2)
    check("nor through its actor", names("tim allen", guest) == [] and not ask("tim allen", guest).get("people"))
    check("nor counted among the genres before typing",
          sum(g["count"] for g in (guest("GET", "/api/search/start") or {}).get("genres", []) if g["name"] == "Comedy")
          == sum(g["count"] for g in (admin("GET", "/api/search/start") or {}).get("genres", []) if g["name"] == "Comedy") - 1
          and admin.status == 200)
    now = time.time()
    srv.sql("INSERT INTO items(library_id, kind, key, title, original_title, year, genres, extra, sort_title, added_at, updated_at, matched) "
            "VALUES(1,'movie','movie:new:2026','Zanzibar Nights','Zanzibar Nights',2026,'[\"Drama\"]','{}','Zanzibar Nights',?,?,1)", (now, now))
    check("a film added a moment ago is found at once", names("zanzibar") == ["Zanzibar Nights"])
    srv.sql("UPDATE items SET title='Zebra Nights', original_title='Zebra Nights', updated_at=? WHERE key='movie:new:2026'", (time.time(),))
    check("renamed, by its new name", names("zebra") == ["Zebra Nights"] and names("zanzibar") == [])
    srv.sql("DELETE FROM items WHERE key='movie:new:2026'")
    check("deleted, not at all", names("zebra") == [])
    admin("GET", "/api/search?q=terminator&kind=banana")
    check("one library only, when asked", names("rocky", library=2) == ["Rocky", "Rocky II"] and names("rocky", library=1) == [], names("rocky", library=2))
    check("and not one the viewer hasn't got", names("santa", guest, library=4) == [])
    admin("GET", "/api/search?q=terminator&kind=banana")
    check("a kind that doesn't exist is refused", admin.status == 400)
    wick = srv.sql("SELECT id FROM items WHERE title='John Wick'")[0][0]
    srv.sql("INSERT INTO watch_state(user_id, item_id, position, duration, completed, updated_at) VALUES(1,?,0,6000,1,?)", (wick, time.time()))
    check("“not watched yet” leaves out what was", names("john wick") == ["John Wick"] and names("john wick", unwatched=1) == [])

    print("5. the page")
    from playwright.async_api import async_playwright

    async def page():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            c = await b.new_context(viewport={"width": 1500, "height": 950})
            await c.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
            pg = await c.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.goto(srv.base + "/#/search")
            await pg.wait_for_selector("#sq")
            await pg.wait_for_timeout(900)
            text = lambda: pg.evaluate("document.querySelector('#view').innerText")
            check("before typing it offers genres", await pg.locator(".s-genre, [href*='genre=']").count() > 3)
            await pg.keyboard.type("terminater", delay=25)
            await pg.wait_for_timeout(900)
            check("the box has the cursor on arrival, and keeps it while typing", await pg.evaluate("document.activeElement.id") == "sq"
                  and await pg.input_value("#sq") == "terminater")
            t = await text()
            check("the page says it searched for terminator", "terminator" in t.lower() and "showing results for" in t.lower())
            check("and shows both films, the first one large", await pg.locator(".s-top").count() == 1 and await pg.locator(".card").count() == 1)
            await pg.fill("#sq", "nolan")
            await pg.wait_for_timeout(900)
            check("the reason stands under a title", "Christopher Nolan" in await text())
            await pg.fill("#sq", "big")
            await pg.wait_for_timeout(700)
            await pg.fill("#sq", "comedy")
            await pg.wait_for_timeout(900)
            chip = pg.locator("button, a").filter(has_text="Shows").locator("visible=true").last
            await chip.click()
            await pg.wait_for_timeout(700)
            check("the Shows filter leaves the shows", await pg.locator(".card").count() == 1, await pg.locator(".card").count())
            check("and the address keeps it", "kind=show" in pg.url, pg.url)
            await pg.locator(".card a").first.click()
            await pg.wait_for_timeout(700)
            await pg.go_back()
            await pg.wait_for_timeout(900)
            check("coming back shows the same results", await pg.input_value("#sq") == "comedy" and await pg.locator(".card").count() == 1)
            await pg.goto(srv.base + "/#/search")
            await pg.wait_for_timeout(900)
            check("and it is offered again among the recent searches", "comedy" in (await text()).lower())
            check("no error on the page", not errs, errs[:2])
            await b.close()
    asyncio.run(page())
except Exception as e:                                                        # an older tree stops here; that is a failure, not a crash
    import traceback
    traceback.print_exc(limit=2)
    check(f"the test ran to its end: {type(e).__name__}", False)
finally:
    srv.stop()

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAILED'}")
sys.exit(1 if fails else 0)
