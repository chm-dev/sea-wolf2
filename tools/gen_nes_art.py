#!/usr/bin/env python3
"""Stage 2 asset pipeline, step 2: title frame -> NES tile data.

Reads the extracted 320x216 Atari title frame (step 1: tools/extract_title_frame.py)
and emits the NES background data committed under src/nes/:

    src/nes/gfx_title.h / gfx_title.c
        gfx_title_chr[]      2bpp pattern table (GBDK tile order), BG tiles 0..N
        gfx_title_map[]      32x30 nametable (rows 1..27 = the 27 Atari rows)
        gfx_title_attr[]     one palette index per 16x16 cell (16x15 = 240)
        gfx_title_pal[]      4 palettes x 4 NES palette-RAM colour indices

Layout rules (PORTING_PLAN.md gate G1, docs/atari_text_fit.md):
  * picture rows are resampled 0.8x horizontally:
        x_atari = floor((x_nes + 0.5) * 5 / 4) = (5*x_nes + 2) // 4
    (the mapping validated in tools/atari_dlkit.py::src_x_for_nes); row height
    stays 1:1 (8 scanlines -> one 8 px tile row).
  * text rows are detected (>= 8 ink runs per scanline) and reported, but in
    Stage 2 they are resampled 0.8x like the picture rows: a 1:1 port cannot
    fit them, because the title rows carry several labels side by side across
    more than 32 columns ("LEVEL:" / "SEAWOLF II" / "HIGH" on one line), and
    per-row run packing scrambles them (measured 2026-12-16).  The 1:1 text
    layout/reflow is Stage 3/5 work per docs/atari_text_fit.md; resampling
    keeps every glyph legible and correctly positioned in the meantime.
  * nametable rows 0, 28 and 29 are border: they show the border colour (the
    darkest kept colour), which the palette packer places like any other colour.

Row classification (text vs picture) is measured from the frame itself, not
from the static image's display list: the live display list is patched at
runtime and its row/kind table does not describe the captured screen (measured
2026-12-16: the captured title text sits in frame rows 13-16/18/25-26, while
the static display list claims rows 19/20/25/26).  A row is text when its
scanlines average >= 8 ink runs per line (glyph strokes); measured separation
on this frame: text rows 14.9-25.5 runs/line, picture rows 0.0-6.2.

Colour handling: every frame pixel maps to the nearest entry of the 64 colour
NES master palette (tools/check_palette_fit.py).  A 16x16 attribute cell may
only show the four colours of one NES palette, so the distinct colours are
grouped into at most four palettes of four colours (a cell's colours must all
fit one palette); colours that cannot be grouped are merged into their most
frequent companion (reported).  Tile pixels store the 2-bit palette slot.

Palette bytes are NES palette-RAM colour indices (6-bit value; nesdev wiki
"PPU palettes"), produced with the same packed-RGB -> index mapping GBDK uses
(gbdk/include/nes/rgb_to_nes_macro.h, RGB_TO_NES / RGB8).

Deterministic: fixed iteration order, no randomness, no timestamps.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from check_palette_fit import NES_PALETTE  # noqa: E402  (shared 64-colour table)

# NES palette RAM holds the 6-bit colour index (nesdev "PPU palettes": bits
# 5-4 value, bits 3-0 hue, $0F is black).  RGB_TO_NES is GBDK's packed-RGB ->
# index table verbatim (gbdk/include/nes/rgb_to_nes_macro.h), indexed by
# (r>>6) | ((g>>6) << 2) | ((b>>6) << 4) - the packing GBDK's RGB8() uses.
RGB_TO_NES = (
    0x1D, 0x06, 0x17, 0x16, 0x19, 0x18, 0x17, 0x27,
    0x2A, 0x29, 0x28, 0x27, 0x2A, 0x29, 0x29, 0x28,
    0x01, 0x04, 0x15, 0x15, 0x1C, 0x00, 0x15, 0x26,
    0x2B, 0x2A, 0x10, 0x26, 0x2B, 0x2A, 0x39, 0x38,
    0x02, 0x13, 0x14, 0x14, 0x11, 0x13, 0x10, 0x25,
    0x2C, 0x10, 0x3D, 0x36, 0x2C, 0x3B, 0x3A, 0x37,
    0x12, 0x13, 0x14, 0x24, 0x12, 0x22, 0x23, 0x24,
    0x21, 0x22, 0x32, 0x34, 0x2C, 0x3C, 0x3C, 0x20,
)

EX = ROOT / "assets" / "atari" / "extracted"
FRAME_PNG = EX / "screens" / "title_frame_atari.png"

NES_W, NES_H = 256, 216          # gameplay area: 32 x 27 tiles of 8 px
ATARI_W, ATARI_H = 320, 216
MAP_COLS, MAP_ROWS = 32, 30      # nametable: row 0 + 27 content + rows 28-29
CONTENT_Y = 1                    # nametable row holding display row 0
MAX_PALETTE_COLOURS = 4
CELLS_X, CELLS_Y = MAP_COLS // 2, MAP_ROWS // 2      # 16x15 attribute cells
TEXT_RUNS_PER_LINE = 8           # >= this many ink runs per scanline => text row

_SRC_X = np.arange(NES_W, dtype=np.int32)
_SRC_ATARI_X = (_SRC_X * 5 + 2) // 4      # 0.8x resample (verified mapping)
_PAL = np.array(NES_PALETTE, dtype=np.int32)


def nes_index(rgb) -> int:
    """RGB triple -> NES palette-RAM byte (6-bit colour index)."""
    return RGB_TO_NES[(rgb[0] >> 6) | ((rgb[1] >> 6) << 2) | ((rgb[2] >> 6) << 4)]


def row_stats(px, row: int):
    """(ink fraction, runs per scanline, longest run, dominant colour)."""
    y0 = row * 8
    hist: dict[tuple[int, int, int], int] = {}
    for y in range(y0, y0 + 8):
        for x in range(ATARI_W):
            c = px[x, y]
            hist[c] = hist.get(c, 0) + 1
    bg = max(hist.items(), key=lambda kv: (kv[1], kv[0]))[0]
    runs = 0
    longest = 0
    ink = 0
    for y in range(y0, y0 + 8):
        cur = 0
        for x in range(ATARI_W):
            if px[x, y] != bg:
                cur += 1
                ink += 1
            else:
                if cur:
                    runs += 1
                    longest = max(longest, cur)
                cur = 0
        if cur:
            runs += 1
            longest = max(longest, cur)
    return ink / (8 * ATARI_W), runs / 8, longest, bg


def is_text_row(px, row: int) -> bool:
    frac, runs, _longest, _bg = row_stats(px, row)
    return frac > 0 and runs >= TEXT_RUNS_PER_LINE


def reflow_map(px, row: int):
    """Diagnostics only (not used for sampling): per-column ink runs of one
    mode-2 row, and how a 1:1 fit into 32 columns would have to treat them."""
    _frac, _runs, _longest, bg = row_stats(px, row)
    y0 = row * 8
    colink = []
    for c in range(40):
        hit = False
        for x in range(c * 8, c * 8 + 8):
            for y in range(y0, y0 + 8):
                if px[x, y] != bg:
                    hit = True
                    break
            if hit:
                break
        colink.append(hit)
    runs = []
    start = None
    for c, v in enumerate(colink):
        if v and start is None:
            start = c
        elif not v and start is not None:
            runs.append((start, c - 1))
            start = None
    if start is not None:
        runs.append((start, 39))
    if not runs:
        return [-1] * 32, "blank row (no ink)"
    lo, hi = runs[0][0], runs[-1][1]
    span = hi - lo + 1
    out = [-1] * 32
    if span <= 32:
        off = (32 - span) // 2 - lo
        for c in range(lo, hi + 1):
            d = c + off
            if 0 <= d < 32:
                out[d] = c
        return out, f"re-centred by {off:+d} (ink cols {lo}..{hi}, span {span})"
    placed, cursor = [], 0
    for i, (a, b) in enumerate(runs):
        gap = 0 if i == 0 else a - runs[i - 1][1] - 1
        if cursor + gap + (b - a + 1) > 32:
            break
        cursor += gap + (b - a + 1)
        placed.append((a, b))
    off = (32 - cursor) // 2
    for a, b in placed:
        for c in range(a, b + 1):
            d = c - runs[0][0] + off
            if 0 <= d < 32:
                out[d] = c
    dropped = [f"{a}..{b}" for a, b in runs[len(placed):]]
    return out, (f"packed {len(placed)}/{len(runs)} runs into 32 cols "
                 f"(ink cols {lo}..{hi}, span {span}); dropped runs {dropped or 'none'}")


class Titler:
    """Samples the Atari frame into a 256x216 NES grid."""

    def __init__(self, frame: Image.Image):
        self.px = frame.load()
        self.text_rows = [r for r in range(27) if is_text_row(self.px, r)]

    def nes_rgb(self, nx: int, ny: int):
        # Stage 2: every row is resampled 0.8x horizontally (see the module
        # docstring: 1:1 text reflow scrambles rows that carry several labels
        # side by side, e.g. "LEVEL:" / "SEAWOLF II" / "HIGH").  The 1:1 text
        # layout is Stage 3/5 work per docs/atari_text_fit.md.
        row = ny // 8
        ax = int(_SRC_ATARI_X[nx])
        ay = row * 8 + (ny % 8)
        return self.px[min(max(ax, 0), ATARI_W - 1), min(max(ay, 0), ATARI_H - 1)]


def nearest_nes(rgb) -> int:
    d = ((_PAL[:, 0] - rgb[0]) ** 2 + (_PAL[:, 1] - rgb[1]) ** 2
         + (_PAL[:, 2] - rgb[2]) ** 2)
    return int(np.argmin(d))


def dist(a: int, b: int) -> int:
    return int(((_PAL[a] - _PAL[b]) ** 2).sum())


def cell_colour_sets(idx, border):
    """One frozenset of NES colours per 16x16 attribute cell (row-major).
    Border tile rows contribute the border colour."""
    cells = []
    for cy in range(CELLS_Y):
        for cx in range(CELLS_X):
            s = set()
            for ty in (cy * 2, cy * 2 + 1):
                sy = ty - CONTENT_Y
                for tx in (cx * 2, cx * 2 + 1):
                    if 0 <= sy < NES_H // 8:
                        for ly in range(8):
                            for lx in range(8):
                                s.add(idx[sy * 8 + ly][tx * 8 + lx])
                    else:
                        s.add(border)
            cells.append(frozenset(s))
    return cells


def _do_merge(idx, counts, log, a, b):
    keep = a if counts.get(a, 0) >= counts.get(b, 0) else b
    drop = b if keep == a else a
    log.append(f"${drop:02X} -> ${keep:02X}")
    counts[keep] = counts.get(keep, 0) + counts.pop(drop, 0)
    for row in idx:
        for x, c in enumerate(row):
            if c == drop:
                row[x] = keep


def pack_palettes(cells):
    """Group cell colour sets into <= 4 palettes of <= 4 colours."""
    sets = sorted({c for c in cells if c}, key=lambda s: (-len(s), sorted(s)))
    pals: list[frozenset] = []
    remaining = list(sets)
    while remaining and len(pals) < 4:
        seed = remaining.pop(0)
        pal = set(seed)
        changed = True
        while changed:
            changed = False
            for s in list(remaining):
                if len(pal | s) <= MAX_PALETTE_COLOURS:
                    pal |= s
                    remaining.remove(s)
                    changed = True
        pals.append(frozenset(pal))
    if remaining:
        return None, None
    cellpal = []
    for c in cells:
        found = next((i for i, p in enumerate(pals) if c <= p), None)
        if found is None:
            return None, None
        cellpal.append(found)
    return pals, cellpal


def fit_plan(idx, counts, border):
    """Merge colours until the cells pack into 4 palettes.

    Merge rule: among all colour pairs that share a 16x16 cell, merge the pair
    with the smallest NES RGB distance (the two most visually similar colours
    that the hardware forces together); keep the more used colour.

    Returns (palettes, cell_palette, slots, merge_log) where
    slots[(palette, colour)] = 0..3.
    """
    log: list[str] = []
    while True:
        cells = cell_colour_sets(idx, border)
        pals, cellpal = pack_palettes(cells)
        if pals is not None:
            total: dict[int, int] = {}
            for row in idx:
                for c in row:
                    total[c] = total.get(c, 0) + 1
            slots: dict[tuple[int, int], int] = {}
            for p, pal in enumerate(pals):
                members = sorted(pal, key=lambda c: (-total.get(c, 0), c))
                for i, c in enumerate(members):
                    slots[(p, c)] = i
            return pals, cellpal, slots, log
        # packing failed: merge the most visually similar entangled pair
        share: dict[tuple[int, int], int] = {}
        for cell in cells:
            l = sorted(cell)
            for i in range(len(l)):
                for j in range(i + 1, len(l)):
                    share[(l[i], l[j])] = share.get((l[i], l[j]), 0) + 1
        (a, b), _n = min(share.items(), key=lambda kv: (dist(*kv[0]), -kv[1]))
        _do_merge(idx, counts, log, a, b)


def tile_bytes(pattern) -> bytes:
    out = bytearray()
    for ly in range(8):
        lo = hi = 0
        for lx in range(8):
            bit = pattern[ly * 8 + lx]
            if bit & 1:
                lo |= 1 << (7 - lx)
            if bit & 2:
                hi |= 1 << (7 - lx)
        out.append(lo)
        out.append(hi)
    return bytes(out)


def c_array(name: str, data, per_line: int = 12) -> str:
    lines = [f"const uint8_t {name}[] = {{"]
    cur: list[str] = []
    for b in data:
        cur.append(f"0x{b:02X}")
        if len(cur) == per_line:
            lines.append("    " + ", ".join(cur) + ",")
            cur = []
    if cur:
        lines.append("    " + ", ".join(cur))
    lines.append("};")
    return "\n".join(lines)


def header_c(ntiles: int, backdrop: int) -> str:
    return f"""/* Generated by tools/gen_nes_art.py - do not edit by hand.
 * Seawolf II title screen background data (NES port, Stage 2).
 * Pattern data is GBDK 2bpp: low byte then high byte of each scanline.
 * Palette bytes are NES palette-RAM colour indices (6-bit value, nesdev
 * "PPU palettes"); GFX_TITLE_BACKDROP is the $3F00 backdrop colour index.
 */
#ifndef GFX_TITLE_H
#define GFX_TITLE_H

#include <stdint.h>

#define GFX_TITLE_CHR_TILES  {ntiles}
#define GFX_TITLE_CHR_BYTES  {ntiles * 16}
#define GFX_TITLE_MAP_COLS   32
#define GFX_TITLE_MAP_ROWS   30
#define GFX_TITLE_CONTENT_Y  1
#define GFX_TITLE_CELLS_X    16
#define GFX_TITLE_CELLS_Y    15
#define GFX_TITLE_BACKDROP   0x{backdrop:02X}

extern const uint8_t gfx_title_chr[];
extern const uint8_t gfx_title_map[];
extern const uint8_t gfx_title_attr[];
extern const uint8_t gfx_title_pal[];

#endif /* GFX_TITLE_H */
"""


def source_c(tile_list, map_rows, attr, pal_data) -> str:
    chr_data = bytearray()
    for pattern in tile_list:
        chr_data += tile_bytes(list(pattern))
    flat = [b for row in map_rows for b in row]
    return ("/* Generated by tools/gen_nes_art.py - do not edit by hand. */\n"
            "#include \"gfx_title.h\"\n\n"
            + c_array("gfx_title_chr", chr_data) + "\n\n"
            + c_array("gfx_title_map", flat) + "\n\n"
            + c_array("gfx_title_attr", attr) + "\n\n"
            + c_array("gfx_title_pal", pal_data) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--frame", default=str(FRAME_PNG))
    ap.add_argument("--out-header", default=str(ROOT / "src" / "nes" / "gfx_title.h"))
    ap.add_argument("--out-c", default=str(ROOT / "src" / "nes" / "gfx_title.c"))
    ap.add_argument("--preview", default=str(ROOT / "build" / "stage2" / "title_nes_preview.png"))
    ap.add_argument("--report", default=str(ROOT / "build" / "stage2" / "gen_nes_art_report.txt"))
    args = ap.parse_args()

    frame = Image.open(args.frame).convert("RGB")
    if frame.size != (ATARI_W, ATARI_H):
        raise SystemExit(f"frame {frame.size} != {(ATARI_W, ATARI_H)}; "
                         "run tools/extract_title_frame.py first")
    tj = Titler(frame)

    grid = [[tj.nes_rgb(nx, ny) for nx in range(NES_W)] for ny in range(NES_H)]
    counts: dict[int, int] = {}
    for row in grid:
        for rgb in row:
            i = nearest_nes(rgb)
            counts[i] = counts.get(i, 0) + 1
    idx = [[nearest_nes(rgb) for rgb in row] for row in grid]
    n_distinct = len(counts)

    # border colour: darkest kept colour (letterbox); re-pick if merged away
    border = min(counts, key=lambda c: (int(_PAL[c].sum()), c))
    pals = cellpal = slots = None
    for _attempt in range(4):
        pals, cellpal, slots, merge_log = fit_plan(idx, counts, border)
        if any(border in pal for pal in pals):
            break
        border = min({c for row in idx for c in row},
                     key=lambda c: (int(_PAL[c].sum()), c))
    else:
        raise SystemExit("could not keep a border colour")

    # ---- tiles ----------------------------------------------------------
    def slot_at(tx: int, ty: int, lx: int, ly: int) -> int:
        p = cellpal[(ty // 2) * CELLS_X + (tx // 2)]
        sy = ty - CONTENT_Y
        if not (0 <= sy < NES_H // 8):
            return slots[(p, border)]
        return slots[(p, idx[sy * 8 + ly][tx * 8 + lx])]

    tile_list: list[tuple] = []
    tile_index: dict[tuple, int] = {}
    map_rows: list[list[int]] = []
    for ty in range(MAP_ROWS):
        row = []
        for tx in range(MAP_COLS):
            pattern = tuple(slot_at(tx, ty, lx, ly) for ly in range(8) for lx in range(8))
            if pattern not in tile_index:
                tile_index[pattern] = len(tile_list)
                tile_list.append(pattern)
            row.append(tile_index[pattern])
        map_rows.append(row)

    # ---- attributes (one palette index per 16x16 cell) -----------------
    attr = bytearray(CELLS_X * CELLS_Y)
    for cy in range(CELLS_Y):
        for cx in range(CELLS_X):
            attr[cy * CELLS_X + cx] = cellpal[cy * CELLS_X + cx]

    # ---- palettes -------------------------------------------------------
    pal_data = bytearray(16)
    for p in range(4):
        members = sorted((c for (pp, c) in slots if pp == p), key=lambda c: slots[(p, c)])
        for slot in range(MAX_PALETTE_COLOURS):
            pal_data[p * 4 + slot] = (nes_index(NES_PALETTE[members[slot]])
                                      if slot < len(members) else 0x0F)
    backdrop_byte = nes_index(NES_PALETTE[border])

    Path(args.out_header).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_header).write_text(header_c(len(tile_list), backdrop_byte))
    Path(args.out_c).write_text(source_c(tile_list, map_rows, attr, pal_data))

    # ---- preview (2x nearest); unmapped slots stay magenta -------------
    prev = Image.new("RGB", (MAP_COLS * 16, MAP_ROWS * 16), (255, 0, 255))
    pp = prev.load()
    for ty in range(MAP_ROWS):
        for tx in range(MAP_COLS):
            p = attr[(ty // 2) * CELLS_X + (tx // 2)]
            members = sorted((c for (pp2, c) in slots if pp2 == p),
                             key=lambda c: slots[(p, c)])
            pattern = tile_list[map_rows[ty][tx]]
            for ly in range(8):
                for lx in range(8):
                    slot = pattern[ly * 8 + lx]
                    if slot >= len(members):
                        continue
                    rgb = NES_PALETTE[members[slot]]
                    for dy in range(2):
                        for dx in range(2):
                            pp[tx * 16 + lx * 2 + dx, ty * 16 + ly * 2 + dy] = rgb
    Path(args.preview).parent.mkdir(parents=True, exist_ok=True)
    prev.save(args.preview)

    report = [
        f"frame: {Path(args.frame).name} {frame.size}",
        f"text rows (runs/line >= {TEXT_RUNS_PER_LINE}): {tj.text_rows}",
        f"distinct NES colours in frame: {n_distinct}",
        f"palettes: {len(pals)}; merges: {', '.join(merge_log) if merge_log else 'none'}",
    ]
    for p, pal in enumerate(pals):
        members = sorted(pal, key=lambda c: slots[(p, c)])
        report.append("  palette " + str(p) + ": " + ", ".join(
            f"slot{slots[(p, c)]}=nes${nes_index(NES_PALETTE[c]):02X} rgb{NES_PALETTE[c]}"
            for c in members))
    report += [
        f"border/backdrop colour: nes${backdrop_byte:02X} rgb{NES_PALETTE[border]}",
        f"unique BG tiles: {len(tile_list)} -> CHR {len(tile_list) * 16} bytes",
        f"nametable: {MAP_COLS}x{MAP_ROWS} = {MAP_COLS * MAP_ROWS} bytes",
        f"attributes: {len(attr)} bytes (16x15 cells, one palette index each)",
        "text rows (resampled 0.8x in Stage 2; 1:1 layout is Stage 3/5):",
    ] + [f"  row {r}: {reflow_map(tj.px, r)[1]}" for r in tj.text_rows]
    text = "\n".join(report) + "\n"
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())