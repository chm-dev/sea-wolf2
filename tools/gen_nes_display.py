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

# Canonical NES master palette (hardware order, index = $3F-digit low 6 bits;
# same table tools/render_scene.py uses).  NOTE: an earlier hand-typed copy of
# this table here had shuffled entries, so every GTIA->NES mapping landed on
# the wrong hardware colour (sky rendered green etc.) - 2026-12-16 scene fix.
NES_PAL = [
    (0x7C, 0x7C, 0x7C), (0x00, 0x00, 0xFC), (0x00, 0x00, 0xBC), (0x44, 0x28, 0xBC),
    (0x94, 0x00, 0x84), (0xA8, 0x00, 0x20), (0xA8, 0x10, 0x00), (0x88, 0x14, 0x00),
    (0x50, 0x30, 0x00), (0x00, 0x78, 0x00), (0x00, 0x68, 0x00), (0x00, 0x58, 0x00),
    (0x00, 0x40, 0x58), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xBC, 0xBC, 0xBC), (0x00, 0x78, 0xF8), (0x00, 0x58, 0xF8), (0x68, 0x44, 0xFC),
    (0xD8, 0x00, 0xCC), (0xE4, 0x00, 0x58), (0xF8, 0x38, 0x00), (0xE4, 0x5C, 0x10),
    (0xAC, 0x7C, 0x00), (0x00, 0xB8, 0x00), (0x00, 0xA8, 0x00), (0x00, 0xA8, 0x44),
    (0x00, 0x88, 0x88), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xF8, 0xF8, 0xF8), (0x3C, 0xBC, 0xFC), (0x68, 0x88, 0xFC), (0x98, 0x78, 0xF8),
    (0xF8, 0x78, 0xF8), (0xF8, 0x58, 0x98), (0xF8, 0x78, 0x58), (0xFC, 0xA0, 0x44),
    (0xF8, 0xB8, 0x00), (0xB8, 0xF8, 0x18), (0x58, 0xD8, 0x54), (0x58, 0xF8, 0x98),
    (0x00, 0xE8, 0xD8), (0x78, 0x78, 0x78), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xF8, 0xF8, 0xF8), (0xA4, 0xE4, 0xFC), (0xB8, 0xB8, 0xF8), (0xD8, 0xB8, 0xF8),
    (0xF8, 0xB8, 0xF8), (0xF8, 0xA4, 0xC0), (0xF0, 0xD0, 0xB0), (0xFC, 0xE0, 0xA8),
    (0xF8, 0xD8, 0x78), (0xD8, 0xF8, 0x78), (0xB8, 0xF8, 0xB8), (0xB8, 0xF8, 0xD8),
    (0x00, 0xFC, 0xFC), (0xF8, 0xD8, 0xF8), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
]


def nes_nearest(rgb):
    best, bi = None, 0
    for i, p in enumerate(NES_PAL):
        d = sum((a - b) ** 2 for a, b in zip(rgb, p))
        if best is None or d < best:
            best, bi = d, i
    return bi


def gtia_to_nes(v):
    rgb = CMAP.get(v)
    return 0x0F if rgb is None else nes_nearest(rgb)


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
    rows 13-18 to mode 2), while HSCROL uses counter*2 physical pixels.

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
def build_palettes_engine(nes_idx, bgs, mask_rows):
    """Pack the frame's colours into <=4 BG palettes plus the HUD engine
    slots.  Picture cells get the greedy set-cover palette; HUD-owned 16x16
    cells (the ones the runtime streams glyphs into) get a dedicated slot
    [fill, ink, e1, e2]: colour 0/1 = fill/ink for the streamed [bg, fg] glyph
    tiles, e1/e2 keep the picture columns of the cell's *other* 8-row half
    readable (a cell spans two Atari rows; the HUD owns one).

    FIX: the engine slot is reserved BEFORE the picture cover runs, so the HUD
    never falls back to a picture palette (which rendered the play HUD teal).
    The engine pass runs only for masked (play) scenes; the title scene streams
    nothing and keeps picture art on every row."""
    engine_cells = frozenset((nt // 2, col // 2)
                             for (nt, col) in HUD_CELLS) if mask_rows \
        else frozenset()
    if not mask_rows:
        backdrop, pal_bytes, assign, merges, cnt = build_palettes(
            nes_idx, engine_cells)
        return backdrop, pal_bytes, assign, merges, cnt, []

    # group engine cells by their row fill
    owner = {}
    for (nt, col) in HUD_CELLS:
        owner.setdefault(nt, set()).add(col)
    by_fill = {}
    for nt in owner:
        by_fill.setdefault(bgs[nt - 1], []).append(nt)

    # Reserve one engine palette per fill, up front (highest slot first), so
    # the picture cover packs into the remaining slots.  ink = NES 0x0D (13):
    # the runtime streams inverse-video HUD glyphs, so colour 1 is the dark
    # block and colour 0 (fill) shows through the glyph holes -- the title /
    # Atari HUD look.
    reserved = set()
    preset = {}
    fill_slot = {}
    for fill, nts in sorted(by_fill.items()):
        extra = Counter()
        for nt in nts:
            cell = nt // 2
            cols = sorted({c for (t, c) in HUD_CELLS if t // 2 == cell})
            for o in (cell * 2, cell * 2 + 1):
                if o in owner:
                    continue
                py = (o - 1) * 8
                for col in cols:
                    for yy in range(8):
                        row = nes_idx[py + yy]
                        for xx in range(col * 8, col * 8 + 8):
                            v = row[xx]
                            if v != fill:
                                extra[v] += 1
        # The engine palette is [fill, ink=13, e1, e2]: the ink slot is the
        # black HUD block, so e1/e2 must be the two most common non-fill
        # colours OTHER than the ink.  Taking extra.most_common(2) verbatim
        # picked [gold, black] (black is already the ink) and dropped the
        # brown 8 the sub/boat detail pixels need, so the shared 16x16 cells
        # folded them (observed 2026-12-16: sub hull half sea-coloured).
        top2 = [c for c, _n in extra.most_common() if c != 13][:2]
        q = 3 - len(reserved)
        if q < 1:
            break  # keep at least one slot for the picture cover
        reserved.add(q)
        preset[q] = ([fill, 13] + top2 + [fill, fill])[:4]
        fill_slot[fill] = q

    backdrop, pal_bytes, assign, merges, cnt = build_palettes(
        nes_idx, engine_cells, reserved=frozenset(reserved), preset=preset)
    for (nt, col) in HUD_CELLS:
        fill = bgs[nt - 1]
        if fill in fill_slot:
            assign[(nt // 2, col // 2)] = fill_slot[fill]
    return backdrop, pal_bytes, assign, merges, cnt, []


def build_palettes(nes_idx, engine_cells=frozenset(), reserved=frozenset(),
                   preset=None):
    """Pack the frame's colours into <=4 BG palettes (4 entries each).

    A 16x16 attribute cell may use at most one palette, so every cell's colour
    set (<=4 colours incl. the backdrop-coloured pixels) must be a subset of
    some palette.  Greedy set-cover over the distinct cell colour-sets;
    leftovers are merged and reported (G4).  Cells in engine_cells are skipped
    by the cover (the HUD post-pass gives them dedicated slots).

    ``reserved`` names palette slots the picture cover must not use (the HUD
    engine reserves them up front); ``preset`` supplies the palette bytes for
    those reserved slots.  The cover then packs the picture into the remaining
    slots.
    """
    cnt = Counter()
    for y in range(216):
        for x in range(256):
            cnt[nes_idx[y][x]] += 1
    order = [c for c, _ in cnt.most_common()]
    backdrop = order[0]
    cells = {}
    for cy in range(15):
        for cx in range(16):
            s = set()
            for yy in range(cy * 16, min(cy * 16 + 16, 224)):
                if yy < 8:
                    continue
                for xx in range(cx * 16, cx * 16 + 16):
                    s.add(nes_idx[yy - 8][xx])
            cells[(cy, cx)] = s
    # candidate palettes = distinct cell colour-sets (padded to 4)
    cand = {}
    for s in cells.values():
        cand.setdefault(frozenset(s), s)
    slots = [z for z in range(4) if z not in reserved]
    chosen = []           # list of sets (len<=4)
    covered = set()
    while len(chosen) < len(slots):
        uncov = [k for k, s in cells.items()
                 if k not in covered and k not in engine_cells]
        if not uncov:
            break
        best, bestn = None, -1
        for cs, s in cand.items():
            n = sum(1 for k in uncov if cells[k] <= s)
            if n > bestn:
                bestn, best = n, cs
        if bestn <= 0:
            break
        chosen.append(cand[best])
        for k, s in cells.items():
            if k in engine_cells:
                continue
            if s <= cand[best]:
                covered.add(k)
    merges = sum(1 for k, s in cells.items()
                 if k not in engine_cells and k not in covered)
    # Canonical palette per distinct cell colour set: all cells sharing a set
    # share one palette index, so the CHR tile cache can dedup on colours
    # without cross-palette collisions.  Engine cells keep placeholder 0 and
    # are reassigned by the post-pass.
    canon = {}
    assign = {}
    for k, s in cells.items():
        if k in engine_cells:
            assign[k] = 0
            continue
        fs = frozenset(s)
        if fs not in canon:
            q = 0
            while q < len(chosen) and not fs <= chosen[q]:
                q += 1
            if q == len(chosen):
                # A cell the picture cover cannot complete may still fit one
                # of the reserved HUD engine palettes (they are real BG
                # palettes: e.g. the sub's lower half {sea, black, brown} fits
                # [sea, black, gold, brown]); use it before degrading.
                eng = [rz for rz in sorted(reserved)
                       if preset and rz in preset and fs <= set(preset[rz])]
                if eng:
                    canon[fs] = eng[0]
                    assign[k] = canon[fs]
                    continue
                # No palette fully covers this set (more distinct 2-colour
                # cells than the 4 hardware pallettes).  Best-fit: take the
                # palette sharing the most colours; the grid encoder folds
                # the remainder into slot 0 and counts it as a conflict.
                q = max(range(len(chosen)),
                        key=lambda qi: len(fs & set(chosen[qi])))
                merges += 1
            canon[fs] = slots[q]
        assign[k] = canon[fs]
    pal_bytes = [None] * 4
    for i, cs in enumerate(chosen):
        lst = sorted(cs, key=lambda c: -cnt[c])
        while len(lst) < 4:
            lst.append(backdrop)
        pal_bytes[slots[i]] = lst[:4]
    for z in reserved:
        pal_bytes[z] = list((preset or {}).get(z, [backdrop] * 4))
    for z in range(4):
        if pal_bytes[z] is None:
            pal_bytes[z] = [backdrop, backdrop, backdrop, backdrop]
    return backdrop, pal_bytes, assign, merges, cnt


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


def quantize_cells(nes_idx, max_cols=4, rounds=12):
    """Flatten any 16x16 cell with more colours than one palette can hold by
    folding its rarest colour into the cell's dominant one (globally, so other
    cells stay consistent).  Only triggers on the dithered horizon band; the
    effect is a slightly coarser dither there (documented in STAGE5_FLOW.md)."""
    for _ in range(rounds):
        worst = None
        for cy in range(15):
            for cx in range(16):
                cnt = Counter()
                for yy in range(cy * 16, min(cy * 16 + 16, 224)):
                    if yy < 8:
                        continue
                    for xx in range(cx * 16, cx * 16 + 16):
                        cnt[nes_idx[yy - 8][xx]] += 1
                if len(cnt) > max_cols:
                    worst = (cy, cx, cnt)
                    break
            if worst:
                break
        if worst is None:
            break
        cy, cx, cnt = worst
        ordered = sorted(cnt.items(), key=lambda kv: -kv[1])
        keep = [c for c, _ in ordered[:max_cols]]
        drop = [c for c, _ in ordered[max_cols:]]
        target = ordered[0][0]
        mapping = {c: target for c in drop}
        for yy in range(216):
            row = nes_idx[yy]
            for xx in range(256):
                if row[xx] in mapping:
                    row[xx] = mapping[row[xx]]
        del keep
    return nes_idx


# Nametable cells the runtime HUD streams (mirror of nes_hud.c hud_row /
# hud_col, same order).  NT row = Atari visible row + 1.  The bake resamples
# the mode-2 HUD rows 1:1 (NES col == Atari col), and the NES nametable is
# only 32 columns wide, so Atari columns >= 32 fall off the nametable and are
# not streamed (the P1 SCORE label / P1 score blocks and the last message
# digit live there on the Atari; see the report).  Within cols 0..31:
#   NT 20 (vis 19) cols  0..22  bonus message row (text 0-18, digits 19-22)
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
    [(20, c) for c in range(0, 23)]     # bonus message row: text 0-18, digits 19-22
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
    """Flatten the HUD-owned 16x16 cells to their row's dominant colour;
    returns {atari row: fill}.  Picture columns of the same rows keep their
    art and their own palette; glyphs stream over the owned cells."""
    fills = {}
    for r in ENGINE_ROWS:
        allc = Counter()
        for y in range(8):
            allc.update(nes_img[r * 8 + y])
        fills[r] = allc.most_common(1)[0][0]
    if 24 in fills and 25 in fills:
        fills[24] = fills[25]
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
    # Stage 5: flatten over-wide cells first (mask fill colours then agree),
    # then flatten the rows/cells the runtime text engine owns
    nes_idx = quantize_cells(nes_idx)
    def pack(nes_work):
        """One packing pass over a colour-index frame: engine-row mask,
        palette cover, tile cache, nametable.  Returns everything the emit
        stage needs plus the tile list (scene tiles only)."""
        bgs = (mask_engine_cells(nes_work)
               if args.mask_engine_rows else {})
        backdrop, pal_bytes, cellpal, merges, cnt, eng_fb = (
            build_palettes_engine(nes_work, bgs, args.mask_engine_rows))
        fallbacks = [0]

        def palette_for(colours, cy, cx):
            pi = cellpal.get((cy, cx), 0)
            pal = pal_bytes[pi]
            lm = {c: i for i, c in enumerate(pal)}
            if all(c in lm for c in colours):
                return pi, pal
            # The assigned palette must cover the cell by construction;
            # reaching here means build_palettes and the grid disagree.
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
                    pi, pal = palette_for(colours, cy, c // 2)
                    lm = {cc: i for i, cc in enumerate(pal)}
                    rowg.append(tuple(lm.get(cc, 0) for cc in colours))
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
                "snapped": snapped}

    packed = pack([row[:] for row in nes_idx])
    backdrop = packed["backdrop"]
    pal_bytes = packed["pal_bytes"]
    cellpal = packed["cellpal"]
    merges = packed["merges"]
    cnt = packed["cnt"]
    eng_fb = packed["eng_fb"]
    fallbacks_p = packed["fallbacks"]
    conflicts = packed["conflicts"]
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
        "palettes": pal_bytes, "attr_merges": merges,
        "tile_conflicts": conflicts, "palette_fallbacks": fallbacks_p,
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
