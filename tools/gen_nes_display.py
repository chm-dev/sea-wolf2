#!/usr/bin/env python3
"""Stage 3: convert a golden Atari display state into NES scene data.

Decodes one frame of a golden trace (tests/data/atari_trace_<scenario>.json)
with its per-frame display-model state (docs/display_model_state.json) to a
320x216 GTIA image, resamples to the NES 256x216 geometry (picture rows 0.8x
horizontal per gate G1, text rows 1:1 fitted into 32 columns), packs it into
NES CHR tiles / nametable / 16x16 attribute cells / 4 BG palettes, and builds
the initial OAM (shadow) table for the recovered PMG set.

Emits src/nes/gfx_display_<name>.{c,h} and build/stage3/<name>_report.json.

usage: python tools/gen_nes_display.py <scenario> <frame> --name title
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import atari_dlkit as K  # noqa: E402
from analyse_display import decode_frame, load_scenario, reconstruct  # noqa: E402

IMAGE = K.load_image()
CS2 = IMAGE[0x2000 - 0x0400: 0x2400 - 0x0400]     # mode-2 charset ($2000)

# GTIA value -> RGB, shared with the decoder (single source of truth).
from analyse_display import CMAP  # noqa: E402

# Measured Mesen default master palette (2026-12-16, read back via
# mesen_get_palette after writing indices 0x00..0x3F into palette RAM; index =
# $3F-digit low 6 bits).  This is what the emulator actually renders, unlike
# the older "common 64-entry NES palette" table this file and render_scene.py
# used to carry (e.g. index 0x18 is (107,109,0), 0x17 is (153,78,0),
# 0x1C is (0,124,141), 0x26 is (254,129,112)).  tools/render_scene.py and
# tests/nes_title_pixels.mjs carry the same measured table.
MESEN_PAL = [
    (0x66, 0x66, 0x66), (0x00, 0x2A, 0x88), (0x14, 0x12, 0xA7), (0x3B, 0x00, 0xA4),
    (0x5C, 0x00, 0x7E), (0x6E, 0x00, 0x40), (0x6C, 0x06, 0x00), (0x56, 0x1D, 0x00),
    (0x33, 0x35, 0x00), (0x0B, 0x48, 0x00), (0x00, 0x52, 0x00), (0x00, 0x4F, 0x08),
    (0x00, 0x40, 0x4D), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xAD, 0xAD, 0xAD), (0x15, 0x5F, 0xD9), (0x42, 0x40, 0xFF), (0x75, 0x27, 0xFE),
    (0xA0, 0x1A, 0xCC), (0xB7, 0x1E, 0x7B), (0xB5, 0x31, 0x20), (0x99, 0x4E, 0x00),
    (0x6B, 0x6D, 0x00), (0x38, 0x87, 0x00), (0x0C, 0x93, 0x00), (0x00, 0x8F, 0x32),
    (0x00, 0x7C, 0x8D), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xFF, 0xFE, 0xFF), (0x64, 0xB0, 0xFF), (0x92, 0x90, 0xFF), (0xC6, 0x76, 0xFF),
    (0xF3, 0x6A, 0xFF), (0xFE, 0x6E, 0xCC), (0xFE, 0x81, 0x70), (0xEA, 0x9E, 0x22),
    (0xBC, 0xBE, 0x00), (0x88, 0xD8, 0x00), (0x5C, 0xE4, 0x30), (0x45, 0xE0, 0x82),
    (0x48, 0xCD, 0xDE), (0x4F, 0x4F, 0x4F), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xFF, 0xFE, 0xFF), (0xC0, 0xDF, 0xFF), (0xD3, 0xD2, 0xFF), (0xE8, 0xC8, 0xFF),
    (0xFB, 0xC2, 0xFF), (0xFE, 0xC4, 0xEA), (0xFE, 0xCC, 0xC5), (0xF7, 0xD8, 0xA5),
    (0xE4, 0xE5, 0x94), (0xCF, 0xEF, 0x96), (0xBD, 0xF4, 0xAB), (0xB3, 0xF3, 0xCC),
    (0xB5, 0xEB, 0xF2), (0xB8, 0xB8, 0xB8), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
]

# Explicit GTIA -> NES palette-RAM index map (user-approved allocation,
# 2026-12-16 20:55; lead-measured against the Mesen master palette):
#   water 0x94/0x96/0x98 -> 0x01/0x11/0x21 (three distinct blues; 0x98 is the
#   universal backdrop 0x21), all sky 0x36/0x38/0x3A/0x3C -> one orange 0x17
#   (the user approved collapsing the sky to a single orange to keep the water
#   gradient), hills 0xC4 -> 0x0A, clouds 0x0C -> 0x3D, gold 0x2A -> 0x27,
#   grey 0x04 -> 0x2D, brown 0x24 -> 0x07 (kept distinct, NOT merged into the
#   sky 0x17), black 0x00 -> 0x0D (shared with HUD ink).  The Atari sun/horizon
#   0x2E now also maps to 0x27 (user 2026-12-16: the horizon yellow becomes
#   the right boat's light orange; NES 0x38 is no longer used), leaving 10
#   distinct NES colours incl. the backdrop (9 non-backdrop).  Any other GTIA
#   colour falls back to the nearest entry in the measured Mesen table.
GTIA_TO_NES = {
    0x94: 0x01, 0x96: 0x11, 0x98: 0x21,
    0x36: 0x17, 0x38: 0x17, 0x3A: 0x17, 0x3C: 0x17,
    0xC4: 0x0A, 0x2E: 0x27, 0x0C: 0x3D, 0x2A: 0x27,
    0x04: 0x2D, 0x00: 0x0D, 0x24: 0x07,
}
BACKDROP = 0x21                 # universal backdrop $3F00 = light water

# Title/game background skyline edit (user 2026-12-16, exact pixel list taken
# from the user's marked-up NES frame): the 4-band sky/hills/horizon strip of
# the shared background is changed to one flat orange sky, a single orange
# horizon band (0x27) where the folded-yellow band and the right-hand corner
# used to be, and the rightmost hill slopes down to the water mirroring the
# left side.  (x, y_active_row, expected, new) in the 256x216 NES picture
# space; y_active_row is the Atari-visible row (NES y = row + 8).  Applied to
# BOTH the title and the play scene (their rows 0..44 are the same art).
SKYLINE_PATCH = [
    (0xEF, 36, 0x0A, 0x17), (0xF0, 37, 0x17, 0x0A), (0x7E, 39, 0x27, 0x17), (0x7F, 39, 0x27, 0x17), (0x80, 39, 0x27, 0x17), (0x81, 39, 0x27, 0x17),
    (0x82, 39, 0x27, 0x17), (0xF2, 39, 0x17, 0x0A), (0xF3, 39, 0x17, 0x0A), (0x00, 40, 0x17, 0x27), (0x01, 40, 0x17, 0x27), (0x02, 40, 0x17, 0x27),
    (0x03, 40, 0x17, 0x27), (0x04, 40, 0x17, 0x27), (0x05, 40, 0x17, 0x27), (0x06, 40, 0x17, 0x27), (0x07, 40, 0x17, 0x27), (0x08, 40, 0x17, 0x27),
    (0x09, 40, 0x17, 0x27), (0x0A, 40, 0x17, 0x27), (0x0B, 40, 0x17, 0x27), (0x0C, 40, 0x17, 0x27), (0x73, 40, 0x17, 0x27), (0x74, 40, 0x17, 0x27),
    (0x75, 40, 0x17, 0x27), (0x76, 40, 0x17, 0x27), (0x77, 40, 0x17, 0x27), (0x78, 40, 0x17, 0x27), (0x79, 40, 0x17, 0x27), (0x7A, 40, 0x17, 0x27),
    (0x7B, 40, 0x17, 0x27), (0x7C, 40, 0x17, 0x27), (0x85, 40, 0x17, 0x27), (0x86, 40, 0x17, 0x27), (0x87, 40, 0x17, 0x27), (0x88, 40, 0x17, 0x27),
    (0x89, 40, 0x17, 0x27), (0x8A, 40, 0x17, 0x27), (0x8B, 40, 0x17, 0x27), (0x8C, 40, 0x17, 0x27), (0xF3, 40, 0x17, 0x0A), (0xF4, 40, 0x17, 0x0A),
    (0xF5, 40, 0x17, 0x0A), (0xF6, 40, 0x17, 0x27), (0xF7, 40, 0x17, 0x27), (0xF8, 40, 0x17, 0x27), (0xF9, 40, 0x17, 0x27), (0xFA, 40, 0x17, 0x27),
    (0xFB, 40, 0x17, 0x27), (0xFC, 40, 0x17, 0x27), (0xFD, 40, 0x17, 0x27), (0xFE, 40, 0x17, 0x27), (0xFF, 40, 0x17, 0x27), (0x00, 41, 0x17, 0x27),
    (0x01, 41, 0x17, 0x27), (0x02, 41, 0x17, 0x27), (0x03, 41, 0x17, 0x27), (0x04, 41, 0x17, 0x27), (0x05, 41, 0x17, 0x27), (0x06, 41, 0x17, 0x27),
    (0x07, 41, 0x17, 0x27), (0x08, 41, 0x17, 0x27), (0x09, 41, 0x17, 0x27), (0x0A, 41, 0x17, 0x27), (0x0B, 41, 0x17, 0x27), (0x0C, 41, 0x17, 0x27),
    (0x75, 41, 0x17, 0x27), (0x76, 41, 0x17, 0x27), (0x77, 41, 0x17, 0x27), (0x78, 41, 0x17, 0x27), (0x79, 41, 0x17, 0x27), (0x7A, 41, 0x17, 0x27),
    (0x86, 41, 0x17, 0x27), (0x87, 41, 0x17, 0x27), (0x88, 41, 0x17, 0x27), (0x89, 41, 0x17, 0x27), (0x8A, 41, 0x17, 0x27), (0x8B, 41, 0x17, 0x27),
    (0x8C, 41, 0x17, 0x27), (0xF5, 41, 0x17, 0x0A), (0xF6, 41, 0x17, 0x0A), (0xF7, 41, 0x17, 0x27), (0xF8, 41, 0x17, 0x27), (0xF9, 41, 0x17, 0x27),
    (0xFA, 41, 0x17, 0x27), (0xFB, 41, 0x17, 0x27), (0xFC, 41, 0x17, 0x27), (0xFD, 41, 0x17, 0x27), (0xFE, 41, 0x17, 0x27), (0xFF, 41, 0x17, 0x27),
    (0x00, 42, 0x17, 0x27), (0x01, 42, 0x17, 0x27), (0x02, 42, 0x17, 0x27), (0x03, 42, 0x17, 0x27), (0x04, 42, 0x17, 0x27), (0x05, 42, 0x17, 0x27),
    (0x06, 42, 0x17, 0x27), (0x07, 42, 0x17, 0x27), (0x08, 42, 0x17, 0x27), (0x09, 42, 0x17, 0x27), (0x0A, 42, 0x17, 0x27), (0x76, 42, 0x17, 0x27),
    (0x77, 42, 0x17, 0x27), (0x78, 42, 0x17, 0x27), (0x79, 42, 0x17, 0x27), (0x7A, 42, 0x17, 0x27), (0x86, 42, 0x17, 0x27), (0x87, 42, 0x17, 0x27),
    (0x88, 42, 0x17, 0x27), (0x89, 42, 0x17, 0x27), (0x8A, 42, 0x17, 0x27), (0xF6, 42, 0x17, 0x0A), (0xF7, 42, 0x17, 0x0A), (0xF8, 42, 0x17, 0x0A),
    (0xF9, 42, 0x17, 0x27), (0xFA, 42, 0x17, 0x27), (0xFB, 42, 0x17, 0x27), (0xFC, 42, 0x17, 0x27), (0xFD, 42, 0x17, 0x27), (0xFE, 42, 0x17, 0x27),
    (0xFF, 42, 0x17, 0x27), (0x00, 43, 0x17, 0x27), (0x01, 43, 0x17, 0x27), (0x02, 43, 0x17, 0x27), (0x03, 43, 0x17, 0x27), (0x04, 43, 0x17, 0x27),
    (0x05, 43, 0x17, 0x27), (0x78, 43, 0x17, 0x27), (0x79, 43, 0x17, 0x27), (0xF8, 43, 0x17, 0x0A), (0xF9, 43, 0x17, 0x0A), (0xFA, 43, 0x17, 0x0A),
    (0xFB, 43, 0x17, 0x0A), (0xFC, 43, 0x17, 0x27), (0xFD, 43, 0x17, 0x27), (0xFE, 43, 0x17, 0x27), (0xFF, 43, 0x17, 0x27), (0x00, 44, 0x17, 0x27),
    (0x01, 44, 0x17, 0x27), (0x02, 44, 0x17, 0x27), (0x03, 44, 0x17, 0x27), (0x04, 44, 0x17, 0x27), (0x05, 44, 0x17, 0x27), (0xFA, 44, 0x17, 0x0A),
    (0xFB, 44, 0x17, 0x0A), (0xFC, 44, 0x17, 0x0A), (0xFD, 44, 0x17, 0x0A), (0xFE, 44, 0x17, 0x27), (0xFF, 44, 0x17, 0x27),
]


def nes_nearest(rgb):
    best, bi = None, 0
    for i, p in enumerate(MESEN_PAL):
        d = sum((a - b) ** 2 for a, b in zip(rgb, p))
        if best is None or d < best:
            best, bi = d, i
    return bi


def gtia_to_nes(v):
    if v in GTIA_TO_NES:
        return GTIA_TO_NES[v]
    rgb = CMAP.get(v)
    return 0x0D if rgb is None else nes_nearest(rgb)


# ------------------------------------------------------------------ decode
def decode_atari(regions, row_table, frame_state):
    """Decode one golden frame to the 320x216 GTIA-value image.

    Thin wrapper around analyse_display.decode_frame, the same path used by
    tools/compare_display.py. ANTIC mode 4 is a glyph mode: screen-code bit 7
    is the inverse flag and bits 6:0 select an eight-byte glyph in the $3800
    charset. Each glyph byte carries four MSB-first 2-bit colour indices,
    drawn as 2 physical pixels each; the index map is BK/PF0/PF1/PF2, except
    that a code with bit 7 set maps pattern 3 to the fifth colour PF3=COLPF3
    (the black submarine art; pixel bits are not complemented). Mode 2
    remains the existing one-bit-per-pixel decode. Row modes come from the
    frame's live display-list bytes (the title's second DL page repatches
    rows 13-18 to mode 2).  An HSCROL-enabled mode-4 row (DL bit 4) shows
    the source window 8*LMS + 32 - 2*counter px (4 prefetched glyph bytes +
    HSCROL delay; verified live 2026-12-16); bit-4-clear rows do not shift.

    Keep this a wrapper so generator and comparison cannot drift;
    tools/check_scene_decode.py enforces byte equality.
    """
    img, _meta = decode_frame(regions, row_table, frame_state)
    return img


# ------------------------------------------------------------------ resample
def resample(img, text_rows):
    out = [[0] * 256 for _ in range(216)]
    for y in range(216):
        row = img[y]
        text = (y // 8) in text_rows
        for x in range(256):
            sx = x if text else K.src_x_for_nes(x)
            out[y][x] = row[sx] if sx < 320 else 0
    return out


# Title text re-layout for the 32-column NES screen (user directive 2026-12-16:
# "center horizontally what was already there" + "move that LEVEL thingy out of
# the way").  The Atari title is 40 columns wide; the resample keeps cols 0-31,
# so the big two-row "SEAWOLF II" (Atari cols 12-28), the left "LEVEL:"/"ADMIRAL"
# block and the right "HIGH/SCORE:/000000" block (Atari cols 32-37, off the
# nametable) all land off-centre or off-screen.  This re-lays-out ONLY the text
# rows, copying 8x8 glyph blocks 1:1 from the decoded 320-px `img` (text rows are
# 1:1 there) into new destination columns; every other row stays byte-identical.
#
# Destination columns (NES tile cols 0-31), chosen so nothing overlaps and the
# picture is centred:
#   vis 12: big title top (17 cols) centred 7-23 ; HIGH (4) 25-28
#   vis 13: big title bottom 7-23 ; LEVEL: (6) 0-5 ; SCORE: (6) 25-30
#   vis 14: rank word (7) 0-6 ; high-score digits (6) 25-30
#   vis 15: "(C)(P) 1983 EPYX" (16) centred 8-23
#   vis 17: "(C)(P) 1983 BALLY/MIDWAY" (24) centred 4-27
# Source Atari columns (from the decoded frame / title_rows_probe.py):
#   title 12-28, LEVEL: 2-7, rank 2-8, HIGH 32-35, SCORE: 32-37, digits 32-37,
#   EPYX 12-27, BALLY 8-31.
TITLE_LAYOUT = (
    # (dest row, src row, src col, dest col, n cols)
    (12, 12, 12, 7, 17),    # big title top half (SEAWOLF + gap + II)
    (12, 12, 32, 25, 4),    # HIGH
    (13, 13, 12, 7, 17),    # big title bottom half
    (13, 13, 2, 0, 6),      # LEVEL:
    (13, 13, 32, 25, 6),    # SCORE:
    (14, 14, 2, 0, 7),      # rank word (ADMIRAL)
    (14, 14, 32, 25, 6),    # high-score digits 000000
    (15, 15, 12, 8, 16),    # (C)(P) 1983 EPYX
    (17, 17, 8, 4, 24),     # (C)(P) 1983 BALLY/MIDWAY
)


def layout_title_rows(nes, img):
    """Re-lay-out the title text rows in the 256-px resample `nes` (GTIA values),
    copying glyph blocks from the 320-px `img`.  Each touched row is first reset
    to its dominant (background) colour, then the glyph blocks are pasted.  Rows
    not in TITLE_LAYOUT are left untouched."""
    by_row = {}
    for (drow, srow, scol, dcol, n) in TITLE_LAYOUT:
        by_row.setdefault(drow, []).append((srow, scol, dcol, n))
    for drow, blocks in by_row.items():
        y0 = drow * 8
        # dominant colour of the row = its background
        cnt = Counter()
        for y in range(8):
            cnt.update(nes[y0 + y])
        bg = cnt.most_common(1)[0][0]
        for y in range(8):
            nes[y0 + y] = [bg] * 256
        for (srow, scol, dcol, n) in blocks:
            sy0 = srow * 8
            for y in range(8):
                src = img[sy0 + y]
                dst = nes[y0 + y]
                for x in range(n * 8):
                    dst[dcol * 8 + x] = src[scol * 8 + x]
    return nes


# ------------------------------------------------------------------ palettes
# NES PPU rule (the bug this replaces): a background cell's colour index 0
# ALWAYS displays the universal backdrop $3F00 (= entry 0 of palette 0),
# whatever the drawing palette's own entry 0 holds.  The old generator put
# per-cell colours at entry 0 of every palette and render_scene.py read
# pram[p*4+ci] for ci=0, so the sky band and the hills rendered as backdrop
# sea in the real frame while the static render looked right.  From now on
# EVERY BG palette is [backdrop 0x21, c1, c2, c3]: entry 0 is the backdrop and
# a cell may use only the backdrop plus the three non-backdrop colours of its
# palette.
#
# Fixed 4-palette design (re-derived 2026-12-16 on the corrected HSCROL decode
# + the user's skyline edit, after 0x38 was freed; all 9 non-backdrop colours
# still displayed): slots 0-2 = picture palettes, slot 3 = HUD engine palette.
#   picture 0: [0x21, 0x01, 0x0A, 0x27]  dark water/hills/orange horizon
#   picture 1: [0x21, 0x01, 0x11, 0x2D]  water boundary + title-text ink/grey
#   picture 2: [0x21, 0x0A, 0x17, 0x3D]  hills/sky/cloud caps
#   engine  3: [0x21, 0x0D, 0x07, 0x2D]  [backdrop, ink, e1=brown, e2=grey]
# The horizon cells (row band y 40..55) hold exactly {01,0A,27} so picture 0
# keeps the user's orange horizon band; the engine palette keeps black, brown
# and grey on the sub/boat rows of the HUD-owned cells.  Brown/gold still fold
# in some surface-boat cells (see the report's folded_pixels/fold_cells).
# The engine palette's entry 0 is the backdrop (HUD row fill 0x21), entry 1 is
# the streamed glyph ink 0x0D.  Choosing e1/e2 = brown+gold keeps black, brown
# and gold on the sub/boat rows of the HUD-owned cells and avoids duplicating
# 0x2D (grey) from the title-text palette: with 0x01 and 0x0A duplicated
# instead, all 10 non-backdrop colours fit in 12 slots (11 distinct NES
# colours incl. the backdrop).  0x2D grey folds inside the HUD-adjacent cells,
# 0x07 brown folds in the surface-boat cells; see the generator report's
# folded_pixels / fold_cells and STAGE3_DISPLAY.md SS12 for the trade-off.
DESIGN_TRIPLES = (
    (0x0D, 0x07, 0x2D),          # design 0 = engine palette (slot 3)
    (0x01, 0x0A, 0x27),          # design 1 = picture palette slot 0 (dark water/hills/horizon gold)
    (0x01, 0x11, 0x2D),          # design 2 = picture palette slot 1 (water boundary/text grey)
    (0x0A, 0x17, 0x3D),          # design 3 = picture palette slot 2 (hills/sky/clouds)
)
# palette slot (the 2-bit attribute value) for each design entry
DESIGN_SLOT = (3, 0, 1, 2)
ENGINE_SLOT = 3
ENGINE_PALETTE = [BACKDROP, 0x0D, 0x07, 0x2D]   # [backdrop, ink, e1, e2]
PICTURE_PALETTES = [[BACKDROP] + list(t) for t in DESIGN_TRIPLES[1:]]
PALETTES = PICTURE_PALETTES + [ENGINE_PALETTE]   # slot 0..2 picture, slot 3 engine


def _lab(rgb):
    """CIELAB (D65) for perceptual nearest-colour choices."""
    def f(c):
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = f(rgb[0]), f(rgb[1]), f(rgb[2])
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def g(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = g(x), g(y), g(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


_LAB = {}


def _lab_of(c):
    if c not in _LAB:
        _LAB[c] = _lab(MESEN_PAL[c & 63])
    return _LAB[c]


def _fold_target(colour, kept):
    """Nearest kept non-backdrop colour (Lab) inside the same cell.
    `kept` is non-empty and contains no backdrop."""
    return min(sorted(kept),
               key=lambda k: (sum((a - b) ** 2
                                  for a, b in zip(_lab_of(colour), _lab_of(k))), k))


def fold_to_palette(colours, pal, stats=None):
    """Fold colours outside ``pal`` onto the nearest non-backdrop colour of
    ``pal`` that is present in ``colours`` (CIELAB; ties by index); if none is
    present, the nearest non-backdrop palette colour.  Used for the
    pre-shifted scroll-strip cells: the strip crosses 16-px cell boundaries
    but the runtime keeps the base frame's attribute palette, so the strip
    must be encoded in the destination cell's palette exactly like the base
    cells.  Never folds to the backdrop; a colour may fold in one cell and
    stay in another."""
    ps = set(pal)
    if all(c in ps for c in colours):
        return colours
    keep = {c for c in colours if c in ps and c != BACKDROP}
    if not keep:
        keep = {c for c in pal if c != BACKDROP}
    if not keep:
        return colours
    mapping = {}
    out = []
    for c in colours:
        if c in ps:
            out.append(c)
            continue
        if c not in mapping:
            mapping[c] = _fold_target(c, keep)
            if stats is not None:
                stats[c] += colours.count(c)
        out.append(mapping[c])
    return out


def cell_counts(nes_idx, cy, cx):
    """Colour histogram of the 16x16 attribute cell (cy, cx) in the 256x216
    scene array (NES y 0..7 is the top border and is not part of a cell)."""
    cnt = Counter()
    for yy in range(cy * 16, min(cy * 16 + 16, 224)):
        if yy < 8:                       # NES y 0..7 is the top border
            continue
        row = nes_idx[yy - 8]
        for xx in range(cx * 16, cx * 16 + 16):
            cnt[row[xx]] += 1
    return cnt


def quantize_cells(nes_idx, engine_cells=frozenset()):
    """Assign every 16x16 attribute cell a palette from the fixed 4-palette
    design and fold the colours outside it INSIDE THAT CELL ONLY.

    PPU rule: a palette is [backdrop 0x21, c1, c2, c3]; entry 0 always
    displays the universal backdrop, so only the three non-backdrop entries
    are per-cell colours.  A cell may use the backdrop + 3 non-backdrop
    colours; cells with more (or with colours that its assigned palette does
    not hold) are folded here.

    Assignment (min-fold over the fixed design, matching the exact search
    that chose it): a picture cell takes the design palette that minimises
    folded pixels subject to keeping >=25% of its non-backdrop pixels and one
    of its dominant colours (this prevents whole-cell recolour blobs); HUD
    engine cells (``engine_cells``) are forced to the engine palette.  A
    folded colour's pixels are recoloured to the nearest kept non-backdrop
    colour in the SAME cell (CIELAB distance; never the backdrop, never
    globally - a colour may fold in one cell and stay in another).

    Returns (pal_bytes, cellpal, fold_cells, folded_px, fallbacks) where
    cellpal maps (cy,cx) -> palette slot 0..3 and ``fallbacks`` counts cells
    where the design could not satisfy the guard (0 for title/play).
    Mutates nes_idx in place (pixels of folded colours only).
    """
    pal_bytes = [list(p) for p in PALETTES]
    cellpal = {}
    fold_cells = []
    folded_px = Counter()
    fallbacks = 0
    for cy in range(15):
        for cx in range(16):
            cnt = cell_counts(nes_idx, cy, cx)
            nonbd = {c: n for c, n in cnt.items() if c != BACKDROP}
            total = sum(nonbd.values())
            if (cy, cx) in engine_cells:
                di = 0
            elif total == 0:
                di = 0                   # backdrop-only cell: any palette, 0 px
            else:
                top = {c for c, n in nonbd.items()
                       if n == max(nonbd.values())}
                best = None
                for d, triple in enumerate(DESIGN_TRIPLES):
                    ts = set(triple)
                    kept = sum(n for c, n in nonbd.items() if c in ts)
                    if kept * 4 < total or not (top & ts):
                        continue
                    cost = total - kept
                    if best is None or cost < best[0]:
                        best = (cost, d)
                if best is None:
                    # no design palette passes the guard: take the one keeping
                    # the most pixels and report it (does not happen for the
                    # shipped title/play frames; would surface as a conflict).
                    fallbacks += 1
                    di = max(range(len(DESIGN_TRIPLES)),
                             key=lambda d: sum(n for c, n in nonbd.items()
                                               if c in DESIGN_TRIPLES[d]))
                    if not any(c in DESIGN_TRIPLES[di] for c in nonbd):
                        di = 1          # keep a picture palette; encoder reports
                else:
                    di = best[1]
            slot = DESIGN_SLOT[di]
            cellpal[(cy, cx)] = slot
            triple = set(DESIGN_TRIPLES[di])
            kept_cols = {c for c in nonbd if c in triple}
            if not kept_cols:
                # Engine/HUD cell whose picture half has none of the engine
                # triple's colours (e.g. the gold boat in (12,9)): fold those
                # pixels to the nearest engine-palette colour.  Without this
                # palette_for() would encode the tile under another palette
                # while the attribute still selects the engine slot (observed
                # 2026-12-16: one palette_fallback per scene).
                kept_cols = set(triple)
            folds = {}
            for c in nonbd:
                if c in triple:
                    continue
                tgt = _fold_target(c, kept_cols)
                folds[c] = (tgt, nonbd[c])
                folded_px[c] += nonbd[c]
            if not folds:
                continue
            fold_cells.append({"cell": [cy, cx], "slot": slot,
                               "folds": {f"{c:02X}": {"to": f"{t:02X}",
                                                      "px": n}
                                         for c, (t, n) in sorted(folds.items())}})
            # apply the fold inside this cell only
            for yy in range(cy * 16, min(cy * 16 + 16, 224)):
                if yy < 8:
                    continue
                row = nes_idx[yy - 8]
                for xx in range(cx * 16, cx * 16 + 16):
                    c = row[xx]
                    if c in folds:
                        row[xx] = folds[c][0]
    return pal_bytes, cellpal, fold_cells, folded_px, fallbacks


def tile_bytes(colours_local):
    """16 NES CHR bytes from 64 local colour indices (row-major)."""
    p0 = bytearray(8)
    p1 = bytearray(8)
    for i, c in enumerate(colours_local):
        y, x = divmod(i, 8)
        if c & 1:
            p0[y] |= 1 << (7 - x)
        if c & 2:
            p1[y] |= 1 << (7 - x)
    return list(p0) + list(p1)


# ---------------------------------------------------------------- Stage 5 text
# Rows the runtime text engine owns: the bottom HUD on Atari visible rows
# 24/25 (SCORE/TIME labels + value row) plus the bonus-message row on visible
# row 19 (NT 20, "NEXT BONUS TIME AT <threshold>", bonus state only).  The
# rank word is NOT drawn on the gameplay screen (docs/atari_states.md: the
# rank line exists on the title page only), so it is not an engine row.  The
# bake masks those cells/rows to their background so the engine can stream
# glyphs in over them.
ENGINE_ROWS = (19, 24, 25)
SCROLL_ROW = 21              # player-0 row for the optional pre-shifted strip
# glyph tiles the engine needs (screen codes, incl. inverse variants); order
# is fixed and mirrored by src/nes/gfx_text.h (GT_TILE_<code> = index)
TEXT_CODES = ([0x00, 0x01, 0x02, 0x03]
              + [0x10 + i for i in range(10)]
              + [0x21, 0x22, 0x23, 0x24, 0x25, 0x27, 0x29, 0x2C,
                 0x2D, 0x2E, 0x2F, 0x32, 0x33, 0x34, 0x35, 0x38]
              + [0x80]                       # inverse blank (filled block)
              + [0x90 + i for i in range(10)]
              + [0xA3, 0xA5, 0xA9, 0xAD, 0xAF, 0xB2, 0xB3, 0xB4])
GT_BASE = 200                 # first CHR tile index the engine glyphs use


# Nametable cells the runtime HUD streams (mirror of nes_hud.c hud_row /
# hud_col, same order).  NT row = Atari visible row + 1.  The bake resamples
# the mode-2 HUD rows 1:1 (NES col == Atari col), and the NES nametable is
# only 32 columns wide, so Atari columns >= 32 fall off the nametable and are
# not streamed (the P1 SCORE label / P1 score blocks and the last message
# digit live there on the Atari; see the report).  Within cols 0..31:
#   NT 20 (vis 19) cols  4..28  bonus message row (text 0-18, digits 19-24)
#   NT 25 (vis 24) cols  0..6 [SCORE] | 11..16 [TIME] | 25..31 [SCORE]
#   NT 26 (vis 25) cols  1..6 P0 score | 8..13 P0 pips+RELOAD |
#                   14..15 timer | 18..23 P1 pips+RELOAD | 25..31 P1 score
# (32-column re-layout; before this the Atari 40-col positions put the P1
#  SCORE block / last message digit off the right edge of the nametable.)
# The rank word is not drawn on the gameplay screen, so it is not streamed.
# The scene generator masks exactly these cells to their row fill, so the
# glyph palette [bg, fg] covers fill + glyphs with one slot and no picture
# colour is left inside a glyph-owned cell.
HUD_CELLS = (
    [(20, c) for c in range(4, 29)]     # bonus message row: text 0-18, 6 digits 19-24
    + [(25, c) for c in range(0, 7)]    # [SCORE] P0  (pad 0, SCORE 1-5, pad 6)
    + [(25, c) for c in range(13, 19)]  # [TIME]      (pad 13, TIME 14-17, pad 18)
    + [(25, c) for c in range(25, 32)]  # [SCORE] P1  (pad 25, SCORE 26-30, pad 31)
    + [(26, c) for c in range(0, 8)]    # P0 score: pad 0, 6 digits 1-6, pad 7 (left edge)
    + [(26, c) for c in range(8, 14)]   # P0 pips (4) + 2 blanks / RELOAD
    + [(26, c) for c in range(15, 17)]  # round timer (2 inverse digits, centred under TIME)
    + [(26, c) for c in range(18, 24)]  # P1 pips (4) + 2 blanks / RELOAD
    + [(26, c) for c in range(24, 32)]  # P1 score: pad 24, 6 digits 25-30, pad 31 (right edge)
)


def mask_engine_cells(nes_img):
    """Flatten the HUD-owned 16x16 cells (and the whole HUD text rows) to the
    universal backdrop 0x21, which is the engine palette's entry 0 / fill;
    returns {atari row: fill}.  The runtime streams HUD glyphs as local
    indices 0/1 (fill = palette entry 0 = backdrop, ink = entry 1 = 0x0D), so
    the flattened pixels must be the backdrop.  Picture columns of the same
    rows keep their art and their own palette; glyphs stream over the owned
    cells."""
    fills = {r: BACKDROP for r in ENGINE_ROWS}
    for (nt_row, col) in HUD_CELLS:
        y0 = (nt_row - 1) * 8
        fill = fills[nt_row - 1]
        for y in range(8):
            row = nes_img[y0 + y]
            for x in range(col * 8, col * 8 + 8):
                row[x] = fill
    # The title scene's bake carries the OLD Atari-layout HUD text at cols
    # 4-10 / 18-23 / 31 (40-col positions).  The runtime HUD now streams
    # over the 32-col cells, so flatten the WHOLE HUD rows (all 32 cols) in
    # the title scene: nothing of the old baked HUD may show beside the
    # streamed one (observed 2026-12-16: teal blocks at cols 7-10 / 18-23
    # next to the new [SCORE] 0-6 / [TIME] 11-16 / [SCORE] 25-31 labels).
    for (nt_row, fill_row) in ((25, fills.get(24)), (26, fills.get(25))):
        if fill_row is None:
            continue
        y0 = (nt_row - 1) * 8
        for y in range(8):
            row = nes_img[y0 + y]
            for x in range(256):
                row[x] = fill_row
    return fills


def emit_text_glyphs(cs2):
    """gfx_text.{c,h}: one 16-byte CHR tile per screen code in TEXT_CODES."""
    tiles, mapping = [], {}
    for code in TEXT_CODES:
        inv = code & 0x80
        g = code & 0x7F
        p0 = bytearray(8)
        p1 = bytearray(8)
        for ly in range(8):
            gb = cs2[g * 8 + ly]
            for lx in range(8):
                on = 1 if (gb >> (7 - lx)) & 1 else 0
                if inv:
                    on = 1 - on
                if on:                       # colour index 1 (white entry)
                    p0[ly] |= 1 << (7 - lx)
        tiles.append(bytes(p0) + bytes(p1))
        mapping[code] = len(tiles) - 1
    return tiles, mapping


# ---------------------------------------------------- type-7 SUPER SUB banner
# While $30A5 counts down (32 frames after a slot-1 type-7 spawn) the Atari
# display list rows 19-20 ($054C-$054F := 44 E6 26 84) show a mode-4 row pair
# at LMS $26E6/$270E with CHBASE $20: inverse screen codes $C0-$CF rendered
# with the mode-2 charset ($2000) interpreted as 2-bit mode-4 glyphs, pattern
# 3 = PF3 black ($00) on BK water ($98 -> backdrop 0x21).  40-byte rows, NO
# HSCROL: code byte o covers frame x 8*o..8*o+7, frame rows 144..159.
# NES: palette 3 [21,0D,07,2D] index 1 = black 0x0D; streamed as BG tiles of
# rows 19-20 (NES y 152..167) by a 2-chunk upload plan on banner on/off.
def build_play_banner(nes_idx):
    """Returns (col0, ncol, mask_rows[16][256]) of the banner in NES space."""
    row_codes = [IMAGE[0x26E6 - 0x0400: 0x26E6 - 0x0400 + 40],
                 IMAGE[0x270E - 0x0400: 0x270E - 0x0400 + 40]]
    am = [[0] * 320 for _ in range(16)]
    codes = sorted(set(c for r in row_codes for c in r if c))
    for r in range(2):
        for o in range(40):
            code = row_codes[r][o]
            if not code:
                continue
            if not (code & 0x80):
                raise SystemExit("banner: non-inverse code %02X" % code)
            g = code & 0x7F
            for ly in range(8):
                b = CS2[g * 8 + ly]
                for lp in range(4):
                    v = (b >> (6 - 2 * lp)) & 3
                    if v == 3:
                        am[r * 8 + ly][o * 8 + lp * 2] = 1
                        am[r * 8 + ly][o * 8 + lp * 2 + 1] = 1
                    elif v != 0:
                        raise SystemExit("banner: pattern %d in code %02X"
                                         % (v, code))
    mask = [[0] * 256 for _ in range(16)]
    for ty in range(16):
        for x in range(256):
            ax = (5 * x + 2) // 4
            if ax < 320 and am[ty][ax]:
                mask[ty][x] = 1
    xs = [x for ty in range(16) for x in range(256) if mask[ty][x]]
    if not xs:
        raise SystemExit("banner: empty")
    c0, c1 = min(xs) // 8, max(xs) // 8
    # the banner's 16x16 cells (rows 9,10 = NES y 144..175) must be pure
    # backdrop in the play BG (forcing their palette to 3 then changes
    # nothing except the banner tiles)
    for cy in (9, 10):
        for cx in range(c0 // 2, c1 // 2 + 1):
            for y in range(cy * 16, cy * 16 + 16):
                for x in range(cx * 16, cx * 16 + 16):
                    if nes_idx[y][x] != BACKDROP:
                        raise SystemExit("banner: cell (%d,%d) not backdrop (%02X at %d,%d)"
                                         % (cy, cx, nes_idx[y][x], x, y))
    return c0, c1, mask, codes


# ---------------------------------------------------------------- title boats
# The title's only moving art (Atari visible rows 6..11 = image rows 48..95)
# is three boats with wake glyphs over flat water (verified 2026-12-16:
# docs/TITLE_ANIMATION_PLAN.md; visible screen codes 07..0D / 11..13 at
# title_attract f1, colours grey $04, brown $24, gold $2A, no black/inverse).
# The generator extracts them from the corrected f1 decode, emits them as 8x8
# sprite tiles + descriptors (src/nes/gfx_title_boats.{c,h}) and cleans the
# boats out of the title background so the runtime can animate them as OAM
# sprites (tools/gen_nes_display.py --name title keeps them out of the bake;
# the play scene is untouched).
TBOAT_BANDS = ((6, 7), (8, 9), (10, 11))
# sprite palette entry (1..3) for each boat colour (NES palette indices)
TBOAT_COLOUR_INDEX = {0x2D: 1, 0x07: 2, 0x27: 3}   # grey, brown, gold
TBOAT_PALETTE = [BACKDROP, 0x2D, 0x07, 0x27]       # palette RAM bytes ($3F18..$3F1B)


def extract_title_boats(nes_idx):
    """Extract the three f1 boats of title image rows 6..11 as 8x8 sprite
    tiles (local indices 0 transparent, 1 grey, 2 brown, 3 gold) with
    per-sprite (dx, dy, tile) descriptors.  Returns (boats, tiles, water):
    water[y] is the scanline water colour that replaces the art afterwards.
    Aborts if a band does not hold exactly one boat cluster or an unexpected
    colour appears."""
    water = {}
    for (ra, rb) in TBOAT_BANDS:
        for y in range(ra * 8, rb * 8 + 8):
            water[y] = Counter(nes_idx[y]).most_common(1)[0][0]
    boats, tiles, tile_id = [], [], {}
    for bi, (ra, rb) in enumerate(TBOAT_BANDS):
        # 8-px columns containing any non-water pixel in the 16-row band
        col_art = []
        for c in range(32):
            hit = False
            for y in range(ra * 8, rb * 8 + 8):
                row = nes_idx[y]; w = water[y]
                for lx in range(8):
                    if row[c * 8 + lx] != w:
                        hit = True
                        break
                if hit:
                    break
            col_art.append(hit)
        clusters = []
        c = 0
        while c < 32:
            if col_art[c]:
                c0 = c
                while c < 32 and col_art[c]:
                    c += 1
                clusters.append((c0, c - 1))
            else:
                c += 1
        if len(clusters) != 1:
            raise SystemExit("title boat extraction: band rows %d-%d: expected "
                             "one art cluster, got %r" % (ra, rb, clusters))
        c0, c1 = clusters[0]
        xs = []
        for y in range(ra * 8, rb * 8 + 8):
            w = water[y]; row = nes_idx[y]
            for x in range(256):
                if row[x] != w:
                    xs.append(x)
        x0 = c0 * 8
        y0 = 7 + 8 * ra           # GBDK OAM y = screen y - 1 for image row ra
        descs = []
        for half in (0, 1):
            row0 = (ra + half) * 8
            for col in range(c0, c1 + 1):
                pat = []
                art = False
                for ly in range(8):
                    y = row0 + ly; w = water[y]; row = nes_idx[y]
                    for lx in range(8):
                        v = row[col * 8 + lx]
                        if v == w:
                            pat.append(0)
                        else:
                            ci = TBOAT_COLOUR_INDEX.get(v)
                            if ci is None:
                                raise SystemExit("title boat: unexpected colour "
                                                 "%02X at (%d,%d)" % (v, col * 8 + lx, y))
                            pat.append(ci)
                            art = True
                if not art:
                    continue
                key = tuple(pat)
                if key not in tile_id:
                    tile_id[key] = len(tiles)
                    tiles.append(key)
                descs.append(((col - c0) * 8, half * 8, tile_id[key]))
        boats.append({"band": [ra, rb], "x0": x0, "y0": y0,
                      "xmin": min(xs) - x0, "xmax": max(xs) - x0,
                      "descs": descs})
    # verify the descriptors + tiles + water reconstruct the six rows exactly
    col_to_nes = {1: 0x2D, 2: 0x07, 3: 0x27}
    for bi, (ra, rb) in enumerate(TBOAT_BANDS):
        b = boats[bi]
        recon = [[water[y]] * 256 for y in range(ra * 8, rb * 8 + 8)]
        for (dx, dy, ti) in b["descs"]:
            for ly in range(8):
                for lx in range(8):
                    ci = tiles[ti][ly * 8 + lx]
                    if ci:
                        recon[dy + ly][b["x0"] + dx + lx] = col_to_nes[ci]
        for y in range(ra * 8, rb * 8 + 8):
            if recon[y - ra * 8] != nes_idx[y]:
                raise SystemExit("title boat extraction: reconstruction "
                                 "mismatch in image row %d" % y)
    return boats, tiles, water


def emit_title_boats(boats, tiles, sub=None, sub_tiles=None):
    """Write src/nes/gfx_title_boats.{c,h}: sprite CHR tiles, palette and the
    per-sprite descriptor table for the three title boats, plus (when given)
    the fixed right-hand gold submarine as a fourth sprite group.  The runtime
    adds GFX_SPR_TILES to the tile numbers (the tiles are appended to the
    sprite pattern table at $0000 right after the game sprite tiles).
    `tiles` are the three boats' tiles; `sub_tiles` follow them in the CHR
    array and sub descriptors use the offset tile numbers."""
    first, count, x0s, y0s, mins, maxs, desc = [], [], [], [], [], [], []
    for b in boats:
        first.append(len(desc) // 3)      # sprite (descriptor) index, not byte
        count.append(len(b["descs"]))
        x0s.append(b["x0"]); y0s.append(b["y0"])
        mins.append(b["xmin"]); maxs.append(b["xmax"])
        for (dx, dy, ti) in b["descs"]:
            desc.extend((dx, dy, ti))
    nboat_tiles = len(tiles)
    sub_desc = []
    if sub is not None:
        for (dx, dy, ti) in sub["descs"]:
            sub_desc.extend((dx, dy, nboat_tiles + ti))
        tiles = list(tiles) + list(sub_tiles)
    chr_bytes = [v for t in tiles for v in tile_bytes(list(t))]
    c = ROOT / "src" / "nes" / "gfx_title_boats.c"
    h = ROOT / "src" / "nes" / "gfx_title_boats.h"
    with open(c, "w") as f:
        f.write("/* GENERATED by tools/gen_nes_display.py - title sprite overlay\n"
                " * (title_attract f1, corrected HSCROL decode; 8x8 2bpp NES sprite tiles,\n"
                " * local indices 0 transparent / 1 grey 0x2D / 2 brown 0x07 / 3 gold 0x27).\n"
                " * gd_tboat_* = the three moving title boats (rows 6..11);\n"
                " * gd_tsub_*  = the fixed right-hand gold submarine (image rows 22..23),\n"
                " * shared by the title and play scenes (same art in both). */\n")
        f.write('#include "gfx_title_boats.h"\n\n')
        f.write("const unsigned char gd_tboat_chr[%d] = {" % len(chr_bytes))
        f.write(",".join(str(x) for x in chr_bytes))
        f.write("};\n\n")
        f.write("const unsigned char gd_tboat_pal[4] = {%s};\n\n"
                % ",".join(str(x) for x in TBOAT_PALETTE))
        f.write("const unsigned char gd_tboat_desc[%d] = {%s};\n\n"
                % (len(desc), ",".join(str(x) for x in desc)))
        for name, arr in (("first", first), ("count", count), ("x0", x0s),
                          ("y0", y0s), ("artmin", mins), ("artmax", maxs)):
            f.write("const unsigned char gd_tboat_%s[3] = {%s};\n"
                    % (name, ",".join(str(x) for x in arr)))
        if sub is not None:
            f.write("\nconst unsigned char gd_tsub_desc[%d] = {%s};\n"
                    % (len(sub_desc), ",".join(str(x) for x in sub_desc)))
            f.write("const unsigned char gd_tsub_x0[1] = {%d};\n" % sub["x0"])
            f.write("const unsigned char gd_tsub_y0[1] = {%d};\n" % sub["y0"])
    with open(h, "w") as f:
        f.write("#ifndef GFX_TITLE_BOATS_H\n#define GFX_TITLE_BOATS_H\n")
        f.write("#define GD_TBOAT_N %d\n" % len(boats))
        f.write("#define GD_TBOAT_SPRITES %d\n" % sum(count))
        f.write("#define GD_TBOAT_BOAT_TILES %d\n" % nboat_tiles)
        f.write("#define GD_TBOAT_TILES %d\n" % len(tiles))
        f.write("#define GD_TBOAT_PAL 2       /* raw OAM palette bits (sprite palette 2) */\n")
        f.write("#define GD_TBOAT_PROPS 0x02  /* front priority, palette 2 */\n")
        f.write("extern const unsigned char gd_tboat_chr[%d];\n" % len(chr_bytes))
        f.write("extern const unsigned char gd_tboat_pal[4];\n")
        f.write("extern const unsigned char gd_tboat_desc[%d];\n" % len(desc))
        for name in ("first", "count", "x0", "y0", "artmin", "artmax"):
            f.write("extern const unsigned char gd_tboat_%s[3];\n" % name)
        if sub is not None:
            f.write("#define GD_TSUB_SPRITES %d\n" % len(sub["descs"]))
            f.write("#define GD_TSUB_TILES %d\n" % len(sub_tiles))
            f.write("extern const unsigned char gd_tsub_desc[%d];\n" % len(sub_desc))
            f.write("extern const unsigned char gd_tsub_x0[1];\n")
            f.write("extern const unsigned char gd_tsub_y0[1];\n")
        f.write("#endif\n")
    info = {"tiles": len(tiles), "boat_tiles": nboat_tiles,
            "sprites": sum(count), "chr_bytes": len(chr_bytes),
            "palette": TBOAT_PALETTE,
            "boats": [{"band": boats[i]["band"], "first": first[i],
                       "count": count[i], "x0": x0s[i], "y0": y0s[i],
                       "artmin": mins[i], "artmax": maxs[i]}
                      for i in range(len(boats))]}
    if sub is not None:
        info["right_sub"] = {"sprites": len(sub["descs"]),
                             "tiles": len(sub_tiles), "x0": sub["x0"],
                             "y0": sub["y0"], "artmin": sub["xmin"],
                             "artmax": sub["xmax"]}
    return info


# ---- fixed right-hand (gold) submarine -> sprite overlay (title + play) ----
# Atari visible rows 20..23 (image rows 160..191) hold two submarines: the
# LEFT black one (inverse mode-4 glyph codes, hull 0x00 + grey 0x04 + brown
# 0x24 -> the engine palette [0D,07,2D] draws it correctly in the background)
# and the RIGHT gold one (normal boat glyphs, colours gold 0x2A / grey 0x04 /
# brown 0x24).  The 4-palette BG design cannot give the gold sub a palette
# with gold AND grey: the engine slot must keep [0D,07,2D] for the LEFT sub
# and HUD ink, the water/text palette keeps [01,11,2D], the horizon needs
# [01,0A,27] and the sky needs [0A,17,3D].  So quantize_cells folded the gold
# sub's grey tower/details to gold (cells (11,10)/(11,11) etc.) and its gold
# hull to brown/grey in the HUD-forced engine cells (12,9)/(12,12): the user's
# "right sub tile is off".  Fix: lift the gold sub out of the background and
# draw it as OAM sprites with the boat sprite palette [21,2D,07,27] (sprite
# palette 2, $3F18) which has exactly gold, grey and brown.  Applied to BOTH
# scenes (the art is identical in title_attract f1 and play_idle f1); the
# emitted tiles/descriptors live in gfx_title_boats.c and are uploaded once
# by the boot plan, so no upload-plan change is needed.
TSUB_ROWS = (176, 191)          # image rows searched (Atari visible rows 22..23)
TSUB_XLO, TSUB_XHI = 140, 220   # window around the gold sub (HUD text is at row 192+)


def extract_right_sub(nes_idx):
    """Extract the fixed right-hand gold submarine (image rows 176..191) as
    8x8 sprite tiles/descriptors and clean it out of the background to the
    universal backdrop (light water).  Returns (sub, sub_tiles)."""
    water = BACKDROP
    xs = []
    seen = Counter()
    for y in range(TSUB_ROWS[0], TSUB_ROWS[1] + 1):
        row = nes_idx[y]
        for x in range(TSUB_XLO, TSUB_XHI):
            v = row[x]
            if v == water:
                continue
            if v not in TBOAT_COLOUR_INDEX:
                raise SystemExit("right sub: unexpected colour %02X at (%d,%d)"
                                 % (v, x, y))
            seen[v] += 1
            xs.append(x)
    if not xs:
        raise SystemExit("right sub: no art pixels found in rows %d..%d"
                         % TSUB_ROWS)
    xmin, xmax = min(xs), max(xs)
    c0, c1 = xmin // 8, xmax // 8
    y_first = TSUB_ROWS[0]
    y0 = 7 + y_first              # GBDK OAM y = screen y - 1
    tiles, tile_id, descs = [], {}, []
    for half in (0, 1):
        row0 = y_first + half * 8
        for col in range(c0, c1 + 1):
            pat, art = [], False
            for ly in range(8):
                row = nes_idx[row0 + ly]
                for lx in range(8):
                    v = row[col * 8 + lx]
                    if v == water:
                        pat.append(0)
                    else:
                        ci = TBOAT_COLOUR_INDEX.get(v)
                        if ci is None:
                            raise SystemExit("right sub: unexpected colour %02X"
                                             % v)
                        pat.append(ci)
                        art = True
            if not art:
                continue
            key = tuple(pat)
            if key not in tile_id:
                tile_id[key] = len(tiles)
                tiles.append(key)
            descs.append(((col - c0) * 8, half * 8, tile_id[key]))
    # verify the descriptors + tiles reconstruct the art (before cleaning)
    col_to_nes = {1: 0x2D, 2: 0x07, 3: 0x27}
    for half in (0, 1):
        row0 = y_first + half * 8
        for col in range(c0, c1 + 1):
            for ly in range(8):
                for lx in range(8):
                    v = nes_idx[row0 + ly][col * 8 + lx]
                    if v not in (water,) + tuple(col_to_nes.values()):
                        raise SystemExit("right sub: foreign pixel %02X" % v)
    recon = [[water] * 256 for _ in range(16)]
    for (dx, dy, ti) in descs:
        for ly in range(8):
            for lx in range(8):
                ci = tiles[ti][ly * 8 + lx]
                if ci:
                    if recon[dy + ly][c0 * 8 + dx + lx] != water:
                        raise SystemExit("right sub: sprite overlap")
                    recon[dy + ly][c0 * 8 + dx + lx] = col_to_nes[ci]
    for y in range(y_first, y_first + 16):
        for x in range(c0 * 8, c1 * 8 + 8):
            if nes_idx[y][x] != recon[y - y_first][x]:
                raise SystemExit("right sub: reconstruction mismatch at (%d,%d)"
                                 % (x, y))
            nes_idx[y][x] = water       # clean the background (light water)
    return ({"x0": c0 * 8, "y0": y0, "xmin": xmin - c0 * 8,
             "xmax": xmax - c0 * 8, "descs": descs, "colours": seen},
            tiles)


def clean_play_left_sub(nes_idx):
    """Remove the left black player submarine (image rows 160..175, cols
    6..12) from the PLAY background: the runtime draws it as 14 OAM sprites
    (gfx_lsub_chr/desc, palette 3 at $3F1C) at the $308D position, so the
    playfield must not keep a static copy.  The title scene keeps its baked
    left sub (static there).  Art/tiles are extracted from the same golden
    frame by tools/gen_nes_sprites.py (left_sub_from_golden), which verifies
    the exact pixel reconstruction; this function only blanks the cells."""
    y_first, y_last = 160, 175
    c0, c1 = 6, 12
    cleaned = 0
    for y in range(y_first, y_last + 1):
        for x in range(c0 * 8, c1 * 8 + 8):
            if nes_idx[y][x] != BACKDROP:
                cleaned += 1
                nes_idx[y][x] = BACKDROP
    if cleaned == 0:
        raise SystemExit("play left sub: no art pixels found in rows 160..175")
    return cleaned


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("frame", type=int)
    ap.add_argument("--name", required=True)
    ap.add_argument("--tile-cap", type=int, default=None,
                    help="scene tile index cap (default: 256, minus the HUD "
                         "glyph tiles for masked scenes)")
    ap.add_argument("--mask-engine-rows", action="store_true",
                    help="flatten the runtime-HUD rows (play scene only; the "
                    "attract scene streams nothing and must keep its art)")
    ap.add_argument("--emit-text", action="store_true",
                    help="also write src/nes/gfx_text.{c,h} (engine glyphs)")
    args = ap.parse_args()

    if args.tile_cap is None:
        args.tile_cap = (256 - len(TEXT_CODES)) if args.mask_engine_rows else 256
    trace = ROOT / "tests" / "data" / f"atari_trace_{args.scenario}.json"
    d, regions = reconstruct(trace, args.frame)
    sc = load_scenario(args.scenario)
    row_table = sc["row_table"]
    frame_state = next((f for f in sc["frames"] if f["f"] == args.frame), None)

    img = decode_atari(regions, row_table, frame_state)
    # Visible row r is fetched from display-list row (r+1)%27 (see
    # analyse_display.decode_frame); the ANTIC mode comes from the live DL
    # bytes, so a patched second DL page (title rows 13-18 -> mode 2) is
    # honoured.  The static model table is unshifted and misses that patch.
    live_rows = K.build_row_table(regions["disp"])
    text_rows = {r for r in range(27)
                 if live_rows[(r + 1) % 27]["kind"] == "mode2"}
    nes = resample(img, text_rows)
    if args.name == "title":
        nes = layout_title_rows(nes, img)
    nes_idx = [[gtia_to_nes(v) for v in row] for row in nes]
    for (_x, _y, _old, _new) in SKYLINE_PATCH:
        assert nes_idx[_y][_x] == _old, (_x, _y, hex(nes_idx[_y][_x]), hex(_old))
        nes_idx[_y][_x] = _new
    title_boat_info = None
    tsub_info = None
    if args.name == "title":
        # Extract the three f1 surface boats (rows 6..11) as sprites and clean
        # them out of the title background to flat water (the runtime draws
        # and animates them from gfx_title_boats.c).  Title scene only.
        tboat_boats, tboat_tiles, tboat_water = extract_title_boats(nes_idx)
        for y in range(48, 96):
            nes_idx[y] = [tboat_water[y]] * 256
    if args.name in ("title", "play"):
        # The fixed right-hand gold submarine is drawn as OAM sprites in BOTH
        # scenes (see extract_right_sub): clean it out of the background here
        # and, for the title run, emit its tiles/descriptors with the boats
        # (the boot plan uploads them once; the sprite palette [21,2D,07,27]
        # at $3F18 already holds grey/brown/gold).
        tsub, tsub_tiles = extract_right_sub(nes_idx)
        tsub_info = {"sprites": len(tsub["descs"]), "tiles": len(tsub_tiles),
                     "x0": tsub["x0"], "y0": tsub["y0"],
                     "artmin": tsub["xmin"], "artmax": tsub["xmax"],
                     "colours": {f"{c:02X}": n
                                 for c, n in sorted(tsub["colours"].items())}}
        if args.name == "title":
            title_boat_info = emit_title_boats(tboat_boats, tboat_tiles,
                                               tsub, tsub_tiles)
        if args.name == "play":
            # the moving left player submarine is OAM sprites in play
            # (tools/gen_nes_sprites.py gfx_lsub_*); blank its cells here
            lsub_cleaned = clean_play_left_sub(nes_idx)
            tsub_info["play_left_sub_cleaned_px"] = lsub_cleaned
    def pack(nes_work):
        """One packing pass over a colour-index frame: engine-row mask,
        per-cell palette assignment + fold (fixed 4-palette design, PPU
        entry-0 rule), tile cache, nametable.  Returns everything the emit
        stage needs plus the tile list (scene tiles only)."""
        if args.mask_engine_rows:
            mask_engine_cells(nes_work)      # flatten HUD cells to backdrop
        engine_cells = (frozenset((nt // 2, col // 2)
                                  for (nt, col) in HUD_CELLS)
                        if args.mask_engine_rows else frozenset())
        pal_bytes, cellpal, fold_cells, folded_px, design_fb = (
            quantize_cells(nes_work, engine_cells))
        backdrop = BACKDROP
        merges = 0
        cnt = Counter()
        for row in nes_work:
            cnt.update(row)
        eng_fb = []
        fallbacks = [0]

        def palette_for(colours, cy, cx):
            pi = cellpal.get((cy, cx), 0)
            pal = pal_bytes[pi]
            lm = {c: i for i, c in enumerate(pal)}
            if all(c in lm for c in colours):
                return pi, pal
            # The assigned palette covers every folded cell by construction;
            # reaching here means quantize_cells and the grid disagree.
            fallbacks[0] += 1
            for q in range(4):
                pal2 = pal_bytes[q]
                lm2 = {c: i for i, c in enumerate(pal2)}
                if all(c in lm2 for c in colours):
                    return q, pal2
            return pi, pal

        # Encode every picture position as a 64-entry local-index grid under
        # its cell's palette.  The grid IS the CHR tile content: identical
        # grids are identical bytes and interchangeable between cells (the
        # hardware renders through each cell's attribute palette).
        grids = []
        conflicts = 0
        conf_at = []
        for gr in range(27):
            for gc in range(32):
                cy = (8 + 8 * gr) // 16
                cx = gc // 2
                colours = [nes_work[gr * 8 + ly][gc * 8 + lx]
                           for ly in range(8) for lx in range(8)]
                pi, pal = palette_for(colours, cy, cx)
                lm = {c: i for i, c in enumerate(pal)}
                if any(c not in lm for c in colours):
                    conflicts += 1
                    if len(conf_at) < 12:
                        conf_at.append((gr, gc, cx, sorted(
                            c for c in colours if c not in lm)))
                grids.append(tuple(lm.get(c, 0) for c in colours))

        # Optional pre-shifted scroll strips (docs/STAGE3 §3); their grids
        # join the tile pool but must still fit the budget.
        scroll_grids = []
        scroll_miss = []
        scroll_folds = Counter()
        room = 256 - (len(TEXT_CODES) if args.mask_engine_rows else 0)
        if len(set(grids)) + 128 <= room:
            for f in range(4):
                hpx = 2 * f
                cy = (8 + SCROLL_ROW * 8) // 16
                rowg = []
                for c in range(32):
                    colours = []
                    for ly in range(8):
                        for lx in range(8):
                            sx = min(319, K.src_x_for_nes(c * 8 + lx) + hpx)
                            colours.append(
                                gtia_to_nes(img[SCROLL_ROW * 8 + ly][sx]))
                    slot = cellpal.get((cy, c // 2), 0)
                    pal = pal_bytes[slot]
                    lm = {cc: i for i, cc in enumerate(pal)}
                    miss = sorted({cc for cc in colours if cc not in lm})
                    if miss:
                        scroll_miss.append([f, c, cy, c // 2, slot, miss])
                        colours = fold_to_palette(colours, pal, scroll_folds)
                    rowg.append(tuple(lm[cc] for cc in colours))
                scroll_grids.append(rowg)

        # Tile pool = distinct grids; if that overflows the scene cap, snap
        # the rarer grids onto their nearest kept neighbour (Hamming over the
        # 64 local indices).  Only fires when the scene genuinely overflows;
        # scenes that fit keep every pattern byte-exact.
        pool = Counter(grids)
        for rowg in scroll_grids:
            pool.update(rowg)
        ordered = sorted(pool.items(), key=lambda kv: (-kv[1], kv[0]))
        if len(ordered) > args.tile_cap:
            kept = [g for g, _ in ordered[:args.tile_cap]]
            keptset = set(kept)
            snap = {}
            snapped = 0
            for g, _n in ordered:
                if g in keptset:
                    continue
                best = min(kept, key=lambda k: (sum(a != b for a, b in
                                                    zip(k, g)), k))
                snap[g] = best
                snapped += 1
        else:
            kept = [g for g, _ in ordered]
            snap = {}
            snapped = 0
        index = {g: i for i, g in enumerate(kept)}

        def resolve(g):
            while g in snap:
                g = snap[g]
            return index[g]

        tile_list = [tile_bytes(list(g)) for g in kept]
        namemap = [[0] * 32 for _ in range(30)]
        for gi, g in enumerate(grids):
            gr, gc = divmod(gi, 32)
            namemap[gr + 1][gc] = resolve(g)
        # border tiles: reuse an existing uniform tile if there is one
        blank = 0
        for i, tb in enumerate(tile_list):
            if len(set(tb[0:8])) == 1 and len(set(tb[8:16])) == 1:
                blank = i
                break
        for r in (0, 28, 29):
            for c in range(32):
                namemap[r][c] = blank
        scroll_idx = [[resolve(g) for g in rowg] for rowg in scroll_grids]
        return {"backdrop": backdrop, "pal_bytes": pal_bytes,
                "cellpal": cellpal, "merges": merges, "cnt": cnt,
                "eng_fb": eng_fb, "fallbacks": fallbacks[0],
                "conflicts": conflicts,
                "conflict_at": conf_at,
                "tile_list": tile_list,
                "namemap": namemap, "scroll_idx": scroll_idx,
                "snapped": snapped,
                "fold_cells": fold_cells, "folded_px": dict(folded_px),
                "design_fb": design_fb, "scroll_miss": scroll_miss,
                "scroll_folds": dict(scroll_folds)}

    packed = pack([row[:] for row in nes_idx])
    backdrop = packed["backdrop"]
    pal_bytes = packed["pal_bytes"]
    cellpal = packed["cellpal"]
    merges = packed["merges"]
    cnt = packed["cnt"]
    eng_fb = packed["eng_fb"]
    fallbacks_p = packed["fallbacks"]
    conflicts = packed["conflicts"]
    fold_cells = packed["fold_cells"]
    folded_px = packed["folded_px"]
    design_fb = packed["design_fb"]
    scroll_miss = packed["scroll_miss"]
    scroll_folds = packed["scroll_folds"]
    tile_list = packed["tile_list"]
    namemap = packed["namemap"]

    # ---- HUD glyph patterns (masked / engine-row scenes only) -------------
    # The attract scene streams no runtime text, so its pattern table stays
    # scene-only (full 256-index space).  Masked scenes carry the runtime
    # glyph tiles directly after the scene tiles; the runtime HUD indexes them
    # at GD_<name>_GT_BASE (nes_hud.c hud_gt_base).
    gt_base = len(tile_list)
    if args.mask_engine_rows:
        glyph_tiles, _gmap = emit_text_glyphs(CS2)
        if gt_base + len(glyph_tiles) > 256:
            raise SystemExit("scene tiles + glyphs exceed the 256-index "
                             "nametable tile space")
        tile_list.extend(glyph_tiles)
    scroll_idx = packed["scroll_idx"]

    # ---- play scene: type-7 SUPER SUB banner tiles (BG rows 19-20) -------
    banner = None
    if args.name == "play" and args.mask_engine_rows:
        b_c0, b_c1, b_mask, b_codes = build_play_banner(nes_idx)
        b_ncol = b_c1 - b_c0 + 1
        tile_hash = {}
        for i, tb in enumerate(tile_list):
            tile_hash.setdefault(tuple(tb), i)
        b_map, b_restore, b_added = [], [], 0
        for r in range(2):
            tr = 19 + r
            for tc in range(b_c0, b_c1 + 1):
                grid = []
                for ly in range(8):
                    for lx in range(8):
                        x = tc * 8 + lx
                        grid.append(1 if (0 <= x < 256 and b_mask[r * 8 + ly][x]) else 0)
                tb = tuple(tile_bytes(grid))
                if tb in tile_hash:
                    ti = tile_hash[tb]
                else:
                    if len(tile_list) >= 256:
                        raise SystemExit("banner tiles exceed the 256-tile space")
                    ti = len(tile_list)
                    tile_list.append(list(tb))
                    tile_hash[tb] = ti
                    b_added += 1
                b_map.append(ti)
                b_restore.append(namemap[tr][tc])
        # force the banner cells to palette 3 (black index 1 = 0x0D)
        for cy in (9, 10):
            for cx in range(b_c0 // 2, b_c1 // 2 + 1):
                cellpal[(cy, cx)] = 3
        banner = {"col0": b_c0, "ncol": b_ncol, "map": b_map,
                  "restore": b_restore, "tiles_added": b_added,
                  "codes": ["%02X" % c for c in b_codes],
                  "row_len": len(b_map)}

    # NES hardware attribute table (nesdev wiki "PPU attribute tables"): 64
    # bytes at $23C0, an 8x8 array where each byte covers a 32x32-px block and
    # holds four 2-bit fields for its 16x16 quadrants:
    #   value = (br << 6) | (bl << 4) | (tr << 2) | (tl << 0)
    # One field per generator 16x16 cell, so the cell grid (15 rows x 16 cols)
    # packs straight into it (row 15 / col pad = palette 0).
    attr_bytes = []
    for ar in range(8):
        for ac in range(8):
            tl = cellpal.get((2 * ar, 2 * ac), 0)
            tr = cellpal.get((2 * ar, 2 * ac + 1), 0)
            bl = cellpal.get((2 * ar + 1, 2 * ac), 0)
            br = cellpal.get((2 * ar + 1, 2 * ac + 1), 0)
            attr_bytes.append(tl | (tr << 2) | (bl << 4) | (br << 6))
    chr_bytes = [b for b in tile_list for b in b]

    # ---- OAM (shadow) table for the recovered PMG set --------------------
    blk = regions["blk"]
    boat = list(blk[0x3B:0x3F])            # $303B-$303E boat X
    shot_x = list(blk[0x2B:0x33])         # $302B-$3032 shot X (slots 0-7)
    shot_life = list(blk[0x23:0x2B])      # $3023-$302A shot life
    oam = []
    def sc_x(ax):                          # Atari X -> NES x (clamped, 0.8x fit)
        return max(0, min(248, int(ax)))
    # 4 player glyphs at the two boat rows (players 0/1 share the 4 lanes)
    for i in range(4):
        y = 8 + (21 if i < 2 else 23) * 8
        oam.append((y, 0x00, 0x20, sc_x(boat[i])))
    # 8 shot/explosion slots: slots 0-3 -> missiles M0-M3, 4-7 -> players
    for s in range(8):
        if shot_life[s] == 0:
            continue
        y = max(8, 8 + 21 * 8 - min(120, shot_life[s] // 2))
        oam.append((y, 0x00, 0x20, sc_x(shot_x[s])))
    # keep only the leading real entries (players then shots); the runtime
    # zero-fills the rest of shadow OAM itself
    oam_n = 0
    for s in oam:
        if any(s):
            oam_n += 1
        else:
            break
    oam = oam[:oam_n]

    report = {
        "scenario": args.scenario, "frame": args.frame,
        "distinct_nes_colours": len(cnt), "backdrop": backdrop,
        "palettes": pal_bytes, "engine_palette_slot": ENGINE_SLOT,
        "palette_rule": "BG palette entry 0 = universal backdrop 0x21; a cell "
                        "uses the backdrop + its palette's 3 non-backdrop colours",
        "gtia_to_nes": {f"{k:02X}": v for k, v in sorted(GTIA_TO_NES.items())},
        "attr_merges": merges,
        "tile_conflicts": conflicts,
        "palette_fallbacks": fallbacks_p + design_fb,
        "folded_pixels": {f"{c:02X}": n for c, n in sorted(folded_px.items())},
        "folded_px_total": sum(folded_px.values()),
        "fold_cells": fold_cells,
        "fold_fallbacks": design_fb,
        "scroll_strip_miss": scroll_miss,
        "scroll_folded_pixels": {f"{c:02X}": n
                                 for c, n in sorted(scroll_folds.items())},
        "snapped_tiles": packed["snapped"],
        "conflict_at": packed["conflict_at"],
        "engine_masked": args.mask_engine_rows,
        "engine_slot_fallbacks": eng_fb,
        "attr_hw_bytes": len(attr_bytes),
        "unique_tiles": len(tile_list),
        "gt_base": gt_base,
        "chr_bytes": len(chr_bytes), "chr_budget": 8192,
        "scroll_row": SCROLL_ROW, "scroll_variants": len(scroll_idx),
        "oam_sprites_used": sum(1 for s in oam if s[1] != 0 or s[3] != 0),
    }
    if title_boat_info is not None:
        report["title_boats"] = title_boat_info
    if banner is not None:
        report["banner"] = {k: banner[k] for k in ("col0", "ncol", "tiles_added",
                                                   "codes", "row_len")}
    if tsub_info is not None:
        report["right_sub"] = tsub_info
    print(json.dumps(report, indent=1))

    scr_n = max(1, len(scroll_idx) * 32)
    out_c = ROOT / "src" / "nes" / f"gfx_display_{args.name}.c"
    out_h = ROOT / "src" / "nes" / f"gfx_display_{args.name}.h"
    with open(out_c, "w") as f:
        f.write(f"/* GENERATED by tools/gen_nes_display.py - {args.scenario} f{args.frame} */\n")
        f.write("#include \"gfx_display_%s.h\"\n\n" % args.name)
        f.write("const unsigned char gd_%s_chr[%d] = {" % (args.name, len(chr_bytes)))
        f.write(",".join(str(b) for b in chr_bytes))
        f.write("};\n\n")
        flat = [b for row in namemap for b in row]
        f.write("const unsigned char gd_%s_map[%d] = {" % (args.name, len(flat)))
        f.write(",".join(str(b) for b in flat))
        f.write("};\n\n")
        f.write("const unsigned char gd_%s_attr[%d] = {" % (args.name, len(attr_bytes)))
        f.write(",".join(str(b) for b in attr_bytes))
        f.write("};\n\n")
        pb = [b for p in pal_bytes for b in p]
        f.write("const unsigned char gd_%s_pal[16] = {" % args.name)
        f.write(",".join(str(b) for b in pb))
        f.write("};\n\n")
        scr_flat = [b for row in scroll_idx for b in row]
        scr_n = max(1, len(scr_flat))
        f.write("const unsigned char gd_%s_scroll[%d] = {" % (args.name, scr_n))
        f.write(",".join(str(b) for b in scr_flat) if scr_flat else "0")
        f.write("};\n\n")
        f.write("const unsigned char gd_%s_oam[%d] = {" % (args.name, 4 * oam_n))
        f.write(",".join(str(b) for s in oam for b in s))
        f.write("};\n")
        if banner is not None:
            f.write("\n/* type-7 SUPER SUB banner: BG tiles for nametable rows 19-20,\n"
                    " * cols GD_PLAY_BANNER_COL0.. (shown while $30A5 != 0; the\n"
                    " * restore table holds the plain play nametable tiles). */\n")
            f.write("const unsigned char gd_play_banner_map[%d] = {%s};\n"
                    % (len(banner["map"]), ",".join(str(x) for x in banner["map"])))
            f.write("const unsigned char gd_play_banner_restore[%d] = {%s};\n"
                    % (len(banner["restore"]),
                       ",".join(str(x) for x in banner["restore"])))
    with open(out_h, "w") as f:
        f.write("#ifndef GFX_DISPLAY_%s_H\n#define GFX_DISPLAY_%s_H\n" % (args.name.upper(), args.name.upper()))
        f.write("#define GD_%s_CHR_TILES %d\n" % (args.name.upper(), len(tile_list)))
        f.write("#define GD_%s_GT_BASE %d\n" % (args.name.upper(), gt_base))
        f.write("extern const unsigned char gd_%s_chr[];\n" % args.name)
        f.write("extern const unsigned char gd_%s_map[];\n" % args.name)
        f.write("extern const unsigned char gd_%s_attr[];\n" % args.name)
        f.write("extern const unsigned char gd_%s_pal[16];\n" % args.name)
        f.write("#define GD_%s_SCROLL_VARIANTS %d\n" % (args.name.upper(), len(scroll_idx)))
        f.write("extern const unsigned char gd_%s_scroll[%d];\n" % (args.name, scr_n))
        f.write("#define GD_%s_OAM_N %d\n" % (args.name.upper(), oam_n))
        f.write("extern const unsigned char gd_%s_oam[%d];\n" % (args.name, 4 * oam_n))
        if banner is not None:
            f.write("#define GD_PLAY_BANNER_ROW0 19\n")
            f.write("#define GD_PLAY_BANNER_COL0 %d\n" % banner["col0"])
            f.write("#define GD_PLAY_BANNER_NCOL %d\n" % banner["ncol"])
            f.write("#define GD_PLAY_BANNER_N %d\n" % len(banner["map"]))
            f.write("extern const unsigned char gd_play_banner_map[%d];\n" % len(banner["map"]))
            f.write("extern const unsigned char gd_play_banner_restore[%d];\n" % len(banner["restore"]))
        f.write("#endif\n")
    if args.emit_text:
        tiles, mapping = emit_text_glyphs(CS2)
        tc = ROOT / "src" / "nes" / "gfx_text.c"
        th = ROOT / "src" / "nes" / "gfx_text.h"
        flat = [b for t in tiles for b in t]
        with open(tc, "w") as f:
            f.write("/* GENERATED by tools/gen_nes_display.py --emit-text */\n")
            f.write('#include "gfx_text.h"\n\n')
            f.write("const unsigned char gd_text_chr[%d] = {" % len(flat))
            f.write(",".join(str(b) for b in flat))
            f.write("};\n\n")
            m = [0xFF] * 256
            for code, i in mapping.items():
                m[code] = i
            f.write("const unsigned char gd_text_map[256] = {")
            f.write(",".join(str(b) for b in m))
            f.write("};\n")
        with open(th, "w") as f:
            f.write("#ifndef GFX_TEXT_H\n#define GFX_TEXT_H\n")
            f.write("#define GT_TILES %d\n" % len(tiles))
            f.write("#define GT_BASE %d\n" % GT_BASE)
            f.write("extern const unsigned char gd_text_chr[];\n")
            f.write("extern const unsigned char gd_text_map[256];\n")
            f.write("#endif\n")
        print("wrote", tc, th)
    bd = ROOT / "build" / "stage3"
    bd.mkdir(parents=True, exist_ok=True)
    (bd / f"{args.name}_report.json").write_text(json.dumps(report, indent=1))
    print("wrote", out_c, out_h)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
