#!/usr/bin/env python3
"""Lead: 32-col re-layout preview for the NES title + HUD (design check only).

Draws the real Atari mode-2 text (1:1 8x8 glyphs from the $2000 charset) on
the 32-column NES grid so the layout can be judged before any code change.
Usage: python lead_probe_out/layout_sim.py [outdir]
"""
from __future__ import annotations
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
sys.path.insert(0, str(ROOT / "tools"))
import atari_dlkit as K  # noqa: E402
from analyse_display import reconstruct, row_buffer  # noqa: E402

CS2 = K.img_slice(K.load_image(), 0x2000, 0x400)
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "lead_probe_out"


def row_codes(scen, frame, rows):
    trace = ROOT / "tests" / "data" / f"atari_trace_{scen}.json"
    d, regions = reconstruct(trace, frame)
    live = K.build_row_table(regions["disp"])
    seq = K.row_lms_sequence(live)
    out = {}
    for r in rows:
        src = (r + 1) % 27
        lms = seq[src]
        buf, off = row_buffer(regions, lms)
        out[r] = list(buf[off:off + 40])
    return out


class Canvas:
    def __init__(self, w=256, h=216, bg=(0, 0, 0)):
        self.w, self.h = w, h
        self.im = Image.new("RGB", (w, h), bg)

    def draw(self, x0, y0, codes, fg, bg, inv=False):
        x = x0
        for c in codes:
            code = (c | 0x80) if inv else c
            g = code & 0x7F
            iv = code & 0x80
            for ly in range(8):
                gb = CS2[g * 8 + ly]
                for lx in range(8):
                    on = 1 if (gb >> (7 - lx)) & 1 else 0
                    if iv:
                        on = 1 - on
                    gx, gy = x * 8 + lx, y0 * 8 + ly
                    if 0 <= gx < self.w and 0 <= gy < self.h:
                        self.im.putpixel((gx, gy), fg if on else bg)
            x += 1

    def fill(self, x0, y0, n, c):
        for gy in range(y0 * 8, y0 * 8 + 8):
            for gx in range(x0 * 8, x0 * 8 + 8 * n):
                if 0 <= gx < self.w and 0 <= gy < self.h:
                    self.im.putpixel((gx, gy), c)


FONT = [0x10 + 0 * 2 for _ in range(0)]


def ascii_codes(text, inv=False):
    """ASCII text -> screen codes ($20 offset), blanks -> 0."""
    out = []
    for ch in text:
        out.append(0 if ch == " " else (ord(ch) - 0x20) | (0x80 if inv else 0))
    return out


def centred(x):
    return (32 - x) // 2


def title_preview(title_codes):
    W, H = 256, 216
    DARK = (0x00, 0x6E, 0xC5)      # Atari $96 (rows 12-15)
    LIGHT = (0x2A, 0x88, 0xE0)     # Atari $98 (rows 16+)
    FG = (0x00, 0x0E, 0x4D)        # Atari $90 text
    cv = Canvas(bg=DARK)
    cv.fill(0, 16, 32, LIGHT)      # rows 16..26 light band (simplified)

    # --- Atari text pieces (runtime text, 1:1 glyphs) ---
    sea = "SEAWOLF II"
    lvl = "LEVEL:"
    epyx = "(C)(P) 1983 EPYX"
    bally = "(C)(P) 1983 BALLY/MIDWAY"

    # --- proposed 32-col layout ---
    # rows 12-13: LEVEL: / rank value on the left; title centred on row 12
    cv.draw(2, 12, ascii_codes(lvl), FG, DARK)
    cv.draw(2, 13, ascii_codes("ADMIRAL"), FG, DARK)
    cv.draw(centred(len(sea)), 12, ascii_codes(sea), FG, DARK)
    # HIGH SCORE block centred on rows 14-15
    cv.draw(centred(10), 14, ascii_codes("HIGH SCORE"), FG, DARK)
    cv.draw(centred(10), 15, ascii_codes("000000"), FG, DARK)
    # EPYX line: row 15 is taken by HIGH SCORE value -> put EPYX on row 15? no:
    # rows 12/13 title block, 14 HIGH SCORE, 15 value, 16 EPYX, 17 BALLY
    cv.draw(centred(len(epyx)), 16, ascii_codes(epyx), FG, LIGHT)
    cv.draw(centred(len(bally)), 17, ascii_codes(bally), FG, LIGHT)
    p = OUT / "layout_title_sim.png"
    cv.im.save(p)
    print("wrote", p)


def title_preview_b(title_codes):
    """Variant B: keep EPYX on the dark band (row 15) like the Atari, HIGH
    SCORE block rows 12-13 right of centre, title rows 12-13."""
    W, H = 256, 216
    DARK = (0x00, 0x6E, 0xC5)
    LIGHT = (0x2A, 0x88, 0xE0)
    FG = (0x00, 0x0E, 0x4D)
    cv = Canvas(bg=DARK)
    cv.fill(0, 16, 32, LIGHT)
    sea = "SEAWOLF II"
    epyx = "(C)(P) 1983 EPYX"
    bally = "(C)(P) 1983 BALLY/MIDWAY"
    # row 12: LEVEL: at 1-6, title centred 11-20, HIGH SCORE at 22-30
    cv.draw(1, 12, ascii_codes("LEVEL:"), FG, DARK)
    cv.draw(123, 12, ascii_codes(sea), FG, DARK)
    cv.draw(23, 12, ascii_codes("HIGH SCORE"), FG, DARK)
    # row 13: ADMIRAL at 1-7, HIGH SCORE value centred under it (23-28)
    cv.draw(1, 13, ascii_codes("ADMIRAL"), FG, DARK)
    cv.draw(23, 13, ascii_codes("000000"), FG, DARK)
    # row 15: EPYX centred on dark band (Atari row 15)
    cv.draw(centred(len(epyx)), 15, ascii_codes(epyx), FG, DARK)
    # row 17: BALLY centred on light band (Atari row 17)
    cv.draw(centred(len(bally)), 17, ascii_codes(bally), FG, LIGHT)
    p = OUT / "layout_title_sim_b.png"
    cv.im.save(p)
    print("wrote", p)


def hud_preview():
    W, H = 256, 216
    DARK = (0x00, 0x0E, 0x4D)      # inverse fill (Atari $90 = dark blue)
    BG = (0x00, 0x6E, 0xC5)        # sea row bg (Atari $96)
    INV = BG                        # inverse-video glyph colour = bg colour
    cv = Canvas(bg=BG)
    # inverse label block: fill DARK, draw glyph as background colour
    def inv_block(x, row, codes):
        cv.fill(x, row, len(codes), DARK)
        cv.draw(x, row, codes, INV, DARK)
    # proposed HUD rows 24/25
    # row 24:  SCORE (1-6)  TIME (13-18)  SCORE (25-30)   [pads: x=?]
    lbl_s = [0xB3, 0xA3, 0xAF, 0xB2, 0xA5]          # SCORE inverse codes
    lbl_t = [0xB4, 0xA9, 0xAD, 0xA5]                # TIME inverse codes
    inv_block(1, 24, lbl_s)
    inv_block(13, 24, lbl_t)
    inv_block(25, 24, lbl_s)
    # row 25: P0 score (1-6), pips (8-11), timer (13-16), pips (19-22), P1 score (25-30)
    cv.fill(1, 25, 6, DARK)
    cv.draw(1, 25, ascii_codes("000000"), INV, DARK)
    for i in range(4):
        cv.draw(8 + i, 25, [0x01], DARK, BG)
    cv.fill(13, 25, 2, DARK)
    cv.draw(13, 25, ascii_codes("99"), INV, DARK)
    for i in range(4):
        cv.draw(19 + i, 25, [0x01], DARK, BG)
    cv.fill(25, 25, 6, DARK)
    cv.draw(25, 25, ascii_codes("000000"), INV, DARK)
    p = OUT / "layout_hud_sim.png"
    cv.im.save(p)
    print("wrote", p)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    tc = row_codes("title_attract", 1, list(range(11, 19)))
    title_preview(tc)
    title_preview_b(tc)
    hud_preview()
