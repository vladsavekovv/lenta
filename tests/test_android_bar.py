"""The phone's status bar in the Android app: the page goes on behind it, like Netflix's own app.

Until app 1.3.0 the bar was a black strip above LENTA. Now the page with the phone look asks the app for
the room behind it (LentaApp.clearTop), the app says how high the bar is (--app-bar), and the page keeps
its own buttons clear of the clock.

  1. the app's instructions, run one by one: see-through only when a page asked, never in a full-screen
     film, and the keyboard still pushes the page up
  2. the page asks with the phone look, and only then
  3. its colour reaches the very top, and nothing to press or read lies under the clock
  4. an older app, and a browser, see no difference
"""
import os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(os.environ.get("LENTA_ROOT", "/home/claude/lenta"))
BASE = os.environ.get("LENTA_BASE", "http://127.0.0.1:8597")
os.environ.setdefault("LENTA_DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, str(ROOT / "android"))
import app_code                                                             # noqa: E402

fails = []


def check(name, ok):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(name)


# ---- 1. the instructions ---------------------------------------------------------------------------
class Thing:
    """a window, a view, the WebView: remembers the last thing it was told"""
    def __init__(self, **f): self.fields = {}; self.told = {}; self.js = []; self.__dict__.update(f)


class Insets:
    def __init__(self, l=0, t=0, r=0, b=0): self.l, self.t, self.r, self.b = l, t, r, b


app = app_code.classes()
main = next(c for c in app if c.name == app_code.MA)
methods = {m.name: m for m in main.methods}


def activity():
    a = Thing()
    a.decor, a.window, web = Thing(), Thing(), Thing()
    a.window.decor = a.decor
    a.fields = {app_code.F_WEB: web, app_code.F_FULL: 0, getattr(app_code, "F_CLEAR", "clear"): 0,
                getattr(app_code, "F_TINT", "tint"): 0xFF0A0A0C}
    return a


def call(me, owner, name, args):
    if owner == app_code.MA: return run(methods[name], args[0], *args[1:])
    if name == "getWindow": return me.window
    if name == "getDecorView": return me.decor
    if name == "valueOf": return str(args[0])
    if name == "concat": return args[0] + args[1]
    if name == "evaluateJavascript": me.js.append(args[1]); return None
    if name.startswith("getSystemWindowInset"): return getattr(me, name[len("getSystemWindowInset")].lower())
    if name == "consumeSystemWindowInsets": return Insets()
    if name.startswith("set") or name == "requestApplyInsets": me.told[name] = args[1:]; return None
    raise AssertionError(f"{owner}->{name} is new to this test: teach it")


def run(method, this, *params):
    code, reg, result, pc = method.code, {}, None, 0
    labels = {i[1]: n for n, i in enumerate(code) if i[0] == "label"}
    for n, v in enumerate((this, *params)):
        reg[f"v{method.regs - 1 - len(params) + n}"] = v
    for _ in range(5000):
        i = code[pc]; op = i[0]; pc += 1
        if op == "label": continue
        if op.startswith("const"): reg[i[1]] = i[2]
        elif op == "if-eqz": pc = labels[i[2]] if not reg[i[1]] else pc
        elif op == "if-nez": pc = labels[i[2]] if reg[i[1]] else pc
        elif op == "goto": pc = labels[i[1]]
        elif op.startswith("invoke-"):
            owner, rest = i[2].split("->", 1)
            args = [reg[r] for r in i[1]]
            result = call(args[0], owner, rest[:rest.index("(")], args)
        elif op.startswith("move-result"): reg[i[1]] = result
        elif op.startswith("iget"): reg[i[1]] = reg[i[2]].fields[i[3]]
        elif op.startswith("iput"): reg[i[2]].fields[i[3]] = reg[i[1]]
        elif op == "return-void": return None
        elif op.startswith("return"): return reg[i[1]]
        else: raise AssertionError(f"{op} is new to this test: teach it")
    raise AssertionError("does not finish")


print("1. the app: see-through only for a page that asked")
if "setClear" not in methods:
    check("the app can put the page behind the status bar", False)
else:
    BEHIND = 0x500                     # LAYOUT_STABLE | LAYOUT_FULLSCREEN
    a = activity(); box = Thing()
    run(methods["colors"], a, 0xFF000000)
    check("nobody asked: the bar has the theme's colour, as before", a.window.told["setStatusBarColor"] == [0xFF000000])
    given = Insets(t=90, b=40)
    check("and the app keeps its hands off the page's edges",
          run(methods["onApplyWindowInsets"], a, box, given) is given and box.told["setPadding"] == [0, 0, 0, 0])
    run(methods["setClear"], a, 1)
    check("asked: the page reaches behind the status bar", a.decor.told["setSystemUiVisibility"] == [BEHIND])
    check("the bar itself is see-through", a.window.told["setStatusBarColor"] == [0])
    check("and Android is asked how high it is", "requestApplyInsets" in a.decor.told)
    run(methods["colors"], a, 0xFF111111)
    check("a change of theme does not paint it again", a.window.told["setStatusBarColor"] == [0]
          and a.window.told["setNavigationBarColor"] == [0xFF111111])
    run(methods["onApplyWindowInsets"], a, box, Insets(t=90))
    js = a.fields[app_code.F_WEB].js[-1]
    check(f"the page is told the height ({js[-34:]})", "--app-bar" in js and "90/devicePixelRatio" in js)
    run(methods["onApplyWindowInsets"], a, box, Insets(t=90, b=800))
    check("the keyboard still pushes the page up", box.told["setPadding"] == [0, 0, 0, 800])
    a.fields[app_code.F_FULL] = 1; a.decor.told.clear()
    run(methods["setClear"], a, 1)
    given = Insets(t=90, b=40)
    check("a film in full screen is left alone", not a.decor.told
          and run(methods["onApplyWindowInsets"], a, box, given) is given and box.told["setPadding"] == [0, 0, 0, 0])
    a.fields[app_code.F_FULL] = 0
    run(methods["bars"], a)
    check("and when it ends the bar is see-through again", a.decor.told["setSystemUiVisibility"] == [BEHIND])
    run(methods["setClear"], a, 0)
    check("no longer asked: the theme's colour comes back", a.window.told["setStatusBarColor"] == [0xFF111111]
          and a.decor.told["setSystemUiVisibility"] == [0])
    client = next(c for c in app if c.name == app_code.CL)
    started = next(m for m in client.methods if m.name == "onPageStarted")
    check("every new page (the setup page too) starts without it",
          any(i[0].startswith("invoke") and i[2].endswith("->setClear(Z)V") for i in started.code))

# ---- 2 to 4. the page ------------------------------------------------------------------------------
from playwright.sync_api import sync_playwright                             # noqa: E402
if "LENTA_BASE" not in os.environ:
    subprocess.run(["bash", "/tmp/claude-0/intro/uplive.sh"], check=True, timeout=180)
BAR = 36
APP = """(() => { window.__clear = []; window.LentaApp = { %s setColors: () => {}, keepScreenOn: () => {}, audioPlaying: () => {},
  fullscreen: () => {}, changeServer: () => {}, version: () => '1.3.0', server: () => location.origin }; })();"""
NEW = APP % ("clearTop: (on) => { window.__clear.push(on); document.documentElement.style.setProperty('--app-bar', '%dpx'); }," % BAR)
# everything a person can press or read whose top lies under the clock
UNDER = """(bar) => [...document.querySelectorAll('button, a, h1, h2, input, .mh-mark img')].filter(e => {
  const r = e.getBoundingClientRect(), s = getComputedStyle(e);
  return r.width > 4 && r.height > 4 && r.height < 300 && r.top + parseFloat(s.paddingTop) < bar - 1 && r.bottom > 2 && r.right > 0 && r.left < innerWidth
    && s.visibility === 'visible' && s.opacity !== '0' && e.checkVisibility();
}).map(e => e.tagName + '.' + e.className + ' ' + (e.textContent || '').trim().slice(0, 20)).slice(0, 4)"""


def signed_in(b, script, w=412, h=892):
    page = b.new_page(viewport={"width": w, "height": h})
    if script: page.add_init_script(script)
    if ROOT != Path("/home/claude/lenta"):              # an older tree: its pages, on today's server
        for kind, sort in (("js", "text/javascript"), ("css", "text/css")):
            def serve(route, _request, *, kind=kind, sort=sort):
                route.fulfill(content_type=sort, body=(ROOT / "web" / kind / route.request.url.split("?")[0].rsplit("/", 1)[1]).read_text())
            page.route(f"**/{kind}/*.{kind}*", serve)
    page.goto(BASE, wait_until="load")
    page.wait_for_selector('[data-user="admin"]')
    page.click('[data-user="admin"]'); page.fill("#lp", "secret123"); page.click("#login button.primary")
    page.wait_for_selector(".card", timeout=45000)
    page.evaluate("async () => { const m = await import('/js/app.js'); m.applyTheme('netflix'); }")
    page.wait_for_timeout(900)
    return page


SHOTS = os.environ.get("SHOTS")
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--disable-dev-shm-usage"])
    print("\n2. the page asks with the phone look, and only then")
    page = signed_in(b, NEW)
    last = lambda: page.evaluate("window.__clear.slice(-1)[0]")
    check("Netflix on a phone: it asks", last() is True)
    page.evaluate("async () => { const m = await import('/js/app.js'); m.applyTheme('projector'); }")
    check("another theme: the coloured bar", last() is False and not page.evaluate("document.documentElement.classList.contains('app-clear')"))
    page.evaluate("async () => { const m = await import('/js/app.js'); m.applyTheme('netflix'); }")
    page.set_viewport_size({"width": 892, "height": 412}); page.wait_for_timeout(400)
    check("turned sideways: not either", last() is False)
    page.set_viewport_size({"width": 412, "height": 892}); page.wait_for_timeout(600)
    check("and upright again: it asks again", last() is True)

    print("\n3. colour to the very top, and nothing under the clock")
    top = page.evaluate("document.querySelector('.mh-title')?.getBoundingClientRect().top ?? -1")
    check(f"Home's title begins below the bar ({top:.0f} px, the bar is {BAR})", top >= BAR)
    seen = page.evaluate("""() => { const c = getComputedStyle(document.querySelector('.mhead')); return c.backgroundColor + ' ' + document.querySelector('.mhead').getBoundingClientRect().top; }""")
    check(f"the header is see-through up to the edge ({seen})", seen == "rgba(0, 0, 0, 0) 0")
    PAGES = {"home": "#/", "my list": "#/mylist", "search": "#/search", "guide": "#/guide",
             "library": "a[href^='#/library/']", "title": "a[href^='#/item/']", "settings": "#/settings"}
    hrefs = page.evaluate("(q) => q.map(s => document.querySelector(s)?.getAttribute('href'))", [PAGES["library"], PAGES["title"]])
    PAGES["library"], PAGES["title"] = hrefs
    for name, href in PAGES.items():
        if not href:
            check(f"{name}: there is one to look at", False); continue
        page.evaluate("(h) => { location.hash = h; }", href); page.wait_for_timeout(1300)
        page.evaluate("async () => { const m = await import('/js/app.js'); m.applyTheme('netflix'); }")     # settings shows the saved one
        page.evaluate("() => { document.scrollingElement.scrollTop = 0; document.body.scrollTop = 0; }"); page.wait_for_timeout(500)
        bad = page.evaluate(UNDER, BAR)
        if SHOTS: page.screenshot(path=f"{SHOTS}/bar-{name.replace(' ', '-')}.png")
        check(f"{name}: nothing to press or read under the clock{'' if not bad else ': ' + '; '.join(bad)}", not bad)
        page.evaluate("() => { const s = document.scrollingElement; s.scrollTop = 400; document.body.scrollTop = 400; }"); page.wait_for_timeout(600)
        y, cover = page.evaluate("() => [Math.max(scrollY, document.body.scrollTop), +getComputedStyle(document.body, '::before').opacity]")
        if SHOTS: page.screenshot(path=f"{SHOTS}/bar-{name.replace(' ', '-')}-down.png")
        if y > 8: check(f"{name}, scrolled: what passes under the clock is covered", cover > .95)
    page.close()

    print("\n3b. the app can be downloaded from inside the app (1.41.2; until then only in a browser)")
    page = signed_in(b, NEW)
    page.evaluate("location.hash = '#/settings/app'"); page.wait_for_selector('[data-panel="app"] #p-change-server', timeout=10000)
    link = page.evaluate("(() => { const a = document.querySelector('[data-panel=\"app\"] a[href=\"/download/lenta.apk\"]'); if (!a) return null;"
                         " a.scrollIntoView({ block: 'center' }); const r = a.getBoundingClientRect(); return [a.hasAttribute('download'), r.width > 100 && r.right <= innerWidth]; })()")
    check(f"Settings, LENTA app: the download button is there and fits ({link})", link == [True, True])
    got = page.request.get(BASE + "/download/lenta.apk")
    check(f"and behind it is an Android app ({got.status})", got.status == 200 and got.body()[:2] == b"PK")
    if SHOTS: page.screenshot(path=f"{SHOTS}/app-download.png")
    page.close()

    print("\n4. an older app and a browser see no difference")
    for who, script in (("app 1.2.0", APP % ""), ("a browser", None)):
        page = signed_in(b, script)
        t = page.evaluate("document.querySelector('.mhead').getBoundingClientRect().height")
        pad = page.evaluate("getComputedStyle(document.querySelector('.mhead')).paddingTop")
        check(f"{who}: no room is left for a bar ({pad})", pad == "0px" and not page.evaluate("document.documentElement.classList.contains('app-clear')"))
        page.close()
    b.close()

print()
if fails:
    print(f"{len(fails)} failed:"); [print(f"  - {f}") for f in fails]
    raise SystemExit(1)
print("the status bar checks out")
