"""Themed sections on Home (1.33.0): what goes in, when they show, who sees what, and how they are drawn.

A wide band with its own background — Christmas, Halloween, Easter, Valentine's, New Year or one of your
own — filled by hand, by the server's rules, or by both. Runs a server of its own (tests/shelf.py).
"""
import asyncio
import datetime
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shelf                                                                  # noqa: E402

fails = []


def check(name, ok, more=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({more})' if more != '' and not ok else ''}")
    if not ok:
        fails.append(name)


srv = shelf.Server()
admin, guest = srv.admin, srv.guest
ALL = [1, 2, 3, 4]
ids = {t: i for i, t in srv.sql("SELECT id, title FROM items WHERE kind IN ('movie','show')")}


def found(who=admin, libs=ALL, **t):
    got = who("POST", "/api/home/themed", {"themed": {"theme": "custom", "auto": True, **t}, "libs": libs, "id": "c-t"})
    return [i["title"] for i in got.get("items", [])] if isinstance(got, dict) else []


def section(theme, sid=None, title="Holiday Wonderland", libs=ALL, **t):
    return {"id": sid or f"c-{theme}", "title": title, "libs": libs, "rule": "themed", "themed": {"theme": theme, "auto": True, "when": "always", "text": "Words.", **t}}


def put(*sections, who=admin, first=True):
    who("PUT", "/api/me/prefs", {"home_sections": json.dumps({"custom": list(sections)}), "home_row_order": json.dumps([*(s["id"] for s in sections), "recent-1", "recent-2", "recent-3"] if first else [])})


def rows(who=admin):
    return {r["id"]: r for r in (who("GET", "/api/home") or {}).get("rows", [])}


try:
    print("1. what it finds by itself")
    got = found(theme="christmas")
    check("Christmas: the Christmas films", set(got) == {"Home Alone", "Elf", "Die Hard", "It's a Wonderful Life", "The Santa Clause"}, got)
    got = found(theme="halloween")
    check("Halloween: horror, and the ones about the night itself", {"Halloween", "Hocus Pocus", "The Thing", "The Lost Boys"} <= set(got), got)
    check("and no Christmas comedy or war film", not {"Home Alone", "Saving Private Ryan", "Notting Hill"} & set(got), got)
    check("the ones about it come before the ones that only lean that way", got.index("Predator") > max(got.index("Halloween"), got.index("Hocus Pocus")), got)
    check("Easter: Hop", "Hop" in found(theme="easter"))
    got = found(theme="valentine")
    check("Valentine's: a love story and not Dracula", "Notting Hill" in got and "Bram Stoker's Dracula" not in got, got)
    check("a theme can be narrowed by words", set(found(theme="christmas", look="Christmas comedies")) == {"Home Alone", "Elf", "The Santa Clause"}, found(theme="christmas", look="Christmas comedies"))
    check("“Halloween movies” typed into a section of your own is Halloween", set(found(look="Halloween movies")) == set(found(theme="halloween")))
    check("your own: boxing", set(found(look="boxing")) == {"Rocky", "Rocky II", "Raging Bull"})
    check("your own: World War II", found(look="World War II films") == ["Saving Private Ryan"], found(look="World War II films"))
    check("your own: a person", set(found(look="films with Tom Hanks")) == {"Saving Private Ryan", "Forrest Gump"})
    check("nothing said, nothing found", found(look="") == [])

    print("2. by hand, and both together")
    check("only the chosen, in the order chosen", found(auto=False, pick=[ids["Rocky"], ids["Elf"], ids["Hop"]]) == ["Rocky", "Elf", "Hop"])
    got = found(theme="christmas", pick=[ids["Rocky"]], drop=[ids["Die Hard"]])
    check("found, with one added in front and one taken out", got[0] == "Rocky" and "Die Hard" not in got and "Elf" in got, got)
    check("a title that no longer exists is passed over", found(auto=False, pick=[999999, ids["Elf"]]) == ["Elf"])
    check("only from the libraries ticked", "The Santa Clause" not in found(theme="christmas", libs=[1]))

    print("3. on Home")
    put(section("christmas"))
    r = rows().get("c-christmas", {})
    check("the band is on Home, first", list(rows())[:1] == ["c-christmas"] and r.get("style") == "themed", list(rows())[:3])
    check("with its title, theme and words", r.get("title") == "Holiday Wonderland" and r.get("themed", {}).get("theme") == "christmas" and r["themed"]["text"] == "Words.")
    put(section("custom", look="", pick=list(ids.values()), auto=False))
    r = rows().get("c-custom", {})
    check("never more than twelve on Home", len(r.get("items", [])) == 12, len(r.get("items", [])))
    check("and it says how many there are", r.get("count") == len(ids), r.get("count"))
    whole = admin("GET", "/api/home/collection/c-custom")
    check("Explore All has every one", len(whole.get("items", [])) == len(ids))
    put(section("christmas"))
    kids = rows(guest).get("c-christmas", {})
    check("a viewer sees the owner's section, without the library he hasn't got",
          len(kids.get("items", [])) == 4 and "The Santa Clause" not in [i["title"] for i in kids["items"]], [i["title"] for i in kids.get("items", [])])
    check("nor under Explore All", len(guest("GET", "/api/home/collection/c-christmas").get("items", [])) == 4)
    check("nor in the editor's preview", "The Santa Clause" not in found(guest, theme="christmas"))
    guest("PUT", "/api/me/prefs", {"home_sections": json.dumps({"custom": [section("halloween")]})})
    check("a viewer cannot put one on Home", "c-halloween" not in rows() and "c-halloween" not in rows(guest))
    admin("GET", "/api/home/collection/c-gone")
    check("an address of a deleted section is a 404", admin.status == 404)
    put(section("custom", look="qxzvw"))
    check("a section with nothing in it is not drawn empty", "c-custom" not in rows())
    put({"id": "c-old", "title": "Old", "libs": [1], "rule": "recent", "genre": ""}, first=False)
    check("a section made before 1.33.0 is as it was", rows().get("c-old", {}).get("style") != "themed" and len(rows().get("c-old", {}).get("items", [])) > 5)
    before = [i["title"] for i in (put(section("halloween")), rows()["c-halloween"]["items"])[1]]
    check("the order holds from one visit to the next", before == [i["title"] for i in rows()["c-halloween"]["items"]])

    print("4. its dates")
    today = datetime.date.today()
    md = lambda n: (today + datetime.timedelta(days=n)).strftime("%m-%d")
    for name, a, b, on in (("between two dates, today inside", -3, 3, True), ("before it starts", 4, 9, False), ("after it ended", -9, -4, False), ("its last day", -3, 0, True)):
        put(section("christmas", when="dates", **{"from": md(a), "to": md(b)}))
        check(name, ("c-christmas" in rows()) is on)
    put(section("christmas", when="dates", **{"from": md(4), "to": md(9)}))
    check("Explore All still opens when it is not on Home", len(admin("GET", "/api/home/collection/c-christmas").get("items", [])) == 5)
    listed = {x["id"]: x for x in (admin("GET", "/api/home/sections") or {}).get("sections", [])}
    check("and Settings lists it with its dates", listed.get("c-christmas", {}).get("dates", {}).get("now") is False, listed.get("c-christmas"))
    sys.path.insert(0, str(shelf.ROOT / "server"))
    from lenta import themes
    D = datetime.date
    check("Orthodox Easter, five years of it", [themes.easter(y) for y in range(2024, 2029)] == [D(2024, 5, 5), D(2025, 4, 20), D(2026, 4, 12), D(2027, 5, 2), D(2028, 4, 16)])
    on = lambda theme, *d: themes.showing(themes.clean({"theme": theme, "when": "season"}), D(*d))
    check("Christmas shows on 26 December and not in July", on("christmas", 2026, 12, 26) and not on("christmas", 2026, 7, 1))
    check("Halloween in October, not in December", on("halloween", 2026, 10, 25) and not on("halloween", 2026, 12, 1))
    check("New Year on both sides of midnight", on("newyear", 2026, 12, 31) and on("newyear", 2027, 1, 1) and not on("newyear", 2027, 2, 1))
    check("Easter moves with the year", on("easter", 2027, 5, 2) and not on("easter", 2026, 5, 2))

    print("5. what it is sent, and a background of your own")
    c = themes.clean({"theme": "nope", "text": "x" * 999, "pick": ["1", 2, "a", None, 2], "art": "../../etc/passwd", "when": "dates", "from": "13-45", "to": "x"})
    check("an unknown theme, bad dates and a path are not kept", c["theme"] == "custom" and c["art"] == "" and not c["from"], c)
    check("the words are cut to length", len(c["text"]) <= 300)
    from PIL import Image
    buf = io.BytesIO()
    im = Image.new("RGB", (900, 900), "navy")
    im.paste("yellow", (300, 300, 600, 600))
    im.save(buf, "PNG")
    r = admin("POST", "/api/admin/home/theme-art", buf.getvalue(), "image/png")
    art = r.get("art", "") if isinstance(r, dict) else ""
    check("a picture may be uploaded", bool(re.fullmatch(r"[0-9a-f]{20}\.jpg", art)), r)
    pic = admin("GET", f"/api/img/local/{art}")
    with Image.open(io.BytesIO(pic)) as got:
        check("it is made as wide as the band, and nothing is cut off it", got.size == (1920, 1920), got.size)
        steps = [got.getpixel((x, 960))[0] for x in range(600, 681)]               # across the edge of the square
        check("and it stays sharp (1.39.0): an edge is an edge", sum(30 < v < 225 for v in steps) <= 6, steps)
    banner = Image.new("RGB", (1200, 338), "#02030a")                              # as Vlad's was: small, wide, its subject on the left
    for i in range(12):
        banner.paste("white" if i % 2 else "black", (120 + i * 16, 40 + i * 8, 300, 300))
    buf2 = io.BytesIO()
    banner.save(buf2, "JPEG")
    r2 = admin("POST", "/api/admin/home/theme-art", buf2.getvalue(), "image/jpeg")
    with Image.open(io.BytesIO(admin("GET", f"/api/img/local/{r2['art']}"))) as got:
        check("a small banner is made larger and keeps its shape", got.size == (1920, 541), got.size)
    check("LENTA knows which part of it to keep in view", re.fullmatch(r"\d+ \d+", r2.get("art_at", "")) and int(r2["art_at"].split()[0]) < 30, r2)
    check("and that is kept with the section", themes.clean({"art": r2["art"], "art_at": r2.get("art_at")}).get("art_at") == r2.get("art_at") and themes.clean({"art_at": "1;x"}).get("art_at") == "")
    admin("POST", "/api/admin/home/theme-art", b"not a picture", "image/png")
    check("something that is not a picture is refused", admin.status == 400, admin.status)
    guest("POST", "/api/admin/home/theme-art", buf.getvalue(), "image/png")
    check("and a viewer may not upload", guest.status == 403, guest.status)

    print("6. drawn: desktop, phone and the three television clients")
    put(section("christmas"), section("halloween", title="Fright Night"), section("custom", title="In the Ring", look="boxing", art=art))
    from playwright.async_api import async_playwright

    async def draw():
        async with async_playwright() as p:
            b = await p.chromium.launch()

            async def open_(path, w=1920, h=1080, wait=1600):
                cx = await b.new_context(viewport={"width": w, "height": h})
                await cx.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
                pg = await cx.new_page()
                pg.errs = []
                pg.on("pageerror", lambda e: pg.errs.append(str(e)))
                await pg.goto(srv.base + path)
                await pg.wait_for_timeout(wait)
                return pg
            BOX = """(s) => { const r = document.querySelector(s).getBoundingClientRect(); return {x: r.left, r: r.right, y: r.top, b: r.bottom, w: r.width, h: r.height}; }"""
            for name, path, w, h in (("desktop", "/#/", 1920, 1080), ("2023+ television", "/?tv=1#/", 1920, 1080), ("2019–22 television", "/?tv=1&legacy=2#/", 1920, 1080),
                                     ("2017–18 television", "/?tv=1&legacy=1#/", 1920, 1080), ("2017 television without grid", "/?tv=1&legacy=1#/", 1920, 1080)):
                pg = await open_(path, w, h)
                if "without grid" in name:
                    await pg.evaluate("document.documentElement.classList.add('no-grid', 'no-vars', 'no-flexgap')")
                    await pg.wait_for_timeout(300)
                await pg.evaluate("document.querySelector('.th-christmas').scrollIntoView({block: 'center'})")
                await pg.wait_for_timeout(700)
                band, page, say, tr = [await pg.evaluate(BOX, s) for s in (".th-christmas", "#view", ".th-christmas .th-say", ".th-christmas .track")]
                check(f"{name}: edge to edge", abs(band["x"] - page["x"]) <= 1 and abs(band["r"] - page["r"]) <= 1, (band, page))
                check(f"{name}: words left, films right, side by side", say["r"] <= tr["x"] + 2 and 480 < say["w"] < 640 and tr["w"] > 1200, (say, tr))
                check(f"{name}: the background is there", await pg.evaluate("(i => i.complete && i.naturalWidth > 1000)(document.querySelector('.th-christmas .th-art'))"))
                check(f"{name}: no error", not pg.errs, pg.errs[:2])
                if "tv=1" in path:
                    await pg.evaluate("document.querySelector('.th-christmas .track a').focus()")
                    await pg.keyboard.press("ArrowLeft")
                    await pg.wait_for_timeout(300)
                    check(f"{name}: ◀ from the first film reaches Explore All", await pg.evaluate("document.activeElement.classList.contains('th-all')"))
                    await pg.keyboard.press("ArrowRight")
                    await pg.wait_for_timeout(300)
                    check(f"{name}: and ▶ goes back to the films", await pg.evaluate("!!document.activeElement.closest('.th-christmas .track')"))
                await pg.context.close()
            pg = await open_("/#/", 412, 900)
            say, tr = [await pg.evaluate(BOX, s) for s in (".th-christmas .th-say", ".th-christmas .track")]
            check("phone: the films stand under the words", tr["y"] >= say["b"] - 2, (say, tr))
            check("phone: nothing wider than the screen", await pg.evaluate("document.documentElement.scrollWidth") <= 412)
            await pg.context.close()

            pg = await open_("/#/")
            src = await pg.evaluate("[...document.querySelectorAll('.themed')].map(s => s.querySelector('.th-art').getAttribute('src'))")
            check("each its own background, the uploaded one included", src == ["/img/themes/christmas.jpg", "/img/themes/halloween.jpg", f"/api/img/local/{art}"], src)
            await pg.locator(".th-christmas .th-all").click()
            await pg.wait_for_timeout(900)
            check("Explore All opens the whole collection", pg.url.endswith("#/collection/c-christmas") and await pg.locator(".th-page .card").count() == 5)

            off = []
            for theme in await pg.evaluate("import('/js/app.js').then(m => m.THEMES.map(t => t.id || t[0]))"):
                await pg.evaluate("(t) => import('/js/app.js').then(m => m.applyTheme(t))", theme)
                await pg.wait_for_timeout(250)
                head, page = await pg.evaluate(BOX, ".th-head"), await pg.evaluate(BOX, "#view")
                if abs(head["x"] - page["x"]) > 1 or abs(head["r"] - page["r"]) > 1:
                    off.append((theme, head, page))
            check("its header reaches both edges in every theme", not off, off[:2])

            print("7. the editor")
            await pg.goto(srv.base + "/#/settings/home")
            await pg.wait_for_selector("#p-sections-themed")
            await pg.wait_for_timeout(1200)
            await pg.locator("#p-sections-themed").click()
            await pg.wait_for_timeout(900)

            async def save():
                await pg.wait_for_timeout(600)                        # Apply is enough since 1.38.2: there is nothing left to save
                check("Apply has saved it: Save on the page behind has nothing to do", await pg.evaluate("document.querySelector('#lay-save').disabled"))
                await pg.wait_for_timeout(1200)
            films = lambda: pg.evaluate("[...document.querySelectorAll('.th-film span')].map(s => s.textContent)")
            check("it opens on Christmas, already filled", "Elf" in await films() and await pg.input_value("#th-title") == "Holiday Wonderland")
            await pg.locator(".th-theme", has_text="Halloween").click()
            await pg.wait_for_timeout(700)
            check("another theme changes the films and the words", "The Thing" in await films() and await pg.input_value("#th-title") == "Fright Night", await pg.input_value("#th-title"))
            await pg.fill("#th-title", "Scary Saturday")
            await pg.locator(".th-theme", has_text="Easter").click()
            await pg.locator(".th-theme", has_text="Halloween").click()
            await pg.wait_for_timeout(700)
            check("a title of your own stays when the theme changes", await pg.input_value("#th-title") == "Scary Saturday")
            await pg.locator(".th-film", has_text="The Thing").locator("[data-out]").click()
            await pg.wait_for_timeout(500)
            check("× takes one out", "The Thing" not in await films())
            await pg.get_by_text("Add titles", exact=True).click()
            await pg.wait_for_timeout(800)
            shelves = await pg.evaluate("[...document.querySelectorAll('.pk-lib b')].map(b => b.textContent)")
            check("“Add titles” opens the libraries", {"Movies", "Boxing", "Shows", "Private"} <= set(shelves), shelves)
            await pg.locator(".pk-lib", has_text="Movies").first.click()
            await pg.wait_for_timeout(800)
            wall = await pg.evaluate("[...document.querySelectorAll('.pk-film')].map(f => [f.title, f.classList.contains('in')])")
            check("one of them shows all its titles as posters", len(wall) == len([f for f in shelf.FILMS if f[0] == "1"]), len(wall))
            check("with those already in the section ticked", ["Halloween (1978)", True] in wall and ["Paddington (2014)", False] in wall)
            await pg.fill("#pk-q", "paddingtn")
            await pg.wait_for_timeout(800)
            check("it can be searched, misspelled and all", await pg.locator(".pk-film").count() == 1)
            await pg.locator(".pk-film").first.click()
            await pg.wait_for_timeout(500)
            await pg.locator("#pk-back").click()
            await pg.locator(".pk-lib", has_text="Boxing").click()
            await pg.wait_for_timeout(700)
            check("each library has only its own", await pg.locator(".pk-film").count() == 3)
            await pg.locator(".pk-film", has_text="Rocky II").click()
            await pg.wait_for_timeout(400)
            await pg.locator(".pk-film", has_text="Raging Bull").click()
            await pg.wait_for_timeout(400)
            await pg.locator(".pk-film", has_text="Raging Bull").click()
            await pg.wait_for_timeout(400)
            await pg.locator(".picker [data-close]").click()
            await pg.wait_for_timeout(500)
            check("in the order they were pressed; pressed twice is out", (await films())[:2] == ["Paddington", "Rocky II"] and "Raging Bull" not in await films(), await films())
            check("closing it leaves the editor open", await pg.locator("#th-form").count() == 1)

            async def drag(a, b):
                f = pg.locator(".th-film")
                p, q = await f.nth(a).bounding_box(), await f.nth(b).bounding_box()
                await pg.mouse.move(p["x"] + 30, p["y"] + 30)
                await pg.mouse.down()
                await pg.mouse.move(q["x"] + q["width"] / 2, q["y"] + q["height"] / 2, steps=10)
                await pg.wait_for_timeout(250)
                await pg.mouse.up()
                await pg.wait_for_timeout(700)
            was = await films()
            await drag(len(was) - 1, 1)
            want = [was[0], was[-1], *was[1:-1]]
            check("the last one dragged to second place", await films() == want, await films())
            check("and letting go did not pick it up again", await pg.locator(".th-film.lifted").count() == 0)
            await drag(1, len(was) - 1)
            check("and back", await films() == was, await films())
            await pg.locator(".th-grab").nth(3).focus()
            await pg.keyboard.press("Enter")
            await pg.wait_for_timeout(200)
            check("without a mouse: OK takes one", "Now choose where" in await pg.inner_text("#th-preview"))
            await pg.locator(".th-grab").nth(0).focus()
            await pg.keyboard.press("Enter")
            await pg.wait_for_timeout(600)
            moved = [was[3], *was[:3], *was[4:]]
            check("and OK on another puts it there", await films() == moved, await films())
            await pg.get_by_text("Back to LENTA's order").click()
            await pg.wait_for_timeout(500)
            check("“Back to LENTA's order” undoes it", await films() == was, await films())
            await drag(1, 0)
            await drag(3, 1)
            mineorder = await films()
            check("two more moves", mineorder == ["Rocky II", was[3], "Paddington", was[2], *was[4:]], mineorder)
            check("the added one is among them", "Paddington" in await films())
            await pg.select_option("#th-when", "always")
            await pg.locator("#th-form button.primary").click()
            await pg.wait_for_timeout(300)
            await save()
            home = rows()
            mine = next((r for r in home.values() if r["title"] == "Scary Saturday"), None)
            check("saved, and on Home", bool(mine) and [i["title"] for i in mine["items"]] == mineorder and "The Thing" not in [i["title"] for i in mine["items"]], list(home))
            check("the other sections are untouched", {"c-christmas", "c-halloween", "c-custom"} <= set(home))
            li = pg.locator(".sec-item", has_text="Scary Saturday")
            check("the list says what it is", "Halloween · found for you, 2 chosen · All year" in await li.inner_text(), await li.inner_text())
            await li.locator("[data-edit]").click()
            await pg.wait_for_timeout(700)
            whole = [i["title"] for i in admin("GET", f"/api/home/collection/{mine['id']}")["items"]]
            check("Explore All keeps that order", whole[:len(mineorder)] == mineorder, whole)
            check("it opens again as it was left", await films() == mineorder and await pg.input_value("#th-when") == "always")
            await pg.locator("#th-del").click()
            await pg.wait_for_timeout(300)
            await save()
            check("and is deleted", "Scary Saturday" not in [r["title"] for r in rows().values()])
            for name, q in (("2023+ television", "?tv=1"), ("2017–18 television", "?tv=1&legacy=1")):
                tv = await open_(f"/{q}#/settings/home", wait=2200)
                at = lambda: tv.evaluate("(a => a.className + ' ' + (a.value || ''))(document.activeElement)")

                async def keys(*names):
                    for k in names:
                        await tv.keyboard.press(k)
                        await tv.wait_for_timeout(500)
                await tv.evaluate("[...document.querySelectorAll('.sec-item')].find(l => /Fright/.test(l.textContent)).querySelector('[data-edit]').click()")
                await tv.wait_for_timeout(1000)
                await keys("ArrowRight", "ArrowRight", "Enter")
                check(f"{name}: the remote changes the theme", await tv.evaluate("document.querySelector('[name=th-theme]:checked').value") == "easter", await at())
                await keys("ArrowLeft", "Enter", "ArrowDown")
                check(f"{name}: ▼ reaches the films", "th-grab" in await at(), await at())
                for _ in range(3):
                    if "th-add-btn" not in await at():
                        await keys("ArrowDown")
                check(f"{name}: and then “Add titles”", "th-add-btn" in await at(), await at())
                await keys("Enter")
                check(f"{name}: OK opens the libraries, with the ring on the first", "pk-lib" in await at(), await at())
                await keys("Enter")
                await tv.wait_for_timeout(500)
                check(f"{name}: OK opens it, with the ring on the first poster", "pk-film" in await at(), await at())
                was_in = "in" in (await at()).split()
                await keys("Enter")
                check(f"{name}: OK puts it in or takes it out", ("in" in (await at()).split()) is not was_in, await at())
                check(f"{name}: no error", not tv.errs, tv.errs[:2])
                await tv.context.close()

            # a finger: a quick swipe scrolls the dialog, a held one moves the film
            cx = await b.new_context(viewport={"width": 412, "height": 900}, has_touch=True, is_mobile=True)
            await cx.request.post(srv.base + "/api/auth/login", data={"username": "admin", "password": shelf.PASSWORD})
            ph = await cx.new_page()
            await ph.goto(srv.base + "/#/settings/home")
            await ph.wait_for_timeout(1800)
            await ph.evaluate("[...document.querySelectorAll('.sec-item')].find(l => /Fright/.test(l.textContent)).querySelector('[data-edit]').click()")
            await ph.wait_for_timeout(1200)
            touch = await cx.new_cdp_session(ph)
            pf = lambda: ph.evaluate("[...document.querySelectorAll('.th-film span')].map(s => s.textContent)")

            async def finger(a, b, hold):
                p, q = [await ph.locator(".th-film").nth(n).bounding_box() for n in (a, b)]
                x, y, X, Y = p["x"] + 30, p["y"] + 25, q["x"] + q["width"] / 2, q["y"] + q["height"] / 2
                await touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
                await ph.wait_for_timeout(hold)
                for n in range(1, 11):
                    await touch.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + (X - x) * n / 10, "y": y + (Y - y) * n / 10}]})
                    await ph.wait_for_timeout(16)
                await touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                await ph.wait_for_timeout(800)
            a0 = await pf()
            await finger(4, 1, 0)
            check("phone: a swipe over the films moves none", await pf() == a0)
            await ph.evaluate("document.querySelector('.modal').scrollTop = 0")
            await finger(4, 1, 450)
            check("phone: a finger held on one drags it", await pf() == [a0[0], a0[4], *a0[1:4], *a0[5:]], await pf())
            await cx.close()
            await pg.locator("#p-sections-new").click()
            await pg.wait_for_timeout(400)
            check("an ordinary new section still opens its own dialog", await pg.locator("#th-form").count() == 0 and await pg.locator(".modal").count() == 1)
            check("no error in any of it", not pg.errs, pg.errs[:2])
            await b.close()
    asyncio.run(draw())
except Exception as e:                                                        # an older tree stops here; that is a failure, not a crash
    import traceback
    traceback.print_exc(limit=2)
    check(f"the test ran to its end: {type(e).__name__}", False)
finally:
    srv.stop()

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAILED'}")
sys.exit(1 if fails else 0)
