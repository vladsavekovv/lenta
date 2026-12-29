"""A browser that lays pages out as an old Samsung set does, for tests (1.35.1).

The tests used to put the classes for an old engine on the page and leave the engine itself as it is, so everything
the engine could do for itself, it still did: a picture had its height the moment it was drawn, where a 2017 to 2022
set gives it one a frame later, by script. 1.35.0 measured a library's lines in between, got next to nothing, and drew
hundreds of films at once: nine seconds on Vlad's television, and nothing to see here. This takes the abilities away:
the stylesheet loses every declaration that engine would have skipped, and CSS.supports answers as it would.
"""
import re

GONE = {      # what an engine of that year does not know: properties, words in a value, words in a selector
    2017: (r"aspect-ratio|gap|row-gap|column-gap|grid.*|--.*|inset|translate|scale|rotate|overscroll-behavior|scroll-padding.*|scroll-snap-align|place-.*",
           r"var\(|^grid$|^inline-grid$|^sticky$|clamp\(|color-mix", r":has\(|:is\(|:where\(|:focus-within|:focus-visible"),
    2018: (r"aspect-ratio|gap|row-gap|column-gap|grid.*|inset|translate|scale|rotate|overscroll-behavior|scroll-padding.*|place-.*",
           r"^grid$|^inline-grid$|clamp\(|color-mix", r":has\(|:is\(|:where\(|:focus-within|:focus-visible"),
    2020: (r"aspect-ratio|gap|row-gap|column-gap|inset|translate|scale|rotate", r"clamp\(|color-mix", r":has\(|:is\(|:where\(|:focus-visible"),
}
CLIENT = {2017: "&legacy=1", 2018: "&legacy=1", 2020: "&legacy=2"}

INIT = r"""(() => { const year = %d, real = CSS.supports.bind(CSS);
  CSS.supports = (p, v) => { const s = v === undefined ? p : p + ':' + v;
    if (/aspect-ratio/.test(s)) return false;
    if (year < 2019 && /display:\s*(inline-)?grid/.test(s)) return false;
    if (year < 2018 && /(^|\()\s*--|sticky/.test(s)) return false;
    return v === undefined ? real(p) : real(p, v); };
  delete HTMLImageElement.prototype.loading;
  if (year < 2019) delete window.IntersectionObserver;
  if (year < 2020) delete window.ResizeObserver;
  if (year < 2021) document.addEventListener('DOMContentLoaded', () => document.documentElement.classList.add('no-flexgap'));
})();"""


def _split(body, sep=";"):
    out, depth, quote, cur = [], 0, "", ""
    for ch in body:
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == sep and not depth:
            out.append(cur)
            cur = ""
            continue
        cur += ch
    return [*out, cur]


def old_css(css, year):
    props, values, selectors = (re.compile(x) for x in GONE[year])

    def rule(m):
        sel, body = m.group(1), m.group(2)
        if selectors.search(sel):
            return ""
        keep = []
        for d in _split(body):
            name, _, value = d.partition(":")
            if not name.strip() or props.fullmatch(name.strip()) or values.search(value.replace("!important", "").strip()):
                continue
            keep.append(d)
        return f"{sel}{{{';'.join(keep)}}}"
    return re.sub(r"([^{}]*)\{([^{}]*)\}", rule, css)


async def become(ctx, year):
    """Makes every page of this browser context an engine of that year. Returns what goes on the address."""
    await ctx.add_init_script(INIT % year)

    async def sheet(route):
        r = await route.fetch()
        await route.fulfill(response=r, body=old_css(await r.text(), year), headers={"content-type": "text/css"})
    await ctx.route(re.compile(r"/legacy/(app|mid)\.css"), sheet)
    return CLIENT[year]
