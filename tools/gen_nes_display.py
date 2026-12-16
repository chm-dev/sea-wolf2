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
from analyse_display import load_scenario, reconstruct, regs_at  # noqa: E402

IMAGE = K.load_image()
CS4 = IMAGE[0x3800 - 0x0400: 0x3C00 - 0x0400]     # mode-4 charset ($3800)
CS2 = IMAGE[0x2000 - 0x0400: 0x2400 - 0x0400]     # mode-2 charset ($2000)

# GTIA value -> RGB (tools/check_palette_fit.py; the three unresolved values
# use the documented medians, flagged provisional = G4 item).
CMAP = {0x36: (0xAD, 0x52, 0x16), 0x38: (0xC8, 0x6D, 0x39),
        0x3A: (0xF0, 0x93, 0x65), 0x3C: (0xFF, 0xB6, 0x8C),
        0x94: (0x00, 0x48, 0x9D), 0x96: (0x00, 0x6E, 0xC5),
        0x98: (0x2A, 0x88, 0xE0), 0x00: (0x00, 0x0E, 0x4D),
        0x0C: (0x00, 0x5F, 0x00), 0x0E: (0x00, 0x5F, 0x00),
        0x04: (0x00, 0x6E, 0xC5), 0x24: (0x2A, 0x6E, 0x9D),
        0x2A: (0x00, 0x5F, 0x9D)}

NES_PAL = [
    (0x80, 0x80, 0x80), (0x00, 0x30, 0xA8), (0x00, 0x90, 0xF8), (0x68, 0xC0, 0xFC),
    (0x90, 0x40, 0xFC), (0xE0, 0x00, 0x68), (0xF8, 0x00, 0x58), (0xF8, 0x18, 0x08),
    (0xD8, 0x28, 0x00), (0xC8, 0x4C, 0x0C), (0xBC, 0x70, 0x00), (0x00, 0xB8, 0x00),
    (0x00, 0xA8, 0x00), (0x00, 0xA8, 0x44), (0x00, 0x88, 0x88), (0x00, 0x00, 0x00),
    (0xFC, 0xFC, 0xFC), (0x58, 0x98, 0xFC), (0x88, 0xB8, 0xFC), (0xD8, 0xC0, 0xFC),
    (0xE8, 0xA8, 0xFC), (0xF8, 0xA8, 0xC0), (0xF8, 0xB0, 0x90), (0xF8, 0xD8, 0x78),
    (0x60, 0xF8, 0x98), (0x98, 0xF8, 0x98), (0xF8, 0xF8, 0xB8), (0xF8, 0xE0, 0xA0),
    (0xF8, 0xC8, 0x98),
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
    scr, disp = regions["scr"], regions["disp"]
    seq = K.row_lms_sequence(K.build_row_table(disp))
    lms, cnt = list(seq), [0] * 27
    if frame_state is not None:
        hi = [r for r in range(27) if row_table[r].get("hscrol_idx") is not None]
        for i, r in enumerate(hi):
            lms[r] = frame_state["x"][i]
            cnt[r] = frame_state["c"][i]
    img = [[0] * 320 for _ in range(216)]
    for r in range(27):
        rt = row_table[r]
        regs = regs_at(min(r * 8, 215))
        kind, l = rt["kind"], lms[r]
        if kind == "blank" or l is None:
            for ly in range(8):
                for x in range(320):
                    img[r * 8 + ly][x] = regs["BK"]
            continue
        if 0x0500 <= l < 0x0600:
            buf, off = disp, l - 0x0500
        else:
            buf, off = scr, l - 0x2500
        for ly in range(8):
            y = r * 8 + ly
            for gx in range(40):
                i = off + ly * 40 + gx
                code = buf[i] if 0 <= i < len(buf) else 0
                if kind == "mode4":
                    inv = code & 0x80
                    g = code & 0x7F
                    gb = CS4[g * 8 + ly]
                    for lp in range(4):
                        ci = (gb >> (6 - 2 * lp)) & 3
                        if inv:
                            ci = 3 - ci
                        reg = ("BK", "PF0", "PF1", "PF2")[ci]
                        for s in range(2):
                            x = gx * 8 + lp * 2 + s
                            if x < 320:
                                img[y][x] = regs[reg]
                else:
                    px = 1 if code & 0x80 else 0
                    inv = code & 0x80
                    if inv:
                        px = 1 - px
                    # mode-2: bit sets = PF1 over BK
                    for lp in range(8):
                        b = 0x80 >> lp
                        on = 1 if code & b else 0
                        if inv:
                            on = 1 - on
                        reg = "BK" if on == 0 else "PF1"
                        x = gx * 8 + lp
                        if x < 320:
                            img[y][x] = regs[reg]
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


# ------------------------------------------------------------------ palettes
def build_palettes_engine(nes_idx, bgs):
    """Stage 5: the original greedy packer (0 merges on the masked frame),
    then an engine post-pass.  Each engine cell row-pair gets a palette whose
    first two entries are [bg, foreground] so the runtime glyph tiles
    (colour 0 = bg, colour 1 = fg) render light-on-dark.  A shared slot is
    only ever REORDERED (free for picture cells); a dedicated one is taken
    from an unused (padding) slot.  Never steals from a used slot."""
    backdrop, pal_bytes, assign, merges, cnt = build_palettes(nes_idx)

    def lum(c):
        r, g, b = NES_PAL[c]
        return r + g + b

    brightest = max(cnt, key=lum)
    eng = {}
    for r in ENGINE_ROWS:
        cy = (8 + 8 * r) // 16
        eng.setdefault(cy, []).append(r)
    usage = Counter()
    for (cy, _x), p in assign.items():
        if cy not in eng:
            usage[p] += 1
    pad = [p for p in range(4) if usage[p] == 0]
    taken = set()
    for cy in sorted(eng):
        rows = eng[cy]
        bg = bgs[rows[0]]
        cand = [p for p in range(4)
                if p not in taken and bg in pal_bytes[p]
                and len(set(pal_bytes[p]) - {bg}) >= 1]
        if cand:
            p = min(cand)
        elif pad:
            p = pad.pop(0)
            pal_bytes[p] = [bg, brightest,
                            pal_bytes[p][2] if len(pal_bytes[p]) > 2 else bg,
                            bg]
        else:
            p = min(range(4), key=lambda q: usage[q])
        pal = pal_bytes[p]
        fg = max((c for c in set(pal) if c != bg), key=lum)
        pal_bytes[p] = [bg, fg] + [c for c in pal if c != bg and c != fg]
        pal_bytes[p] = (pal_bytes[p] + [bg] * 4)[:4]
        taken.add(p)
        for key in list(assign):
            if key[0] == cy:
                assign[key] = p
    return backdrop, pal_bytes, assign, merges, cnt

def fs_key(s):
    return frozenset(s)


def build_palettes(nes_idx):
    """Pack the frame's NES colours into <=4 BG palettes (4 entries each).

    A 16x16 attribute cell may use at most one palette, so every cell's colour
    set (<=4 colours incl. the backdrop-coloured pixels) must be a subset of
    some palette.  Greedy set-cover over the distinct cell colour-sets;
    leftovers are merged and reported (G4).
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
    chosen = []           # list of sets (len<=4)
    covered = set()
    while len(chosen) < 4:
        uncov = [k for k, s in cells.items() if k not in covered]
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
            if s <= cand[best]:
                covered.add(k)
    merges = sum(1 for k in cells if k not in covered)
    assign = {}
    for k, s in cells.items():
        pi = 0
        for i, cs in enumerate(chosen):
            if s <= cs:
                pi = i
                break
        assign[k] = pi
    pal_bytes = []
    for cs in chosen:
        lst = sorted(cs, key=lambda c: -cnt[c])
        while len(lst) < 4:
            lst.append(backdrop)
        pal_bytes.append(lst[:4])
    while len(pal_bytes) < 4:
        pal_bytes.append([backdrop, backdrop, backdrop, backdrop])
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
# Rows the runtime text engine owns (docs/STAGE5_FLOW.md): 15 (rank word +
# high-score digits), 20 (bonus message), 25/26 (HUD).  The bake masks those
# cells/rows to their background so the engine can stream glyphs in over them.
ENGINE_ROWS = (15, 20, 25, 26)
# row -> Atari column spans masked on that row (None = whole row)
ENGINE_MASKS = {15: ((2, 10), (32, 38)), 20: None, 25: None, 26: None}
# glyph tiles the engine needs (screen codes, incl. inverse variants); order
# is fixed and mirrored by src/nes/gfx_text.h (GT_TILE_<code> = index)
TEXT_CODES = ([0x00, 0x01, 0x02, 0x03]
              + [0x10 + i for i in range(10)]
              + [0x21, 0x22, 0x23, 0x24, 0x25, 0x27, 0x29, 0x2C,
                 0x2D, 0x2E, 0x2F, 0x32, 0x33, 0x34, 0x35, 0x38]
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


def mask_engine_rows(nes_img, white):
    """Flatten engine-owned cells/rows to their background colour; returns
    per-row background colours (Atari row -> NES colour index).  Rows 25/26
    share one background so the HUD palette stays a single [bg, WHITE] pair.
    nes_img rows are NES pixel rows: Atari row r = pixel rows r*8..r*8+7."""
    bgs = {}
    fills = {}
    for r in ENGINE_ROWS:
        spans = ENGINE_MASKS[r]
        pix = [nes_img[r * 8 + y] for y in range(8)]
        if spans is None:
            allc = Counter()
            for row in pix:
                allc.update(row)
            fills[r] = allc.most_common(1)[0][0]
        else:
            outside = [row[x] for row in pix for x in range(256)
                       if not any(a * 8 <= K.src_x_for_nes(x) < (b + 1) * 8
                                  for a, b in spans)]
            fills[r] = (Counter(outside).most_common(1)[0][0]
                        if outside else white)
    if 25 in fills and 26 in fills:
        fills[25] = fills[26]
    for r in ENGINE_ROWS:
        spans = ENGINE_MASKS[r]
        bgs[r] = fills[r]
        if spans is None:
            for y in range(8):
                nes_img[r * 8 + y] = [fills[r]] * 256
        else:
            for x in range(256):
                if any(a * 8 <= K.src_x_for_nes(x) < (b + 1) * 8
                       for a, b in spans):
                    for y in range(8):
                        nes_img[r * 8 + y][x] = fills[r]
    return bgs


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
    ap.add_argument("--tile-cap", type=int, default=GT_BASE,
                    help="scene tile index cap (engine glyphs live above it)")
    ap.add_argument("--emit-text", action="store_true",
                    help="also write src/nes/gfx_text.{c,h} (engine glyphs)")
    args = ap.parse_args()

    trace = ROOT / "tests" / "data" / f"atari_trace_{args.scenario}.json"
    d, regions = reconstruct(trace, args.frame)
    sc = load_scenario(args.scenario)
    row_table = sc["row_table"]
    frame_state = next((f for f in sc["frames"] if f["f"] == args.frame), None)

    img = decode_atari(regions, row_table, frame_state)
    text_rows = {r for r in range(27) if row_table[r]["kind"] == "mode2"}
    nes = resample(img, text_rows)
    nes_idx = [[gtia_to_nes(v) for v in row] for row in nes]
    # Stage 5: flatten over-wide cells first (mask fill colours then agree),
    # then flatten the rows/cells the runtime text engine owns
    nes_idx = quantize_cells(nes_idx)
    bgs = mask_engine_rows(nes_idx, nes_nearest((255, 255, 255)))

    backdrop, pal_bytes, cellpal, merges, cnt = build_palettes_engine(
        nes_idx, bgs)

    # global NES colour -> palette-entry index within its palette; we assign
    # each tile a palette from its 16x16 cell and map colours through it.
    def local_map(pal):
        return {c: i for i, c in enumerate(pal)}

    # ---- tile cache with explicit indices --------------------------------
    tile_cache = {}          # colours-key -> (index, bytes, pal)
    tile_list = []           # index -> bytes
    next_tile = [0]

    def add_tile(colours, pal):
        key = tuple(colours)
        hit = tile_cache.get(key)
        if hit:
            return hit[0]
        if next_tile[0] >= args.tile_cap:      # engine glyphs live above cap
            return 0
        loc = [0] * 64
        lm = {c: i for i, c in enumerate(pal)}
        for i, c in enumerate(colours):
            loc[i] = lm.get(c, 0)
        idx = next_tile[0]
        next_tile[0] += 1
        tile_cache[key] = (idx, tile_bytes(loc), pal)
        tile_list.append(tile_bytes(loc))
        return idx

    def palette_for(colours, cy, cx):
        pi = cellpal.get((cy, cx), 0)
        pal = pal_bytes[pi]
        lm = {c: i for i, c in enumerate(pal)}
        if all(c in lm for c in colours):
            return pi, pal
        for q in range(4):
            pal2 = pal_bytes[q]
            lm2 = {c: i for i, c in enumerate(pal2)}
            if all(c in lm2 for c in colours):
                return q, pal2
        return pi, pal

    namemap = [[0] * 32 for _ in range(30)]
    conflicts = 0
    attr = [[0] * 16 for _ in range(15)]
    for gr in range(27):
        for gc in range(32):
            cy = (8 + 8 * gr) // 16
            cx = gc // 2
            attr[cy][cx] = cellpal.get((cy, cx), 0)
            colours = [nes_idx[gr * 8 + ly][gc * 8 + lx] for ly in range(8) for lx in range(8)]
            pi, pal = palette_for(colours, cy, cx)
            lm = {c: i for i, c in enumerate(pal)}
            if any(c not in lm for c in colours):
                conflicts += 1
            namemap[gr + 1][gc] = add_tile(colours, pal)
    # border tile: reuse an existing uniform tile if there is one (saves CHR)
    blank = 0
    for i, tb in enumerate(tile_list):
        if len(set(tb[0:8])) == 1 and len(set(tb[8:16])) == 1:
            blank = i
            break
    for r in (0, 28, 29):
        for c in range(32):
            namemap[r][c] = blank

    # ---- option-A pre-shifted scroll strips (one representative row) -----
    # Fine HSCROL 0..3 = 0,2,4,6 Atari physical px.  A full pre-shifted strip
    # for the 8 HSCROL row-pairs is infeasible (measured 10,524 moving tiles
    # vs the 512-tile / 8 KiB CHR budget, display_variants.json), and even a
    # single row's 4 fine variants (128 tiles) only fit when the base scene is
    # <=128 tiles, which it is not.  We therefore emit the four fine variants
    # for the player-0 row only when they fit in the 256-index nametable tile
    # space; otherwise scroll is disabled and the moving rows are left to the
    # dirty-tile path (Stage 4).  See docs/STAGE3_DISPLAY.md.
    SCROLL_ROW = 21
    scroll_idx = []
    if next_tile[0] + 128 <= 256:
        for f in range(4):
            hpx = 2 * f
            row_tiles = []
            cy = (8 + SCROLL_ROW * 8) // 16
            for c in range(32):
                colours = []
                for ly in range(8):
                    for lx in range(8):
                        sx = min(319, K.src_x_for_nes(c * 8 + lx) + hpx)
                        colours.append(gtia_to_nes(img[SCROLL_ROW * 8 + ly][sx]))
                pi, pal = palette_for(colours, cy, c // 2)
                row_tiles.append(add_tile(colours, pal))
            scroll_idx.append(row_tiles)

    # NES attribute byte: the 2-bit palette index is replicated over the four
    # 8x8 quadrants of the 16x16 cell (bits 0-1,2-3,4-5,6-7).
    attr_bytes = [(p | p << 2 | p << 4 | p << 6) for row in attr for p in row]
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
        "tile_conflicts": conflicts,
        "unique_tiles": next_tile[0],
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
        f.write("#define GD_%s_CHR_TILES %d\n" % (args.name.upper(), next_tile[0]))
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
