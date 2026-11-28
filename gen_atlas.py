"""Build atlas.bin: a 1-bit-ish grayscale glyph atlas from system Noto Serif.

My own format (ATLAS1):
  magic b"ATLAS1", u32 nfonts
  per font: u8 namelen, name bytes, u16 px, u16 nchars
  per char: u32 codepoint, i16 xoff, i16 yoff, u16 w, u16 h, u16 adv64, u32 off, u32 len
  then concatenated raw grayscale bitmap bytes (one byte per pixel, row-major).
xoff/yoff: bitmap origin relative to the pen baseline (yoff is negative above baseline).
adv64: advance width in 1/64 px.
Only ASCII 32..126 plus a few punctuation codepoints.
"""
import struct, sys
from PIL import Image, ImageDraw, ImageFont

FONTS = [
    ("mast",  "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 52),
    ("date",  "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 36),
    ("num",   "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 30),
    ("hero",  "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 22),
    ("feat",  "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 16),
    ("deck",  "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf", 13),
    ("listb", "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 13),
    ("sub",   "/usr/share/fonts/truetype/noto/NotoSerif-Italic.ttf", 16),
    ("stamp", "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 11),
    ("small", "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf", 11),
    ("tiny",  "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf", 10),
]

CHARS = [chr(c) for c in range(32, 127)] + [
    "\u2014", "\u2013", "\u00b7", "\u2018", "\u2019", "\u201c", "\u201d",
    "\u20ac", "\u2026", "\u00d7", "\u00b0",
]

def build():
    out = bytearray()
    out += b"ATLAS1"
    out += struct.pack(">I", len(FONTS))
    blob = bytearray()
    for name, path, px in FONTS:
        font = ImageFont.truetype(path, px)
        recs = []
        for ch in CHARS:
            # render on a generous canvas, crop to ink bbox
            img = Image.new("L", (px * 3, px * 3), 0)
            d = ImageDraw.Draw(img)
            d.text((px, px), ch, font=font, fill=255)
            bbox = img.getbbox()
            adv = font.getlength(ch)
            if bbox is None:
                recs.append((ord(ch), 0, 0, 0, 0, int(round(adv * 64)), 0, 0))
                continue
            x0, y0, x1, y1 = bbox
            w, h = x1 - x0, y1 - y0
            crop = img.crop(bbox)
            data = crop.tobytes()
            off = len(blob)
            blob += data
            # pen origin is at (px, px); baseline is at py = px + font.getmetrics()[0]
            asc, _desc = font.getmetrics()
            baseline_y = px + asc
            recs.append((ord(ch), x0 - px, y0 - baseline_y, w, h,
                         int(round(adv * 64)), off, len(data)))
        nb = name.encode("ascii")
        asc, _d = ImageFont.truetype(path, px).getmetrics()
        out += struct.pack(">B", len(nb)) + nb
        out += struct.pack(">HHH", px, asc, len(recs))
        for (cp, xo, yo, w, h, adv, off, ln) in recs:
            out += struct.pack(">IhhHHHII", cp, xo, yo, w, h, adv, off, ln)
    out += blob
    return bytes(out)

if __name__ == "__main__":
    data = build()
    open("atlas.bin", "wb").write(data)
    print("atlas.bin bytes:", len(data))
