#!/usr/bin/env python3
"""The backgrounds of the themed Home sections (web/img/themes/*.jpg), painted from nothing.

    python3 tools/make-themes.py            all of them
    python3 tools/make-themes.py christmas  one

LENTA's own pictures: every light, branch and rooftop below is drawn by this file, so they can be shipped
with it. Needs numpy, opencv-python-headless and Pillow — on the machine that makes them, not on a server.
The middle of each is kept quiet, because that is where the films stand, and the left calm, for the words.
"""
import math
import random
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

W, H = 1920, 800
OUT = Path(__file__).resolve().parent.parent / "web/img/themes"


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255


def sky(stops):
    ys = np.linspace(0, 1, H)
    at = [s[0] for s in stops]
    col = np.array([rgb(s[1]) for s in stops])
    line = np.stack([np.interp(ys, at, col[:, k]) for k in range(3)], 1)
    return np.repeat(line[:, None, :], W, 1).astype(np.float32)


def blur(a, s):
    if s <= 0:
        return a
    if s > 12:                                             # wide blurs at quarter size: the same picture, much sooner
        small = cv2.resize(a, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        return cv2.resize(cv2.GaussianBlur(small, (0, 0), s / 4), (W, H), interpolation=cv2.INTER_CUBIC)
    return cv2.GaussianBlur(a, (0, 0), s)


def light(im, x, y, r, colour, k=1.0, squash=1.0):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt((xx - x) ** 2 + ((yy - y) / squash) ** 2) / r
    im += (np.exp(-d * d * 1.6) * k)[..., None] * rgb(colour)


def screen(im, layer):
    return 1 - (1 - np.clip(im, 0, 1)) * (1 - np.clip(layer, 0, 1))


def over(im, mask, colour):
    return im * (1 - mask[..., None]) + mask[..., None] * (rgb(colour) if isinstance(colour, str) else colour)


def clouds(seed, scale=6, stretch=3.0):
    r = np.random.default_rng(seed)
    out = np.zeros((H, W), np.float32)
    amp = 1.0
    for _ in range(5):
        g = r.random((max(2, int(scale)), max(2, int(scale * W / H / stretch)))).astype(np.float32)
        out += amp * cv2.resize(g, (W, H), interpolation=cv2.INTER_CUBIC)
        scale *= 2
        amp *= .5
    out -= out.min()
    return out / out.max()


def bokeh(im, rnd, n, box, size, colours, k=(.25, .7), shape=None, soft=1.2):
    """Out-of-focus lights: flat discs, a touch brighter at the rim, as a lens makes them."""
    layer = np.zeros_like(im)
    for _ in range(n):
        x, y = rnd.uniform(box[0], box[2]) * W, rnd.uniform(box[1], box[3]) * H
        r = rnd.uniform(*size)
        c = rgb(rnd.choice(colours)) * rnd.uniform(*k)
        one = np.zeros((int(r * 2.8) + 8,) * 2, np.float32)
        m = one.shape[0] / 2
        if shape == "heart":
            pts = [(m + r * .95 * (16 * math.sin(t) ** 3) / 16,
                    m - r * .95 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 16)
                   for t in np.linspace(0, 2 * math.pi, 60)]
            p = (np.array(pts) * 16).astype(np.int32)
            cv2.fillPoly(one, [p], .72, cv2.LINE_AA, 4)
            cv2.polylines(one, [p], True, 1.0, max(1, int(r * .09)), cv2.LINE_AA, 4)
        else:
            c16 = (int(m * 16), int(m * 16))
            cv2.circle(one, c16, int(r * 16), .68, -1, cv2.LINE_AA, 4)
            cv2.circle(one, c16, int(r * .96 * 16), 1.0, max(1, int(r * .07)), cv2.LINE_AA, 4)
        one = cv2.GaussianBlur(one, (0, 0), soft + r * .035)
        x0, y0 = int(x - m), int(y - m)
        a, b = max(0, x0), max(0, y0)
        e, f = min(W, x0 + one.shape[1]), min(H, y0 + one.shape[0])
        if a < e and b < f:
            layer[b:f, a:e] = np.maximum(layer[b:f, a:e], one[b - y0:f - y0, a - x0:e - x0, None] * c)
    return screen(im, layer)


def shape_mask(draw, soft):
    m = np.zeros((H, W), np.float32)
    draw(m)
    return np.clip(blur(m, soft), 0, 1)


def poly(m, pts, v=1.0):
    cv2.fillPoly(m, [(np.array(pts) * 16).astype(np.int32)], v, cv2.LINE_AA, 4)


def line(m, a, b, w, v=1.0):
    cv2.line(m, (int(a[0] * 16), int(a[1] * 16)), (int(b[0] * 16), int(b[1] * 16)), v, max(1, int(round(w))), cv2.LINE_AA, 4)


def ridge(rnd, y, rough, steps=60):
    pts, v = [], 0
    for i in range(steps + 1):
        v = v * .82 + rnd.uniform(-rough, rough)
        pts.append((i * W / steps, y + v))
    return [(0, H), *pts, (W, H)]


def pine(m, x, y, h, rnd):
    w = h * .5
    for k in range(9):
        t = k / 9
        yy, ww = y - h + h * t, w * (.12 + t * .88) / 2
        poly(m, [(x, yy - h * .05), (x + ww * rnd.uniform(.85, 1.1), yy + h * .16), (x - ww * rnd.uniform(.85, 1.1), yy + h * .16)])


def bough(back, front, frost, x, y, ang, length, rnd, depth=0):
    """A fir branch: needles both sides of a stem, lit from above and tipped with frost."""
    n = int(length / 5)
    px, py = x, y
    for i in range(n):
        t = i / n
        ang += rnd.uniform(-.035, .035) + .006
        nx, ny = px + math.cos(ang) * 5, py + math.sin(ang) * 5
        line(back, (px, py), (nx, ny), 4 * (1 - t) + 1)
        for side in (-1, 1):
            for _ in range(1 if depth else 2):
                a = ang + side * rnd.uniform(.55, 1.05)
                ln = 34 * (1 - t * .55) * rnd.uniform(.7, 1.15)
                tip = (nx + math.cos(a) * ln, ny + math.sin(a) * ln)
                line(front if side * math.cos(ang) < 0 or rnd.random() < .35 else back, (nx, ny), tip, 2)
                if rnd.random() < .16:
                    mid = (nx + math.cos(a) * ln * .55, ny + math.sin(a) * ln * .55)
                    line(frost, mid, tip, 2, rnd.uniform(.25, .8))
        if depth < 1 and i and i % 15 == 0:
            for side in (-1, 1):
                bough(back, front, frost, nx, ny, ang + side * .7, length * .5 * (1 - t * .6), rnd, depth + 1)
        px, py = nx, ny


def twig(m, x, y, ang, length, width, rnd, depth=0, out=None, bend=.22):
    if depth > 6 or length < 9:
        if out is not None:
            out.append((x, y))
        return
    px, py = x, y
    for _ in range(5):
        ang += rnd.uniform(-bend, bend)
        nx, ny = px + math.cos(ang) * length / 5, py + math.sin(ang) * length / 5
        line(m, (px, py), (nx, ny), width)
        px, py = nx, ny
        width *= .93
    if out is not None and depth > 2 and rnd.random() < .6:
        out.append((px, py))
    for _ in range(rnd.choice((2, 2, 3))):
        twig(m, px, py, ang + rnd.uniform(-.75, .75), length * rnd.uniform(.62, .84), width * .66, rnd, depth + 1, out, bend)


def flake(layer, x, y, r, rnd, v):
    for k in range(6):
        a = k * math.pi / 3 + .2
        tip = (x + math.cos(a) * r, y + math.sin(a) * r)
        line(layer, (x, y), tip, max(1, r * .06), v)
        for t in (.42, .68):
            bx, by = x + math.cos(a) * r * t, y + math.sin(a) * r * t
            for s in (-1, 1):
                line(layer, (bx, by), (bx + math.cos(a + s * .95) * r * .3 * (1.25 - t), by + math.sin(a + s * .95) * r * .3 * (1.25 - t)), max(1, r * .045), v)


def ball(im, x, y, r, colour, dark, soft=.8):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt((xx - x) ** 2 + (yy - y) ** 2) / r
    m = blur(np.clip((1 - d) * r, 0, 1), soft)
    shade = np.clip(1.15 - np.sqrt((xx - x + r * .35) ** 2 + (yy - y + r * .4) ** 2) / r * .85, 0, 1)[..., None]
    col = rgb(dark) * (1 - shade) + rgb(colour) * shade
    im = im * (1 - m[..., None]) + col * m[..., None]
    hl = np.exp(-(((xx - x + r * .35) ** 2 + (yy - y + r * .42) ** 2) / (r * .2) ** 2))
    return screen(im, (hl * .75)[..., None] * np.ones(3, np.float32))


def finish(name, im, soft=1.0, bloom=.3):
    r = np.random.default_rng(1)
    im = np.clip(im, 0, 1)
    im = blur(im, soft)                                                       # nothing in a background is quite sharp
    hot = np.clip(im - .55, 0, 1) * 2
    im = screen(im, blur(hot, 26) * bloom)                                    # bright things spill, as on film
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    im = im * (1 - .3 * np.clip(((xx / W - .5) * 1.7) ** 2 + ((yy / H - .5) * 1.5) ** 2, 0, 1)[..., None])
    im = im * im * (3 - 2 * im) * .35 + im * .65                              # a little more contrast
    im = im + (r.random((H, W, 1)).astype(np.float32) - .5) * .012          # a breath of grain: no bands in the sky
    OUT.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).save(OUT / f"{name}.jpg", quality=82, optimize=True, progressive=True)
    print(name, (OUT / f"{name}.jpg").stat().st_size // 1024, "KB")


# ---------------------------------------------------------------------------------------------------- the pictures

def christmas():
    rnd = random.Random(24)
    im = sky([(0, "#0b2036"), (.3, "#1c4258"), (.52, "#4a5478"), (.68, "#94617a"), (.78, "#d08a68"), (.88, "#4a3350"), (1, "#1a1730")])
    c = clouds(5, 4, 4)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for x0, sway, col, k in ((.4, 90, "#5ff0c0", .62), (.58, 130, "#4fe0c8", .6), (.76, 100, "#7f8cff", .5)):    # the northern lights
        mid = x0 * W + np.sin(yy / 95 + x0 * 9) * sway + (c - .5) * 260
        band = np.exp(-((xx - mid) / 150) ** 2) * np.clip(1.05 - yy / (H * .66), 0, 1) * np.clip(yy / 60, .35, 1)
        im = screen(im, blur(band * k, 16)[..., None] * rgb(col))
    light(im, W * .55, H * .8, 760, "#ffa050", .5, .34)
    for y, rough, col, soft, n, hh in ((.7, 7, "#4d4a6b", 9, 26, (60, 120)), (.79, 9, "#2f3050", 5, 22, (90, 170))):  # the wood, two deep
        def wood(m):
            pts = ridge(rnd, H * y, rough)
            poly(m, pts)
            for _ in range(n):
                x = rnd.uniform(-20, W + 20)
                pine(m, x, H * y + 26, rnd.uniform(*hh), rnd)
        im = over(im, shape_mask(wood, soft) * .92, col)

    def town(m):
        x = W * .3
        while x < W * .8:
            w, h = rnd.uniform(46, 92), rnd.uniform(34, 78)
            y = H * .885
            poly(m, [(x, y + 60), (x, y - h), (x + w / 2, y - h - w * .5), (x + w, y - h), (x + w, y + 60)])
            x += w * rnd.uniform(.86, 1.15)
        poly(m, [(W * .53, H * .9), (W * .53, H * .7), (W * .543, H * .56), (W * .556, H * .7), (W * .556, H * .9)])
    im = over(im, shape_mask(town, 5), "#241f38")
    im = bokeh(im, rnd, 90, (.28, .8, .82, .93), (4, 11), ["#ffc060", "#ff9a3c", "#ffe0a0", "#ff7a40"], (.8, 1.25))
    snow = shape_mask(lambda m: poly(m, ridge(rnd, H * .925, 6)), 9)
    im = over(im, snow * .85, "#4d4c74")
    im = bokeh(im, rnd, 70, (.0, .74, 1, 1.02), (12, 40), ["#ff4a3a", "#ffb040", "#ffd070", "#ff8030", "#3fd0b0", "#ff3f5a"], (.35, .85))
    im = bokeh(im, rnd, 16, (.02, .02, .98, .5), (16, 46), ["#bfe8f0", "#8fc7e8", "#ffd9b0"], (.06, .16))
    fall = np.zeros((H, W), np.float32)
    for _ in range(420):
        cv2.circle(fall, (int(rnd.uniform(0, W) * 16), int(rnd.uniform(0, H) * 16)), int(rnd.uniform(.8, 3.4) * 16), rnd.uniform(.25, .85), -1, cv2.LINE_AA, 4)
    im = screen(im, blur(fall, 1.1)[..., None] * np.array([.86, .93, 1], np.float32))
    crisp = np.zeros((H, W), np.float32)
    for x, y, r, v in ((.265, .845, 34, .8), (.47, .1, 20, .5), (.615, .925, 40, .75), (.835, .09, 25, .6), (.055, .3, 22, .5), (.35, .07, 15, .45), (.905, .52, 17, .45)):
        flake(crisp, x * W, y * H, r, rnd, v)
    im = screen(im, blur(crisp, .9)[..., None] * np.array([.9, .96, 1], np.float32))
    back, front, frost = (np.zeros((H, W), np.float32) for _ in range(3))
    for x, y, a, ln in ((-40, 640, -.32, 380), (-30, 770, -.5, 430), (60, 850, -.72, 330), (-40, 540, .1, 230),
                        (W + 40, 60, 2.7, 400), (W + 20, 190, 3.05, 300), (W - 90, -40, 2.25, 270),
                        (W + 40, 620, 3.5, 380), (W + 20, 760, 3.75, 430), (W - 60, 850, 3.98, 300)):
        bough(back, front, frost, x, y, a, ln, rnd)
    im = over(im, blur(back, 3.2), "#0a2320")
    im = over(im, blur(front, 2.4), "#1f5444")
    im = screen(im, blur(frost, 2.0)[..., None] * np.array([.55, .75, .85], np.float32))
    for x, y, r in ((112, 655, 15), (146, 676, 17), (118, 694, 14), (236, 742, 13), (262, 728, 15), (W - 122, 118, 15), (W - 152, 98, 13), (W - 148, 130, 16),
                    (W - 178, 655, 17), (W - 146, 640, 15), (W - 160, 682, 14), (W - 292, 738, 14), (W - 268, 752, 12)):
        im = ball(im, x, y, r, "#f5323a", "#5c0d1c", 1.6)
    finish("christmas", im, 1.3, .4)


def halloween():
    rnd = random.Random(31)
    im = sky([(0, "#120a24"), (.35, "#33174a"), (.58, "#6f2a4c"), (.74, "#c4552c"), (.84, "#f08a2c"), (1, "#3a1522")])
    mx, my = W * .8, H * .2
    light(im, mx, my, 420, "#ffb765", .42)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt((xx - mx) ** 2 + (yy - my) ** 2)
    face = clouds(9, 7, 1.0)
    im = over(im, blur(np.clip((104 - d) / 2, 0, 1), 2.2), (rgb("#ffe3ae") * (.78 + face[..., None] * .3)))
    c = clouds(12, 4, 5)
    im = over(im, np.clip((c - .56) * 2.2, 0, .6) * np.clip(1 - yy / (H * .8), 0, 1), "#1a0d2c")
    im = screen(im, (np.clip((clouds(3, 5, 6) - .5) * 1.5, 0, .5) * np.exp(-((yy - H * .7) / 110) ** 2))[..., None] * rgb("#ff9a4a"))
    im = over(im, shape_mask(lambda m: poly(m, ridge(rnd, H * .76, 9)), 10) * .9, "#4b1c35")

    hx, hy = W * .565, H * .88

    def house(m):
        poly(m, [(0, H), (0, H * .93), (W * .3, H * .9), (hx - 60, hy - 6), (hx + 210, hy - 6), (W * .8, H * .9), (W, H * .94), (W, H)])
        for x, w, h, roof in ((0, 74, 128, 66), (66, 92, 92, 44), (150, 58, 160, 84)):
            x += hx
            poly(m, [(x, hy), (x, hy - h), (x + w, hy - h), (x + w, hy)])
            poly(m, [(x - 9, hy - h + 2), (x + w * .5, hy - h - roof), (x + w + 9, hy - h + 2)])
        poly(m, [(hx + 96, hy - 90), (hx + 96, hy - 164), (hx + 110, hy - 164), (hx + 110, hy - 90)])
        for x in np.arange(W * .3, W * .82, 26):                                   # the fence
            y = H * .905
            line(m, (x, y + 18), (x + rnd.uniform(-3, 3), y - 26), 4)
        line(m, (W * .3, H * .888), (W * .82, H * .888), 3)
    im = over(im, shape_mask(house, 3.4), "#170a1a")
    lit = np.zeros((H, W), np.float32)
    for x, y, w, h in ((24, 100, 22, 28), (24, 52, 22, 28), (90, 62, 18, 24), (124, 62, 18, 24), (168, 128, 20, 28), (168, 76, 20, 28)):
        poly(lit, [(hx + x, hy - y), (hx + x, hy - y - h), (hx + x + w, hy - y - h), (hx + x + w, hy - y)])
    im = over(im, blur(lit, 2.4), "#ffc24d")
    im = screen(im, blur(lit, 22)[..., None] * rgb("#ff9a2e") * 1.6)
    im = bokeh(im, rnd, 34, (.22, .86, .98, 1.0), (9, 27), ["#ff9a2e", "#ffb84d", "#ff6a1f", "#c86bff"], (.3, .66))
    im = bokeh(im, rnd, 15, (0, .05, 1, .5), (16, 44), ["#a45cff", "#ff9a4a", "#6d3fd0"], (.06, .15))
    bats = np.zeros((H, W), np.float32)
    for x, y, s, tilt in ((.655, .1, 34, .1), (.705, .05, 22, -.2), (.735, .33, 26, .15), (.9, .36, 30, -.1), (.52, .07, 18, .25), (.45, .15, 14, -.1), (.3, .09, 20, .1), (.605, .2, 16, 0)):
        x, y = x * W, y * H
        p = [(0, -.1), (.12, -.34), (.2, -.12), (.55, -.42), (1.25, -.3), (1.02, .02), (.74, -.04), (.56, .2), (.34, .06), (.12, .34)]
        p = p + [(-a, b) for a, b in reversed(p[1:])]
        poly(bats, [(x + s * (a * math.cos(tilt) - b * math.sin(tilt)), y + s * (a * math.sin(tilt) + b * math.cos(tilt))) for a, b in p])
    im = over(im, blur(bats, 1.1), "#12081a")
    tree = np.zeros((H, W), np.float32)
    for x, y, a, ln, w in ((-30, H + 10, -1.25, 190, 34), (-40, 120, .35, 120, 16), (W + 30, H + 10, -1.95, 200, 36), (W + 40, 330, 3.5, 120, 15), (W + 20, 30, 2.75, 100, 12)):
        twig(tree, x, y, a, ln, w, rnd)
    im = over(im, blur(tree, 1.7), "#0d0614")
    mist = np.clip((clouds(21, 4, 6) - .3) * 1.4, 0, 1) * np.clip((yy - H * .8) / (H * .16), 0, 1)
    im = over(im, blur(mist, 8) * .42, "#a5543f")

    def pumpkin(im, x, y, r):
        light(im, x, y + r * .2, r * 3.1, "#ff7a1a", .46)
        body = np.zeros((H, W), np.float32)
        for k, dx in enumerate((-.62, .62, -.34, .34, 0)):
            cv2.ellipse(body, (int((x + dx * r) * 16), int(y * 16)), (int(r * (.56 if k < 4 else .5) * 16), int(r * .82 * 16)), 0, 0, 360, (.5, .5, .74, .74, 1.0)[k], -1, cv2.LINE_AA, 4)
        body = blur(body, 1.6)
        down = np.clip(1.1 - (yy - y + r * .7) / (r * 2), .25, 1)
        im = over(im, np.clip(body * 3, 0, 1), rgb("#c24a0c") * (body * down)[..., None] * 1.25 + rgb("#3a0f08") * .35)
        cut = np.zeros((H, W), np.float32)
        for s in (-1, 1):
            poly(cut, [(x + s * r * .2, y - r * .08), (x + s * r * .62, y - r * .12), (x + s * r * .42, y - r * .46)])
        poly(cut, [(x - r * .1, y + r * .12), (x + r * .1, y + r * .12), (x, y - r * .08)])
        up = [(-.72, .16), (-.46, .32), (-.34, .22), (-.18, .38), (0, .28), (.18, .38), (.34, .22), (.46, .32), (.72, .16)]
        lo = [(.52, .5), (.26, .62), (.14, .5), (-.14, .5), (-.26, .62), (-.52, .5)]
        poly(cut, [(x + a * r, y + b * r) for a, b in up + lo])
        im = over(im, blur(cut, 1.3), "#ffd35a")
        im = screen(im, blur(cut, r * .16)[..., None] * rgb("#ffa12e") * .9)
        stem = np.zeros((H, W), np.float32)
        poly(stem, [(x - r * .1, y - r * .74), (x - r * .02, y - r * 1.08), (x + r * .16, y - r * 1.12), (x + r * .1, y - r * .74)])
        return over(im, blur(stem, 1.2), "#33331a")
    for x, y, r in ((.93, .87, 74), (.868, .925, 48), (.075, .905, 58), (.137, .945, 36)):
        im = pumpkin(im, x * W, y * H, r)
    finish("halloween", im, 1.2, .4)


def easter():
    rnd = random.Random(12)
    im = sky([(0, "#1f5a78"), (.3, "#4b8c98"), (.5, "#a3ac86"), (.66, "#eeb66c"), (.76, "#8c9c48"), (.88, "#3a6a30"), (1, "#173a20")])
    light(im, W * .64, H * .6, 520, "#ffca70", .5, .75)
    light(im, W * .64, H * .6, 130, "#fff0c0", .5)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    im = screen(im, (np.clip((clouds(8, 3, 3) - .5) * 1.4, 0, .42) * np.clip(1 - yy / (H * .55), 0, 1))[..., None] * rgb("#fff3e2"))
    for y, col, soft in ((.7, "#7ea65a", 16), (.77, "#5b8f45", 11), (.84, "#3d7336", 8)):
        im = over(im, shape_mask(lambda m: poly(m, ridge(rnd, H * y, 11)), soft) * .9, col)
    im = bokeh(im, rnd, 40, (0, .62, 1, .95), (12, 38), ["#ffe58a", "#fff6c9", "#ffc7da", "#c9f08a", "#ffd0a0"], (.16, .42))
    im = bokeh(im, rnd, 26, (.1, .02, 1, .6), (18, 58), ["#fff3c0", "#ffe0ea", "#e4ffd0"], (.07, .2))

    def egg(im, x, y, r, colour, dark, tilt, marks):
        u, v = xx - x, yy - y
        a, b = u * math.cos(tilt) + v * math.sin(tilt), -u * math.sin(tilt) + v * math.cos(tilt)
        d = np.sqrt((a / (r * (.76 + b / r * .1))) ** 2 + (b / r) ** 2)
        m = blur(np.clip((1 - d) * r / 1.5, 0, 1), 1.4)
        shade = np.clip(1.2 - np.sqrt((a + r * .3) ** 2 + (b + r * .4) ** 2) / r * .8, 0, 1)[..., None]
        col = rgb(dark) * (1 - shade) + rgb(colour) * shade
        t = b / r
        if marks == "bands":
            on = ((np.abs(t + .3) < .07) | (np.abs(t - .3) < .07) | (np.abs(t + np.abs(((a / r * 3.2) % 1) - .5) * .22 - .05) < .05))
        elif marks == "dots":
            on = ((((a / r * 3.1 + (np.floor(b / r * 3.1) % 2) * .5) % 1) - .5) ** 2 + (((b / r * 3.1) % 1) - .5) ** 2) < .045
        else:
            on = np.zeros_like(t, bool)
        col = col * (1 - on[..., None] * .75) + on[..., None] * .75 * np.minimum(1, col * .3 + .72)
        return im * (1 - m[..., None]) + col * m[..., None]
    def grass(im, soft, n, cols, base):
        for col in cols:
            g = np.zeros((H, W), np.float32)
            if base < 1:
                cv2.rectangle(g, (0, int(H * base)), (W, H), 1.0, -1)          # and the ground it grows from
            for _ in range(n // 3):
                x, h = rnd.uniform(-20, W + 20), rnd.uniform(34, 104) * (1 if base > 1 else .8)
                y, b = H * base + 10, rnd.uniform(-24, 24)
                poly(g, [(x - 3, y), (x + b * .4 - 1.6, y - h * .55), (x + b, y - h), (x + b * .4 + 2.2, y - h * .5), (x + 3.4, y)])
            im = over(im, blur(g, soft) * .92, col)
        return im
    im = grass(im, 4, 900, ("#3f7a30", "#5a9440", "#2c5f28"), .92)
    for x, y, r, col, dark, tilt, marks in ((.055, .9, 62, "#ffb3c9", "#8d3d62", -.35, "bands"), (.118, .935, 50, "#fff0b5", "#a9842e", .3, "dots"), (.012, .95, 48, "#a8dcf0", "#2f6f93", .1, "dots"),
                                            (.905, .9, 66, "#a9e2dc", "#2a7a7c", .28, "bands"), (.962, .92, 56, "#ffc79a", "#a5522c", -.3, "dots"), (.848, .945, 44, "#d9c2ff", "#62459a", -.2, "bands"), (.55, .965, 34, "#ffd1df", "#96466a", .3, "dots"), (.585, .975, 28, "#fff2bd", "#a08a38", -.2, "")):
        im = egg(im, x * W, y * H, r, col, dark, tilt, marks)
    im = grass(im, 1.8, 900, ("#245423", "#69a544", "#33702b"), 1.03)
    wood, buds = np.zeros((H, W), np.float32), []
    for x, y, a, ln, w in ((-30, 40, .28, 120, 13), (-30, 190, -.12, 90, 9), (W + 30, 10, 2.75, 135, 15), (W + 30, 190, 3.2, 105, 11), (W - 220, -30, 2.1, 70, 8)):
        twig(wood, x, y, a, ln, w, rnd, 1, buds, .16)
    im = over(im, blur(wood, 1.6), "#4a2f2c")
    for back in (True, False):
        for x, y in buds:
            if not back and rnd.random() < .45:
                continue
            for _ in range(2 if back else 1):
                bx, by = x + rnd.gauss(0, 17), y + rnd.gauss(0, 15)
                r, turn = rnd.uniform(8, 14) * (1.15 if back else 1), rnd.uniform(0, 6)
                m = np.zeros((90, 90), np.float32)
                for k in range(5):
                    a = turn + k * 2 * math.pi / 5
                    cv2.ellipse(m, (int((45 + math.cos(a) * r * .62) * 16), int((45 + math.sin(a) * r * .62) * 16)), (int(r * .62 * 16), int(r * .46 * 16)), math.degrees(a), 0, 360, 1, -1, cv2.LINE_AA, 4)
                m = cv2.GaussianBlur(m, (0, 0), 4.2 if back else 1.5)
                x0, y0 = int(bx - 45), int(by - 45)
                a, b, e, f = max(0, x0), max(0, y0), min(W, x0 + 90), min(H, y0 + 90)
                if a >= e or b >= f:
                    continue
                part = m[b - y0:f - y0, a - x0:e - x0, None]
                col = rgb(rnd.choice(("#e0789c", "#cc5f88", "#f0a0b8") if back else ("#ffcfdd", "#ffb4ca", "#ffe6ee")))
                im[b:f, a:e] = im[b:f, a:e] * (1 - part) + col * part
                if not back:
                    cv2.circle(im, (int(bx), int(by)), 2, tuple(float(v) for v in rgb("#c9476d")), -1, cv2.LINE_AA)
    finish("easter", im * .95, 1.3, .3)


def valentine():
    rnd = random.Random(14)
    im = sky([(0, "#2a0a24"), (.35, "#5e1540"), (.62, "#94214c"), (.8, "#c04458"), (1, "#4a1030")])
    light(im, W * .62, H * .7, 640, "#ff8a70", .3, .55)
    light(im, W * .2, H * .2, 520, "#8a2a7a", .3)
    c = clouds(7, 3, 2)
    im = screen(im, np.clip((c - .5) * .5, 0, .2)[..., None] * rgb("#ff8fb0"))
    pinks = ["#ff7a9c", "#ffb3c0", "#ff5a7e", "#ffd0b8", "#e84a86"]
    im = bokeh(im, rnd, 34, (0, 0, 1, 1), (34, 92), pinks, (.05, .15))
    im = bokeh(im, rnd, 30, (0, .0, 1, .34), (16, 44), pinks, (.12, .34), "heart")
    im = bokeh(im, rnd, 46, (0, .68, 1, 1.02), (16, 52), pinks, (.18, .5), "heart")
    for x0, y0, x1, y1, sag in ((-20, 30, W * .48, -10, 130), (W * .4, -20, W + 20, 60, 150)):       # two strings of small lights
        wire, pts = np.zeros((H, W), np.float32), []
        for i in range(61):
            t = i / 60
            pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t + math.sin(math.pi * t) * sag))
        for a, b in zip(pts, pts[1:]):
            line(wire, a, b, 2)
        im = over(im, blur(wire, 1.2) * .7, "#2a0a1c")
        for x, y in pts[2::4]:
            light(im, x, y + 8, 40, "#ffcf8a", .5)
            light(im, x, y + 8, 9, "#fff4d8", 1.1)
    petals = [(rnd.uniform(0, .27) if k % 2 else rnd.uniform(.68, 1), rnd.uniform(.86, 1.0)) for k in range(46)] + [(rnd.uniform(.02, .98), rnd.uniform(.05, .9)) for _ in range(12)]
    for k, (x, y) in enumerate(petals):
        x, y, r, a = x * W, y * H, rnd.uniform(15, 34) * (1 if k < 46 else .62), rnd.uniform(0, 6.3)
        m = np.zeros((H, W), np.float32)
        p = [(math.sin(t) * r * (.78 + .1 * math.cos(t)), -math.cos(t) * r * (1 if math.cos(t) < .82 else .84)) for t in np.linspace(0, 2 * math.pi, 34)]
        poly(m, [(x + u * math.cos(a) - v * math.sin(a), y + (u * math.sin(a) + v * math.cos(a)) * .72) for u, v in p])
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        t = np.clip(((xx - x) * math.cos(a + .8) + (yy - y) * math.sin(a + .8)) / r * .5 + .5, 0, 1)[..., None]
        im = over(im, blur(m, 1.6 if k < 46 else 2.6) * .96, rgb("#7d0f2e") * (1 - t) + rgb(rnd.choice(("#e8375c", "#f0567a", "#d42a4c"))) * t)
    finish("valentine", im, 1.1, .3)


def newyear():
    rnd = random.Random(20)
    im = sky([(0, "#050b22"), (.4, "#0e1c46"), (.66, "#2a2f66"), (.8, "#6a4a5e"), (.86, "#2a2448"), (1, "#0a0f28")])
    light(im, W * .6, H * .84, 760, "#e8a860", .34, .3)

    def burst(im, x, y, r, col, n, seed):
        q = random.Random(seed)
        trail, tips = np.zeros((H, W), np.float32), np.zeros((H, W), np.float32)
        for k in range(n):
            a, ln = 2 * math.pi * k / n + q.uniform(-.06, .06), r * q.uniform(.72, 1.05)
            px, py = x, y
            for i in range(1, 25):
                t = i / 24
                nx, ny = x + math.cos(a) * ln * (1 - (1 - t) ** 2), y + math.sin(a) * ln * (1 - (1 - t) ** 2) + 34 * t * t * r / 170
                line(trail, (px, py), (nx, ny), 2, .06 + .94 * t ** 1.6)
                px, py = nx, ny
            cv2.circle(tips, (int(px), int(py)), 3, 1, -1, cv2.LINE_AA)
        light(im, x, y, r * 1.5, col, .2)
        light(im, x, y, r * .3, col, .5)
        im = screen(im, blur(trail, 1.4)[..., None] * rgb(col) * 2.1)
        im = screen(im, blur(trail, 10)[..., None] * rgb(col) * 1.9)
        return screen(im, blur(tips, 1.6)[..., None] * rgb("#fff2d0") * 2)
    for x, y, r, col, n in ((.79, .24, 190, "#ffa826", 78), (.55, .15, 128, "#ff4a68", 58), (.935, .42, 112, "#4a8cff", 50), (.36, .1, 84, "#ffc040", 44), (.085, .19, 138, "#ffa21e", 60), (.67, .44, 70, "#9a5cff", 36), (.225, .4, 60, "#28d0d8", 34)):
        im = burst(im, x * W, y * H, r, col, n, int(x * 999))
    base = H * .87

    def town(lo, hi, seed):
        q = random.Random(seed)

        def draw(m):
            x = -20
            while x < W + 20:
                w, h = q.uniform(34, 92), q.uniform(lo, hi) * (1.35 if .4 < x / W < .8 else .8)
                poly(m, [(x, base), (x, base - h), (x + w, base - h), (x + w, base)])
                if q.random() < .25:
                    line(m, (x + w / 2, base - h), (x + w / 2, base - h - q.uniform(18, 46)), 3)
                x += w * q.uniform(.9, 1.1)
        return draw
    im = over(im, shape_mask(town(60, 150, 2), 7) * .85, "#2c2b58")
    near = shape_mask(town(34, 112, 5), 3)
    im = over(im, near, "#10112e")
    lit = np.zeros((H, W), np.float32)
    for _ in range(900):
        x, y = rnd.uniform(0, W), rnd.uniform(base - 150, base - 6)
        if near[int(y), int(x)] > .97:
            cv2.rectangle(lit, (int(x), int(y)), (int(x) + 3, int(y) + 4), rnd.uniform(.3, 1), -1)
    im = screen(im, blur(lit, 1.5)[..., None] * rgb("#ffcf86") * 1.3)
    n = H - int(base)                                                             # the river gives it all back
    up = cv2.GaussianBlur(cv2.resize(im[int(base) - n * 3:int(base)][::-1], (W, n)), (0, 0), 5, sigmaY=12)
    im[int(base):] = up * .62 + rgb("#070b22") * .3
    im = bokeh(im, rnd, 60, (0, .83, 1, .9), (4, 11), ["#ffb84a", "#ff9430", "#ffe0a0", "#5a9cff"], (.7, 1.2))
    im = bokeh(im, rnd, 46, (0, .86, 1, 1.03), (14, 42), ["#ffa826", "#ffc860", "#ff8a1e", "#ff5a4a"], (.35, .85))
    im = bokeh(im, rnd, 18, (0, 0, 1, .6), (14, 40), ["#ffd98a", "#8fa8ff"], (.05, .14))
    glit = np.zeros((H, W), np.float32)
    for _ in range(700):
        x, y = rnd.uniform(0, W), H - abs(rnd.gauss(0, .1)) * H
        cv2.circle(glit, (int(x * 16), int(y * 16)), int(rnd.uniform(.7, 2.6) * 16), rnd.uniform(.35, 1), -1, cv2.LINE_AA, 4)
    im = screen(im, blur(glit, .9)[..., None] * rgb("#ffe2a0") * 1.1)
    finish("newyear", im, 1.0, .45)


ALL = {"christmas": christmas, "halloween": halloween, "easter": easter, "valentine": valentine, "newyear": newyear}
if __name__ == "__main__":
    for name in sys.argv[1:] or ALL:
        ALL[name]()
