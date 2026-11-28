#!/usr/bin/env python3
"""News image for Saturday 28 November 2026.

Pure Python 3 standard library. Draws a one-page newspaper front page
(1024x1024) from the serif glyph atlas in atlas.bin and writes entry.png.
Deterministic: the same run always writes the same bytes. No network.

Layout (top to bottom): masthead with date and red subhead, THE DAY IN
NUMBERS bar, three hero stories with drawn scenes, ten featured stories
each with its own drawn scene, a region bar, an ALSO ON list of 27 more
stories, and a bottom band with a world map, a UTC timeline and a DATE
CHECK box naming the near-miss stories left out on purpose.
"""
import os
import struct
import sys
import zlib

W = 1024
H = 1024

PAPER = (247, 241, 227)
PAPER2 = (241, 233, 214)
INK = (26, 26, 26)
MUTED = (96, 88, 72)
RED = (163, 18, 18)
DARKRED = (122, 10, 10)
LINE = (70, 62, 48)
GOLD = (176, 132, 40)


# ---------------------------------------------------------------- atlas
class Atlas:
    """Reads the ATLAS1 glyph atlas produced by gen_atlas.py."""

    def __init__(self, path):
        raw = open(path, "rb").read()
        assert raw[:6] == b"ATLAS1", "bad atlas magic"
        pos = 6
        (nfonts,) = struct.unpack_from(">I", raw, pos)
        pos += 4
        self.fonts = {}
        for _ in range(nfonts):
            (nl,) = struct.unpack_from(">B", raw, pos)
            pos += 1
            name = raw[pos:pos + nl].decode("ascii")
            pos += nl
            px, asc, nchars = struct.unpack_from(">HHH", raw, pos)
            pos += 6
            glyphs = {}
            for _ in range(nchars):
                cp, xo, yo, w, h, adv, off, ln = struct.unpack_from(
                    ">IhhHHHII", raw, pos)
                pos += 22
                glyphs[cp] = (xo, yo, w, h, adv, off, ln)
            self.fonts[name] = {
                "px": px, "asc": asc, "glyphs": glyphs, "raw": raw,
            }
        self._data_base = pos

    def text_w(self, font, text):
        f = self.fonts[font]
        total = 0
        for ch in text:
            g = f["glyphs"].get(ord(ch))
            if g is None:
                g = f["glyphs"].get(ord("?"))
            total += g[4] / 64.0
        return total

    def draw(self, cv, font, x, baseline, text, color):
        f = self.fonts[font]
        raw = f["raw"]
        pen = x
        for ch in text:
            g = f["glyphs"].get(ord(ch))
            if g is None:
                g = f["glyphs"].get(ord("?"))
            xo, yo, w, h, adv, off, ln = g
            if w and h:
                cv.blit_alpha(raw, self._data_base + off, w, h,
                              int(round(pen)) + xo, int(round(baseline)) + yo,
                              color)
            pen += adv / 64.0
        return pen


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 3)
        r, g, b = bg
        for i in range(0, len(self.buf), 3):
            self.buf[i] = r
            self.buf[i + 1] = g
            self.buf[i + 2] = b

    def _idx(self, x, y):
        return (y * self.w + x) * 3

    def set_px(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = self._idx(x, y)
            self.buf[i], self.buf[i + 1], self.buf[i + 2] = color

    def blend_px(self, x, y, color, a):
        if 0 <= x < self.w and 0 <= y < self.h and a:
            i = self._idx(x, y)
            inv = 255 - a
            self.buf[i] = (color[0] * a + self.buf[i] * inv) // 255
            self.buf[i + 1] = (color[1] * a + self.buf[i + 1] * inv) // 255
            self.buf[i + 2] = (color[2] * a + self.buf[i + 2] * inv) // 255

    def blit_alpha(self, raw, off, w, h, x0, y0, color):
        for row in range(h):
            y = y0 + row
            if y < 0 or y >= self.h:
                continue
            base = off + row * w
            for col in range(w):
                x = x0 + col
                if x < 0 or x >= self.w:
                    continue
                a = raw[base + col]
                if a:
                    self.blend_px(x, y, color, a)

    def rect(self, x, y, w, h, color):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.w, x + w), min(self.h, y + h)
        for yy in range(y0, y1):
            i = self._idx(x0, yy)
            for xx in range(x0, x1):
                self.buf[i], self.buf[i + 1], self.buf[i + 2] = color
                i += 3

    def hline(self, x, y, w, color, t=1):
        self.rect(x, y, w, t, color)

    def vline(self, x, y, h, color, t=1):
        self.rect(x, y, t, h, color)

    def circle(self, cx, cy, r, color):
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            self.rect(cx - dx, cy + dy, 2 * dx + 1, 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        for dy in range(-ry, ry + 1):
            t = 1.0 - (dy * dy) / float(ry * ry)
            dx = int(rx * (t ** 0.5)) if t > 0 else 0
            self.rect(cx - dx, cy + dy, 2 * dx + 1, 1, color)

    def disc_outline(self, cx, cy, r, color, t=2):
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            for xx in (cx - dx, cx + dx - t + 1):
                self.rect(xx, cy + dy, t, 1, color)

    def poly(self, pts, color):
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(max(0, min(ys)), min(self.h, max(ys) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if y1 == y2:
                    continue
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.rect(int(xs[k]), y, max(1, int(xs[k + 1]) - int(xs[k])), 1, color)

    def line(self, x1, y1, x2, y2, color, t=1):
        steps = max(abs(x2 - x1), abs(y2 - y1), 1)
        r = max(1, t // 2)
        for i in range(steps + 1):
            x = int(x1 + (x2 - x1) * i / steps)
            y = int(y1 + (y2 - y1) * i / steps)
            self.circle(x, y, r, color)

    def rrect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r - 1, y + r),
                       (x + r, y + h - r - 1), (x + w - r - 1, y + h - r - 1)):
            self.circle(cx, cy, r, color)

    def border(self, x, y, w, h, color, t=1):
        self.rect(x, y, w, t, color)
        self.rect(x, y + h - t, w, t, color)
        self.rect(x, y, t, h, color)
        self.rect(x + w - t, y, t, h, color)


def write_png(path, cv):
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)
        raw += cv.buf[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 6)
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ---------------------------------------------------------------- text helpers
class Typeset:
    def __init__(self, atlas):
        self.a = atlas

    def w(self, font, text):
        return self.a.text_w(font, text)

    def draw(self, cv, font, x, top, text, color):
        f = self.a.fonts[font]
        self.a.draw(cv, font, x, top + f["asc"], text, color)

    def draw_c(self, cv, font, cx, top, text, color):
        x = cx - self.w(font, text) / 2.0
        self.draw(cv, font, int(round(x)), top, text, color)

    def wrap(self, font, text, max_w):
        words = text.split(" ")
        lines, cur = [], ""
        for wd in words:
            trial = (cur + " " + wd).strip()
            if self.w(font, trial) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        return lines

    def block(self, cv, font, x, top, text, max_w, color, lh=None, max_lines=None):
        f = self.a.fonts[font]
        lh = lh or int(f["px"] * 1.22)
        lines = self.wrap(font, text, max_w)
        if max_lines and len(lines) > max_lines:
            lines = lines[:max_lines]
            while self.w(font, lines[-1] + "\u2026") > max_w and len(lines[-1]) > 1:
                lines[-1] = lines[-1][:-1]
            lines[-1] = lines[-1] + "\u2026"
        y = top
        for ln in lines:
            self.draw(cv, font, x, y, ln, color)
            y += lh
        return y

    def trunc(self, font, text, max_w):
        if self.w(font, text) <= max_w:
            return text
        cut = text
        while self.w(font, cut + "\u2026") > max_w and len(cut) > 1:
            cut = cut[:-1]
        sp = cut.rfind(" ")
        if sp > len(cut) // 2:
            cut = cut[:sp]
        return cut + "\u2026"


# ---------------------------------------------------------------- scenes
def chip(cv, ts, x, y, text, fg=(255, 255, 255), bg=(26, 26, 26)):
    tw = ts.w("listb", text)
    pad = 6
    cv.rrect(x, y, int(tw) + pad * 2, 18, 3, bg)
    ts.draw(cv, "listb", x + pad, y + 3, text, fg)
    return int(tw) + pad * 2 + 8


def scene_taiwan(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (31, 68, 120))
    cv.rect(x, y + h - 26, w, 26, (52, 96, 52))
    cv.rect(x + 14, y + 34, 74, 62, (240, 235, 220))          # ballot box
    cv.rect(x + 14, y + 34, 74, 10, (163, 18, 18))
    cv.rect(x + 44, y + 24, 14, 12, (240, 235, 220))          # slot
    cv.rect(x + 110, y + 20, 52, 40, (255, 255, 255))         # ballot paper
    cv.line(x + 116, y + 52, x + 124, y + 30, (163, 18, 18), 3)
    cv.line(x + 124, y + 30, x + 156, y + 48, (163, 18, 18), 3)
    cv.circle(x + w - 52, y + 44, 22, (200, 40, 40))          # sun disc
    for k in range(12):
        import math
        a = k * math.pi / 6
        cv.line(x + w - 52 + int(24 * math.cos(a)), y + 44 + int(24 * math.sin(a)),
                x + w - 52 + int(30 * math.cos(a)), y + 44 + int(30 * math.sin(a)),
                (255, 255, 255), 2)
    cv.circle(x + w - 52, y + 44, 8, (31, 68, 120))
    chip(cv, ts, x + 8, y + h - 24, "33 JETS")


def scene_kunar(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (58, 52, 44))
    cv.rect(x, y + h - 30, w, 30, (38, 34, 28))
    cv.rect(x + 16, y + 58, 62, 44, (196, 178, 140))          # school
    cv.poly([(x + 10, y + 60), (x + 47, y + 34), (x + 84, y + 60)], (122, 30, 26))
    cv.rect(x + 40, y + 80, 14, 22, (70, 52, 36))
    cv.rect(x + 24, y + 66, 12, 10, (70, 52, 36))
    cv.rect(x + 58, y + 66, 12, 10, (70, 52, 36))
    cx, cy = x + w - 48, y + 42                                # blast burst
    for r, c in ((30, (232, 130, 30)), (22, (240, 180, 60)), (13, (250, 225, 130))):
        cv.circle(cx, cy, r, c)
    for dx, dy in ((-34, 18), (-20, 30), (26, 26), (34, 6)):
        cv.circle(cx + dx, cy + dy, 7, (120, 110, 100))
    chip(cv, ts, x + 8, y + h - 24, "7 DEAD")


def scene_victoria(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (120, 40, 44))
    cv.rect(x, y + h - 24, w, 24, (60, 30, 30))
    cv.rect(x + 18, y + 52, 96, 52, (238, 230, 214))          # parliament
    cv.poly([(x + 12, y + 54), (x + 66, y + 26), (x + 120, y + 54)], (176, 132, 40))
    for k in range(4):
        cv.rect(x + 26 + k * 22, y + 62, 10, 42, (120, 40, 44))
    cv.circle(x + 66, y + 22, 7, (255, 210, 90))
    cv.rect(x + w - 58, y + 30, 40, 52, (240, 235, 220))       # ballot box
    cv.rect(x + w - 58, y + 30, 40, 9, (31, 68, 120))
    cv.line(x + w - 52, y + 70, x + w - 44, y + 50, (163, 18, 18), 3)
    cv.line(x + w - 44, y + 50, x + w - 24, y + 66, (163, 18, 18), 3)
    chip(cv, ts, x + 8, y + h - 24, "12 YRS OVER")


def scene_drones(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (14, 18, 38))
    for sx, sy in ((18, 8), (52, 16), (96, 6), (130, 14), (160, 8)):
        cv.circle(x + sx, y + sy, 1, (255, 255, 255))
    cv.circle(x + w - 26, y + 12, 8, (240, 230, 200))          # moon
    base = y + h
    for k in range(5):                                          # skyline
        bh = int(h * (0.42 + 0.13 * (k % 3)))
        cv.rect(x + 6 + k * 36, base - bh, 28, bh, (34, 40, 66))
    for k in range(3):                                          # drones
        dx, dy = x + 30 + k * 52, y + int(h * 0.42) + (k % 2) * 8
        cv.rect(dx - 11, dy - 2, 22, 3, (200, 200, 200))
        cv.circle(dx - 11, dy, 3, (200, 200, 200))
        cv.circle(dx + 11, dy, 3, (200, 200, 200))
        cv.circle(dx, dy + 6, 2, (255, 120, 40))
    chip(cv, ts, x + 8, y + h - 24, "1,246 CLAIM")


def scene_myanmar(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (90, 70, 52))
    cv.rect(x, y + int(h * 0.78), w, h - int(h * 0.78), (52, 70, 40))
    bw, bh = int(w * 0.42), int(h * 0.42)
    bx, by = x + 12, y + int(h * 0.52)                          # school
    cv.rect(bx, by, bw, bh, (200, 182, 140))
    cv.poly([(bx - 4, by + 2), (bx + bw // 2, by - int(h * 0.22)),
             (bx + bw + 4, by + 2)], (140, 40, 30))
    cv.rect(bx + bw // 2 - 6, by + bh - 14, 12, 14, (80, 58, 38))
    px, py = x + w - 40, y + int(h * 0.24)                      # jet
    cv.poly([(px - 22, py), (px + 18, py - 5), (px + 25, py), (px + 18, py + 5)],
            (40, 40, 44))
    cv.poly([(px - 4, py - 3), (px + 2, py - 13), (px + 7, py - 3)], (40, 40, 44))
    cv.line(px - 22, py + 2, px - 38, py + 10, (220, 220, 210), 2)
    cv.circle(x + w - 26, y + int(h * 0.68), 8, (232, 130, 30))
    chip(cv, ts, x + 8, y + h - 24, "30 KILLED")


def scene_ship(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (28, 74, 108))
    cv.rect(x, y + int(h * 0.72), w, h - int(h * 0.72), (16, 52, 84))
    hx, hy = x + int(w * 0.62), y + int(h * 0.50)               # hull
    cv.rect(hx, hy, int(w * 0.34), int(h * 0.22), (60, 60, 64))
    cv.rect(hx, hy - int(h * 0.10), int(w * 0.34), int(h * 0.10), (150, 40, 36))
    cv.rect(hx + int(w * 0.26), hy - int(h * 0.24), int(w * 0.08), int(h * 0.14),
            (220, 220, 214))
    cv.line(x + int(w * 0.14), y + int(h * 0.18), x + int(w * 0.14), hy,
            (220, 220, 214), 2)
    ex, ey = x + w - 34, y + int(h * 0.20)                       # helicopter
    cv.ellipse(ex, ey, 13, 5, (30, 30, 34))
    cv.line(ex - 18, ey - 1, ex + 18, ey - 1, (30, 30, 34), 2)
    cv.line(ex + 13, ey, ex + 24, ey - 5, (30, 30, 34), 2)
    chip(cv, ts, x + 8, y + h - 24, "BLOCKADE")


def scene_netanyahu(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (52, 58, 84))
    cv.rect(x, y + int(h * 0.80), w, h - int(h * 0.80), (34, 38, 56))
    for k, col in enumerate(((150, 40, 36), (31, 68, 120))):    # two podiums
        bx = x + int(w * 0.12) + k * int(w * 0.44)
        pw = int(w * 0.26)
        cv.circle(bx + pw // 2, y + int(h * 0.24), 8, (232, 196, 160))
        cv.rect(bx + pw // 2 - 9, y + int(h * 0.34), 18, int(h * 0.12), (40, 40, 44))
        cv.rect(bx, y + int(h * 0.46), pw, h - int(h * 0.46) - 2, (226, 216, 196))
        cv.rect(bx, y + int(h * 0.46), pw, 6, col)
    cx = x + w // 2
    cv.rect(cx - 9, y + int(h * 0.08), 18, 10, (255, 255, 255))
    cv.line(cx - 6, y + int(h * 0.11), cx + 6, y + int(h * 0.11), (163, 18, 18), 2)
    cv.line(cx + 6, y + int(h * 0.16), cx - 6, y + int(h * 0.16), (163, 18, 18), 2)
    chip(cv, ts, x + 8, y + h - 24, "ROTATION")


def scene_riyadh(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (20, 26, 52))
    base = y + h
    for k in range(4):                                          # skyline
        bh = int(h * (0.44 + 0.14 * (k % 2)))
        cv.rect(x + 8 + k * 40, base - bh, 28, bh, (48, 56, 84))
    tx = x + int(w * 0.72)
    cv.rect(tx, y + int(h * 0.10), 8, int(h * 0.62), (48, 56, 84))
    cv.circle(tx + 4, y + int(h * 0.08), 4, (255, 210, 90))
    mx, my = x + int(w * 0.30), y + int(h * 0.30)               # missile + burst
    cv.line(mx, my + 16, mx + 20, my, (255, 170, 60), 3)
    cv.poly([(mx + 20, my - 3), (mx + 30, my), (mx + 20, my + 3)], (240, 240, 230))
    for r, c in ((12, (240, 170, 50)), (7, (250, 225, 130))):
        cv.circle(mx + 36, my - 1, r, c)
    chip(cv, ts, x + 8, y + h - 24, "SHOT DOWN")


def scene_gaza(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (150, 128, 96))
    cv.rect(x, y + int(h * 0.78), w, h - int(h * 0.78), (120, 96, 66))
    tx, ty = x + int(w * 0.10), y + int(h * 0.46)                # clinic tent
    tw = int(w * 0.42)
    cv.rect(tx, ty, tw, int(h * 0.32), (255, 255, 255))
    cv.poly([(tx - 5, ty + 2), (tx + tw // 2, ty - int(h * 0.22)),
             (tx + tw + 5, ty + 2)], (220, 60, 50))
    cv.rect(tx + tw // 2 - 3, ty + 2, 6, 12, (200, 40, 36))
    cv.rect(tx + tw // 2 - 7, ty + 6, 14, 4, (200, 40, 36))
    bx = x + int(w * 0.62)                                      # second building
    cv.rect(bx, y + int(h * 0.56), int(w * 0.26), int(h * 0.22), (210, 190, 150))
    cv.poly([(bx - 4, y + int(h * 0.58)), (bx + int(w * 0.13), y + int(h * 0.38)),
             (bx + int(w * 0.26) + 4, y + int(h * 0.58))], (150, 60, 44))
    for dx, dy in ((6, 10), (18, 4)):
        cv.circle(x + int(w * 0.70) + dx, y + int(h * 0.16) + dy, 4, (90, 86, 80))
    chip(cv, ts, x + 8, y + h - 24, "2 KILLED")


def scene_germany(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (36, 44, 66))
    cv.rect(x, y + int(h * 0.82), w, h - int(h * 0.82), (24, 30, 46))
    bx, by = x + int(w * 0.10), y + int(h * 0.46)               # Reichstag
    bw = int(w * 0.56)
    cv.rect(bx, by, bw, int(h * 0.36), (210, 198, 170))
    cv.ellipse(bx + bw // 2, by - int(h * 0.06), int(bw * 0.26), int(h * 0.14),
               (150, 180, 200))
    for k in range(5):
        cv.rect(bx + 6 + k * int(bw * 0.18), by + int(h * 0.10), 7, int(h * 0.26),
                (36, 44, 66))
    cx = x + int(w * 0.80)                                      # coin stack
    for k in range(3):
        cv.ellipse(cx, y + int(h * 0.30) + k * int(h * 0.10), 18, 5,
                   (255 - k * 20, 210 - k * 25, 90 - k * 20))
    chip(cv, ts, x + 8, y + h - 24, "\u20ac556BN")


def scene_spain(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (150, 40, 40))
    cv.rect(x, y + int(h * 0.80), w, h - int(h * 0.80), (120, 30, 30))
    bx, by = x + int(w * 0.08), y + int(h * 0.30)               # ballot box
    bw = int(w * 0.36)
    cv.rect(bx, by, bw, int(h * 0.50), (240, 235, 220))
    cv.rect(bx, by, bw, 6, (255, 200, 40))
    cv.rect(bx + bw // 2 - 6, by - 8, 12, 8, (240, 235, 220))
    cv.line(bx + 6, by + int(h * 0.40), bx + bw // 2 - 4, by + int(h * 0.16),
            (163, 18, 18), 3)
    cv.line(bx + bw // 2 - 4, by + int(h * 0.16), bx + bw - 8, by + int(h * 0.34),
            (163, 18, 18), 3)
    fx = x + int(w * 0.56)                                      # flag panel
    cv.rect(fx, y + int(h * 0.18), int(w * 0.32), int(h * 0.34), (255, 200, 40))
    cv.rect(fx, y + int(h * 0.30), int(w * 0.32), int(h * 0.10), (200, 40, 40))
    cv.circle(x + w - 24, y + int(h * 0.62), 10, (255, 255, 255))
    ts.draw(cv, "listb", x + w - 29, y + int(h * 0.56), "?", (163, 18, 18))
    chip(cv, ts, x + 8, y + h - 24, "VOTE SUNDAY")


def scene_kenya(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (70, 58, 44))
    cv.rect(x, y + int(h * 0.80), w, h - int(h * 0.80), (46, 38, 30))
    bx, by = x + int(w * 0.08), y + int(h * 0.52)               # court bench
    bw = int(w * 0.56)
    cv.rect(bx, by, bw, int(h * 0.28), (150, 116, 78))
    cv.rect(bx, by, bw, 5, (90, 66, 40))
    cv.circle(x + int(w * 0.36), y + int(h * 0.30), 9, (232, 196, 160))
    cv.rect(x + int(w * 0.36) - 11, y + int(h * 0.40), 22, int(h * 0.12), (30, 30, 34))
    gx = x + int(w * 0.70)                                      # gavel
    cv.rect(gx, y + int(h * 0.22), 26, 14, (226, 216, 196))
    cv.line(gx + 4, y + int(h * 0.36), gx + 22, y + int(h * 0.14), (90, 66, 40), 4)
    cv.rect(gx - 4, y + int(h * 0.16), 30, 7, (90, 66, 40))
    for k in range(3):
        cv.circle(x + int(w * 0.14) + k * 9, y + int(h * 0.14), 2, (255, 210, 90))
    chip(cv, ts, x + 8, y + h - 24, "123 DEAD")


def scene_uganda(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (30, 90, 70))
    cv.rect(x, y + int(h * 0.80), w, h - int(h * 0.80), (20, 60, 46))
    vx, vy = x + int(w * 0.12), y + int(h * 0.34)               # vial
    cv.rect(vx, vy, 24, int(h * 0.42), (240, 240, 235))
    cv.rect(vx + 4, vy - 8, 16, 8, (120, 140, 170))
    cv.rect(vx + 6, vy + int(h * 0.16), 12, int(h * 0.20), (120, 200, 140))
    sx, sy = x + int(w * 0.52), y + int(h * 0.26)               # syringe
    cv.line(sx, sy, sx + 34, sy + 34, (220, 220, 214), 4)
    cv.line(sx + 34, sy + 34, sx + 44, sy + 44, (200, 200, 200), 2)
    cv.rect(sx - 6, sy - 11, 18, 8, (200, 60, 50))
    cv.circle(x + w - 26, y + int(h * 0.62), 9, (255, 210, 90))
    cv.circle(x + w - 26, y + int(h * 0.62), 4, (240, 240, 235))
    chip(cv, ts, x + 8, y + h - 24, "1ST mRNA")


SCENES = {
    "taiwan": scene_taiwan, "kunar": scene_kunar, "victoria": scene_victoria,
    "drones": scene_drones, "myanmar": scene_myanmar, "ship": scene_ship,
    "netanyahu": scene_netanyahu, "riyadh": scene_riyadh, "gaza": scene_gaza,
    "germany": scene_germany, "spain": scene_spain, "kenya": scene_kenya,
    "uganda": scene_uganda,
}


# ---------------------------------------------------------------- data
HEROES = [
    ("taiwan",
     "TAIWAN VOTES AS CHINA SENDS WARPLANES",
     "KMT holds Taipei; the DPP nearly doubles its seats. China flew "
     "33 warplanes.",
     "CONFIRMED - REUTERS", "TAIPEI"),
    ("kunar",
     "BLAST BESIDE AFGHAN SCHOOL KILLS 7",
     "Mining explosives blew up beside a school in Asadabad; about 100 "
     "hurt, mostly children.",
     "CONFIRMED - AP", "ASADABAD"),
    ("victoria",
     "LABOR LOSES VICTORIA AFTER 12 YEARS",
     "Carroll concedes, losing his own seat. Jess Wilson is the first "
     "woman to win the premiership.",
     "CONFIRMED - GUARDIAN", "MELBOURNE"),
]

FEATURED = [
    ("drones",
     "RUSSIA: 1,246 DRONES DOWNED",
     "Kyiv offers a Black Sea ceasefire; Moscow silent.",
     "CLAIM - REUTERS", "KYIV"),
    ("myanmar",
     "MYANMAR STRIKE KILLS 30 AT SCHOOL",
     "Jets hit a school in Magway; children among the dead.",
     "REPORTED - REUTERS", "MAGWAY"),
    ("ship",
     "US DISABLES SHIP IN IRAN BLOCKADE",
     "US strikes the Pacific Archer in the Gulf of Oman.",
     "CONFIRMED - CBS", "GULF OF OMAN"),
    ("netanyahu",
     "EISENKOT OFFERED FIRST TURN",
     "Netanyahu offers Eisenkot a rotating premiership.",
     "REPORTED - REUTERS", "JERUSALEM"),
    ("riyadh",
     "MISSILE AT RIYADH SHOT DOWN",
     "Saudi defences down a Houthi missile over Riyadh.",
     "CONFIRMED - AL JAZEERA", "RIYADH"),
    ("gaza",
     "ISRAELI STRIKE KILLS TWO MSF",
     "Army confirms the strike and calls the men Hamas.",
     "CONFIRMED - BBC", "GAZA CITY"),
    ("germany",
     "GERMANY PASSES 556BN BUDGET",
     "The Bundestag backs record 2027 spending, 317 to 260.",
     "CONFIRMED - REUTERS", "BERLIN"),
    ("spain",
     "SPAIN VOTES SUNDAY",
     "Final polls put the People's Party first, Vox third.",
     "REPORTED - GUARDIAN", "MADRID"),
    ("kenya",
     "CULT LEADER GUILTY OVER 123",
     "Kenya convicts Paul Mackenzie over Shakahola.",
     "CONFIRMED - BBC", "MALINDI"),
    ("uganda",
     "UGANDA STARTS FIRST mRNA TRIAL",
     "Africa's first Bundibugyo Ebola mRNA vaccine trial.",
     "CONFIRMED - AL JAZEERA", "ENTEBBE"),
]

# (bold lead, rest of the line)
ALSO = [
    ("EU BUDGET TALKS FAIL", "leaders deadlocked over Ukraine loans; talks resume in December."),
    ("UK ENERGY BILLS +26%", "January rise blamed on a gas surge after the war in Iran."),
    ("WALL ST REBOUNDS", "S&P 500 gains 1.6%; Black Friday online sales hit $13.1bn."),
    ("OIL NEAR $91", "Brent holds high as Houthi attacks tighten supply in the Red Sea."),
    ("ZELENSKY: 'STRANGE'", "Trump calling Putin a friend is strange, he tells the BBC."),
    ("LIBYA SHIP STRIKE", "Zelensky says sinking a Russian warship was not coordinated with allies."),
    ("FALKLANDS OIL", "Tribunal rejects Argentina's bid to halt drilling, 18 votes to 3."),
    ("FRANCE MARCHES", "Turnout falls sharply; 44,500 protest over prices and women's safety."),
    ("TIRANA TURNS VIOLENT", "Students clash with police demanding PM Rama resign."),
    ("GREECE RESCUES 1,000", "Two migrants dead off Gavdos; 41 pulled from the sea in one day."),
    ("PERU HELICOPTER CRASH", "Eight killed on a rescue mission in the VRAEM valley; pilot survives."),
    ("EL NINO FLOODS", "Ecuador counts 34 dead and 47,000 affected; Peru's Piura floods too."),
    ("UK PENSIONS HACKED", "Work and pensions department confirms a cyber-attack; services still down."),
    ("US AIR FORCE CLOUD", "Reuters reports an intrusion at Cloud One; the military denies issues."),
    ("WLFI TOKEN -50%", "Trump family-backed crypto token plunges overnight."),
    ("INDIA SEATS BILL", "Modi revives the delimitation bill; the opposition INDIA bloc vows to fight it."),
    ("BRAZIL'S NEW MINISTER", "Lula names banker Trabuco finance chief; the real slips 1.65%."),
    ("ESTONIA CLOSES BORDER", "All five Russia crossings shut from 1 December; NATO jets scrambled."),
    ("VENEZUELA OPENS UP", "Law barring opposition from office to be repealed; Gonzalez to return."),
    ("TURKEY DETENTIONS", "Nine held in a third wave of the Halk TV press probe."),
    ("UGANDA PULLS TROOPS", "Army to leave Lubero in DR Congo after a row over militia attacks."),
    ("GUINEA-BISSAU DELAY", "Junta pushes elections to 2028, two years after seizing power."),
    ("UK MIGRATION 77,000", "Net migration falls 60%, the lowest in about 30 years."),
    ("S&P WARNS FRANCE", "Outlook cut to negative; the A+ rating is kept for now."),
    ("MALININ'S RECORD", "114.81 in the short program at the NHK Trophy, a world best."),
    ("RUSSELL ON POLE", "Mercedes lock out the front row for the Qatar Grand Prix."),
    ("UNITED HUMBLED 4-0", "Brentford rout Pochettino's men on his Old Trafford debut."),
]

NUMBERS = [
    ("1,246", "DRONES DOWNED"),
    ("33", "WARPLANES NEAR TAIWAN"),
    ("12 YRS", "LABOR RULE ENDS"),
    ("\u20ac556BN", "GERMAN BUDGET"),
    ("123", "CULT DEATHS"),
    ("$13.1BN", "BLACK FRIDAY SALES"),
]

REGIONS = "ASIA-PACIFIC 5  -  MIDDLE EAST 5  -  EUROPE 15  -  AFRICA 4  -  AMERICAS 8  -  SPORT 3"

TIMELINE = [
    ("01:40", "Russia says 1,246 drones downed"),
    ("05:30", "Blast beside a school in Kunar reported"),
    ("08:00", "Taiwan polls close; the count begins"),
    ("12:00", "Carroll concedes defeat in Victoria"),
    ("14:00", "Taipei: Chiang Wan-an re-elected mayor"),
    ("19:30", "Houthi missile over Riyadh intercepted"),
]

DATE_CHECK = [
    ("OPENAI v APPLE", "countersuit filed Fri 27 Nov, not today"),
    ("CANADA BILL 21", "top court ruled Fri 27 Nov"),
    ("NORSE ATLANTIC", "airline filed for bankruptcy Fri 27 Nov"),
    ("ARGENTINA", "Congress barred money-printing Thu 26 Nov"),
    ("US STORMS", "700,000 lost power Fri 27 Nov"),
]

# (name, lon, lat) for the 13 featured pins, in story order
PINS = [
    ("TAIPEI", 121.6, 25.0), ("ASADABAD", 71.1, 34.9), ("MELBOURNE", 145.0, -37.8),
    ("KYIV", 30.5, 50.5), ("MAGWAY", 95.0, 20.1), ("GULF OF OMAN", 59.0, 24.0),
    ("JERUSALEM", 35.2, 31.8), ("RIYADH", 46.7, 24.6), ("GAZA CITY", 34.5, 31.5),
    ("BERLIN", 13.4, 52.5), ("MADRID", -3.7, 40.4), ("MALINDI", 40.1, -3.2),
    ("ENTEBBE", 32.5, 0.0),
]

# Rough continent outlines (lon, lat) for the schematic map.
CONTINENTS = [
    [(-168, 66), (-140, 70), (-120, 72), (-95, 80), (-75, 73), (-60, 62),
     (-55, 47), (-70, 42), (-75, 35), (-80, 26), (-90, 21), (-97, 16),
     (-105, 20), (-117, 33), (-125, 40), (-125, 49), (-150, 60), (-168, 66)],
    [(-78, 7), (-60, 9), (-50, 5), (-35, -8), (-40, -20), (-48, -28),
     (-58, -35), (-70, -40), (-73, -50), (-68, -55), (-73, -35), (-80, -5),
     (-78, 7)],
    [(-10, 37), (-9, 43), (-2, 48), (0, 51), (5, 53), (8, 57), (12, 56),
     (18, 56), (21, 55), (24, 60), (30, 70), (40, 68), (45, 60), (40, 50),
     (35, 45), (30, 42), (27, 40), (22, 37), (15, 38), (8, 39), (3, 42),
     (-2, 37), (-10, 37)],
    [(35, 32), (43, 12), (51, 12), (55, 17), (58, 22), (60, 25), (57, 27),
     (50, 29), (48, 30), (44, 29), (39, 21), (35, 28), (32, 31), (35, 32)],
    [(35, 31), (30, 30), (25, 32), (20, 32), (15, 28), (10, 30), (10, 35),
     (19, 32), (25, 32), (30, 36), (35, 31)],
    [(68, 24), (72, 20), (77, 8), (80, 7), (85, 19), (89, 22), (92, 21),
     (94, 17), (98, 10), (100, 8), (103, 2), (105, 9), (109, 13), (108, 18),
     (106, 21), (110, 21), (116, 23), (120, 28), (122, 32), (122, 40),
     (127, 40), (130, 42), (135, 44), (140, 46), (142, 50), (142, 59),
     (155, 60), (160, 62), (170, 66), (178, 65), (170, 60), (160, 55),
     (150, 59), (140, 60), (135, 55), (130, 50), (125, 45), (120, 40),
     (115, 35), (110, 30), (105, 25), (100, 20), (95, 15), (90, 10),
     (85, 15), (80, 20), (75, 25), (70, 28), (68, 24)],
    [(113, -22), (114, -30), (115, -35), (120, -34), (125, -33), (130, -32),
     (135, -35), (140, -38), (145, -38), (150, -37), (153, -27), (150, -22),
     (146, -19), (142, -11), (137, -12), (132, -12), (126, -14), (122, -17),
     (118, -20), (113, -22)],
]


# ---------------------------------------------------------------- layout
def draw_map(cv, ts, x, y, w, h):
    cv.rect(x, y, w, h, (232, 226, 205))
    cv.border(x, y, w, h, LINE, 1)
    ts.draw(cv, "stamp", x + 6, y + 5, "THE WORLD - 13 STORIES", INK)
    mx, my, mw, mh = x + 6, y + 20, w - 12, h - 26
    def proj(lon, lat):
        px = mx + (lon + 170.0) / 360.0 * mw
        py = my + (75.0 - lat) / 125.0 * mh
        return (int(px), int(py))
    for poly in CONTINENTS:
        cv.poly([proj(lon, lat) for lon, lat in poly], (196, 182, 148))
    NUDGE = {4: (12, -10), 6: (-12, 10), 7: (-14, -10), 8: (14, 12), 9: (14, -2)}
    for i, (name, lon, lat) in enumerate(PINS, 1):
        px, py = proj(lon, lat)
        dx, dy = NUDGE.get(i, (0, 0))
        px, py = px + dx, py + dy
        cv.circle(px, py, 7, RED)
        cv.disc_outline(px, py, 7, (255, 255, 255), 1)
        ts.draw(cv, "tiny", px - 3, py - 6, str(i), (255, 255, 255))


def render():
    here = os.path.dirname(os.path.abspath(__file__))
    atlas = Atlas(os.path.join(here, "atlas.bin"))
    ts = Typeset(atlas)
    cv = Canvas(W, H, PAPER)
    M = 22
    CW = W - 2 * M

    # ---- masthead
    cv.hline(M, 8, CW, INK, 2)
    cv.hline(M, 12, CW, INK, 1)
    ts.draw_c(cv, "mast", W // 2, 16, "THE WORLD TODAY", INK)
    ts.draw_c(cv, "date", W // 2, 72, "SATURDAY, 28 NOVEMBER 2026", INK)
    ts.draw_c(cv, "sub", W // 2, 112,
              "Taiwan votes  -  School blast in Kunar  -  Labor loses Victoria after 12 years",
              RED)
    cv.hline(M, 134, CW, INK, 2)
    cv.hline(M, 138, CW, INK, 1)

    # ---- numbers bar
    cell = CW // 6
    for i, (num, label) in enumerate(NUMBERS):
        cx = M + i * cell
        ts.draw_c(cv, "num", cx + cell // 2, 144, num, DARKRED)
        ts.draw_c(cv, "tiny", cx + cell // 2, 176, label, MUTED)
        if i:
            cv.vline(cx, 146, 40, LINE, 1)
    cv.hline(M, 192, CW, INK, 1)

    # ---- heroes
    hw = 322
    hx0 = [M, M + hw + 7, M + 2 * (hw + 7)]
    hy, hh = 198, 252
    for k, (key, head, deck, stamp, place) in enumerate(HEROES):
        x = hx0[k]
        cv.border(x, hy, hw, hh, LINE, 1)
        SCENES[key](cv, ts, x + 1, hy + 1, hw - 2, 140)
        y = hy + 146
        y = ts.block(cv, "hero", x + 8, y, head, hw - 16, INK, 25, 2)
        ts.block(cv, "deck", x + 8, y + 2, deck, hw - 16, INK, 15, 2)
        ts.draw(cv, "stamp", x + 8, hy + hh - 15, stamp, DARKRED)
        ts.draw(cv, "stamp", x + hw - 8 - ts.w("stamp", place), hy + hh - 15,
                place, MUTED)

    # ---- featured, 2 rows x 5
    fw, fh = 192, 138
    fx0 = [M + i * (fw + 5) for i in range(5)]
    fy0 = [456, 598]
    for idx, (key, head, deck, stamp, place) in enumerate(FEATURED):
        row, col = divmod(idx, 5)
        x, y = fx0[col], fy0[row]
        cv.border(x, y, fw, fh, LINE, 1)
        SCENES[key](cv, ts, x + 1, y + 1, fw - 2, 52)
        yy = ts.block(cv, "feat", x + 7, y + 55, head, fw - 14, INK, 18, 2)
        ts.block(cv, "deck", x + 7, yy + 1, deck, fw - 14, MUTED, 14, 2)
        ts.draw(cv, "stamp", x + 7, y + fh - 12, stamp, DARKRED)

    # ---- region bar
    ts.draw_c(cv, "listb", W // 2, 742, REGIONS, INK)
    cv.hline(M, 762, CW, INK, 1)

    # ---- also list: 3 columns x 9 rows
    ts.draw(cv, "feat", M, 770, "ALSO ON SATURDAY 28 NOVEMBER", INK)
    ts.draw(cv, "stamp", W - M - ts.w("stamp", "27 MORE STORIES"), 774,
            "27 MORE STORIES", MUTED)
    colw = (CW - 2 * 14) // 3
    for idx, (lead, rest) in enumerate(ALSO):
        col, row = divmod(idx, 9)
        x = M + col * (colw + 14)
        y = 792 + row * 13
        lw = ts.w("listb", lead + " ")
        ts.draw(cv, "listb", x, y, lead + " ", INK)
        ts.draw(cv, "deck", x + int(lw), y,
                ts.trunc("deck", rest, colw - lw), MUTED)

    # ---- bottom band: map / timeline / date check
    by, bh = 915, 91
    draw_map(cv, ts, M, by, 364, bh)
    tx = M + 364 + 6
    cv.rect(tx, by, 264, bh, PAPER2)
    cv.border(tx, by, 264, bh, LINE, 1)
    ts.draw(cv, "stamp", tx + 6, by + 5, "THE DAY IN UTC", INK)
    for i, (t, txt) in enumerate(TIMELINE):
        yy = by + 22 + i * 12
        ts.draw(cv, "listb", tx + 6, yy, t, DARKRED)
        ts.draw(cv, "small", tx + 44, yy, txt, INK)
    dx = tx + 264 + 6
    dw = W - M - dx
    cv.rect(dx, by, dw, bh, (250, 244, 232))
    cv.border(dx, by, dw, bh, RED, 1)
    ts.draw(cv, "stamp", dx + 6, by + 5, "DATE CHECK - LEFT OUT ON PURPOSE", RED)
    for i, (lead, rest) in enumerate(DATE_CHECK):
        yy = by + 22 + i * 14
        ts.draw(cv, "listb", dx + 6, yy, lead + " ", INK)
        lw = ts.w("listb", lead + " ")
        ts.draw(cv, "small", dx + 6 + int(lw), yy, rest, MUTED)

    # ---- footer
    ts.draw_c(cv, "small", W // 2, 1011,
              "Sources: Reuters, AP, BBC, Al Jazeera, The Guardian, France 24, CBS, NPR. "
              "All drawings original. Every story happened or was first reported on 28 November 2026.",
              MUTED)
    return cv


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "out")
    os.makedirs(out_dir, exist_ok=True)
    cv = render()
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, cv)
    print("wrote", path, size, "bytes", cv.w, "x", cv.h)
    # also drop a copy next to main.py for the repo
    here = os.path.dirname(os.path.abspath(__file__))
    write_png(os.path.join(here, "entry.png"), cv)


if __name__ == "__main__":
    main()
