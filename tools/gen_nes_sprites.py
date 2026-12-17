#!/usr/bin/env python3
"""NES sprite set for the play object layer (docs/PLAY_OBJECTS_SPEC.md §7).

Every art asset is derived byte-exact from the Atari image
(assets/atari/extracted/mem_0400_3BFF.bin), the mode-4 charset
(assets/atari/extracted/charset_mode4.bin) or the decoded golden frame
(play_idle f1) - no redrawn art:

  * ships / explosion targets: target-slot glyph tables $2556..$25D6 (8+8
    screen codes per type, mode-4 charset $3800): normal glyphs colour
    PF0 brown 0x24 / PF1 grey 0x04 / PF2 gold 0x2A -> NES palette 2
    [21,2D,07,27] index 2/1/3; inverse glyphs (bit7) PF0/PF1/PF3 ->
    palette 3 [0F,0D,2D,07] index 3/2/1.
  * mines: wave-column glyphs $B5/$B6 (top 8 rows) + $B7 at +1 (rows 8..11),
    black PF3 -> palette 3 index 1.
  * shots: P0 missile glyphs $1F42/$1F4A/$1F52 masked by slot bits (4 px
    band / 2 px left dash, 5 or 4 rows); P0 draws them black (palette 3
    index 1), P1 gold (palette 1 index 1 = 0x27).  Same shape tiles.
  * clouds: PMG player shapes $0945/$094D/$0955/$095D (8 bits x 2 px =
    16 px wide, 8 rows) - P0/P1 colour 0x0C, P2/P3 colour 0x0E -> sprite
    palette 0 [3D, 20, ..].
  * player submarines: lifted out of the decoded play_idle f1 frame
    (left black rows 160..175 cols 6..12; right gold rows 176..191
    cols 19..25) - 8x16 column pairs.

All tiles are NES planar 2bpp (8 bytes plane 0 then 8 bytes plane 1) and
live in the switchable bank (file name gfx_display_* -> build.ps1 -Wf-bo1):
the play scene draws them with 8x16 sprites (tile index even = top,
odd = bottom).  The fixed-bank gfx_sprites.* only keeps the small
palette/constant header and the 15 legacy sprite slots the boot plan
reserves before the title tiles (GFX_SPR_TILES = 15, unused).

Layout of gfx_lsub_chr (tile GFX_LSUB_BASE = 48 onward, uploaded by the
existing boot-plan chunk as GFX_LSUB_TILES*16 bytes):

  48..61   left black sub: 7 column pairs (top,bottom)
  62..75   right gold sub (play): 7 column pairs
  76..123  ship/explosion arts 0..9 (2 tiles per sprite column)
  then     mine (1 pair), shots (3 pairs), clouds (4 x 2 pairs)

Deterministic: rerunning produces byte-identical output.
"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parent.parent
IMG = (ROOT / "assets" / "atari" / "extracted" / "mem_0400_3BFF.bin").read_bytes()
CH4 = (ROOT / "assets" / "atari" / "extracted" / "charset_mode4.bin").read_bytes()
sys.path.insert(0, str(ROOT / "tools"))

LSUB_ROWS = (160, 175)
LSUB_COLS = (6, 12)
GFX_LSUB_BASE_T = 48            # first CHR tile of gfx_lsub_chr (after 15+33)
LSUB_X0 = 96                    # state $308D init (px units)
LSUB_Y0 = 167                   # OAM y (= screen row 160 + 7)
LSUB_COLOUR = {0x0D: 1, 0x2D: 2, 0x07: 3}      # palette 3 ordering
PSUB_ROWS = (176, 191)
PSUB_COLS = (19, 25)
PSUB_X0 = 160
PSUB_Y0 = 183
PSUB_COLOUR = {0x2D: 1, 0x07: 2, 0x27: 3}      # palette 2 ordering
LSUB_PALETTE = [0x0F, 0x0D, 0x2D, 0x07]
PSUB_PALETTE = [0x21, 0x2D, 0x07, 0x27]
PAL1 = [0x0F, 0x27, 0x17, 0x12]                # sprite palette 1 (P1 shots 0x27)
PAL0 = [0x3D, 0x20, 0x0F]                      # sprite palette 0 entries 1..3 (clouds)
LSUB_PROPS = 0x03
PSUB_PROPS = 0x02
MINE_PROPS = 0x03
SHOT0_PROPS = 0x03
SHOT1_PROPS = 0x01
CLOUD_PROPS = 0x00

# ship art sets, in art-id order: (source table OR (table, rowA offset, rowB offset))
# Type map: 1/2 -> art 0, 3/4 -> art 1, 5 -> 2, 6 -> 3, 7 -> 4/5/6 by ctr
# ($2596 < $40, $25A6 < $80, $25B6 else), 8 -> 7, 9 -> 8, 10 -> 9.
SHIP_ART_SRC = (0x2556, 0x2566, 0x2576, 0x2586, 0x2596, 0x25A6, 0x25B6,
                0x25C6, 0x25E6, 0x25D6)
INVERSE_ART = (False, False, False, False, True, True, True, False, True, True)
TYPE_ART = (0xFF, 0, 0, 1, 1, 2, 3, 4, 7, 8, 9)
# normal-art glyph patterns -> NES palette 2 index; inverse -> palette 3 index
SHIP_CI_NORM = {1: 2, 2: 1, 3: 3}      # PF0 brown ->2, PF1 grey ->1, PF2 gold ->3
SHIP_CI_INV = {1: 3, 2: 2, 3: 1}       # PF0 brown ->3, PF1 grey ->2, PF3 black ->1


def rd(addr, n):
    return IMG[addr - 0x0400: addr - 0x0400 + n]


def encode_tile(pat):
    """8x8 colour-index tuple (row-major, 0..3) -> 16 NES CHR bytes
    (planar: 8 bytes bit plane 0 rows 0..7, then 8 bytes bit plane 1)."""
    lo = [0] * 8
    hi = [0] * 8
    for ly in range(8):
        for lx in range(8):
            ci = pat[ly * 8 + lx]
            if ci & 1:
                lo[ly] |= 0x80 >> lx
            if ci & 2:
                hi[ly] |= 0x80 >> lx
    return lo + hi


# ---- golden play frame (play_idle f1) -> NES colour-index frame ------------
def nes_play_frame():
    """Decode play_idle f1 exactly as the play scene generator does:
    ANTIC decode -> 0.8x resample -> NES colour indices (rows 216 x 256)."""
    import atari_dlkit as K
    import gen_nes_display as G
    from analyse_display import reconstruct, load_scenario
    path = ROOT / "tests" / "data" / "atari_trace_play_idle.json"
    _d, regions = reconstruct(path, 1)
    sc = load_scenario("play_idle")
    fs = next(f for f in sc["frames"] if f["f"] == 1)
    img = G.decode_atari(regions, sc["row_table"], fs)
    live = K.build_row_table(regions["disp"])
    text_rows = {r for r in range(27) if live[(r + 1) % 27]["kind"] == "mode2"}
    nes = G.resample(img, text_rows)
    return [[G.gtia_to_nes(v) for v in row] for row in nes]


def sub_pairs(nes_idx, rows, cols, colour, water, label):
    """8x16 column pairs for a player submarine region: for every 8-px
    column in `cols`, the top (rows[0]..+7) and bottom (+8..+15) tile
    patterns, colour-index-mapped, verified to reconstruct the frame."""
    y_first = rows[0]
    tiles = []
    for col in range(cols[0], cols[1] + 1):
        for half in (0, 1):
            pat = []
            for ly in range(8):
                row = nes_idx[y_first + half * 8 + ly]
                for lx in range(8):
                    v = row[col * 8 + lx]
                    if v == water:
                        pat.append(0)
                    else:
                        ci = colour.get(v)
                        if ci is None:
                            raise SystemExit("%s: unexpected colour %02X at (%d,%d)"
                                             % (label, v, col * 8 + lx, y_first + half * 8 + ly))
                        pat.append(ci)
            tiles.append(tuple(pat))
    # verify
    seen = {}
    for col in range(cols[0], cols[1] + 1):
        for half in (0, 1):
            ti = tiles[(col - cols[0]) * 2 + half]
            for ly in range(8):
                for lx in range(8):
                    ci = ti[ly * 8 + lx]
                    want = nes_idx[y_first + half * 8 + ly][col * 8 + lx]
                    if ci == 0:
                        if want != water:
                            raise SystemExit("%s: missing pixel at (%d,%d)"
                                             % (label, col * 8 + lx, y_first + half * 8 + ly))
                    else:
                        nv = {1: None, 2: None, 3: None}
                        # ci -> NES colour via reverse colour map
                        for c, i in colour.items():
                            nv[i] = c
                        if nv[ci] != want:
                            raise SystemExit("%s: colour mismatch at (%d,%d)"
                                             % (label, col * 8 + lx, y_first + half * 8 + ly))
                        seen[want] = seen.get(want, 0) + 1
    return tiles, seen


# ---- target ship / explosion art (mode-4 charset glyph tables) -----------
def ship_grid(src):
    """16 rows x 64 Atari px colour-pattern grid (0 none, 1..3 pattern)."""
    codes = rd(src, 16)
    g = [[0] * 64 for _ in range(16)]
    for r in range(2):
        for ci in range(8):
            c = codes[r * 8 + ci]
            base = (c & 0x7F) * 8
            for ly in range(8):
                b = CH4[base + ly]
                for lp in range(4):
                    v = (b >> (6 - 2 * lp)) & 3
                    if v:
                        g[r * 8 + ly][ci * 8 + lp * 2] = v
                        g[r * 8 + ly][ci * 8 + lp * 2 + 1] = v
    return g


def build_ship_art(src, inverse):
    """Returns (tiles: list of 8x8 colour-index tuples, ncol, xmin, report).
    Sprite bitmap pixel p (0..ncol*8-1) samples Atari art column
    floor(5*p/4) relative to the first art column (the 0.8x resample)."""
    g = ship_grid(src)
    xs = [x for y in range(16) for x in range(64) if g[y][x]]
    ys = [y for y in range(16) for x in range(64) if g[y][x]]
    if not xs:
        raise SystemExit("ship art $%04X: empty" % src)
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    W = xmax - xmin + 1
    Wn = (4 * W + 4) // 5              # ceil(4W/5): number of NES px sampling art
    ncol = (Wn + 7) // 8
    ci_map = SHIP_CI_INV if inverse else SHIP_CI_NORM
    tiles = []
    for j in range(ncol):
        for half in (0, 1):
            pat = []
            for ly in range(8):
                y = half * 8 + ly
                for lx in range(8):
                    p = j * 8 + lx
                    acol = (5 * p) // 4
                    v = g[y][xmin + acol] if acol < W else 0
                    pat.append(ci_map[v] if v else 0)
            tiles.append(tuple(pat))
    # sanity: every art pixel lands in some NES pixel (no cell lost)
    rep = {"src": src, "inverse": inverse, "xmin": xmin, "xmax": xmax,
           "W": W, "Wn": Wn, "ncol": ncol, "ymin": ymin, "ymax": ymax,
           "prop": 3 if inverse else 2}
    return tiles, rep


# ---- mines (wave-column glyphs $B5/$B6 + $B7 at +1) -----------------------
# Round 3 user-verified on-screen 8x12 mine mask (user zoom C:\Temp\mine.png,
# 127x190 = 8x12 cells; docs/STAGE4_GAMEPLAY.md section 12).  The extracted
# 16x12 composite's content is 10 px wide (source cols xmin..xmax = 4..13).
# The port's standard 10->8 left-sample (acol = (5*p)//4, the rule the ship
# art uses) turns it into 8 columns, but drops the leftmost pixel of the two
# 6-px "capsule end" rows (rows 0 and 4, ink at source cols 4..9), which is
# the drift the user reported (rows 0/4 came out `..#####.`).  Rule now:
#   * rows whose ink is exactly the 6-px capsule end (source cols xmin+2 ..
#     xmin+7) keep their full run 1:1 at output cols 1..6;
#   * every other row uses the left-sample acol = (5*p)//4.
# The generator asserts the result equals the user's reference mask.
MINE_TARGET_MASK = (
    ".######.",
    "########",
    "########",
    "########",
    ".######.",
    "....#...",
    "..##....",
    "....#...",
    ".....##.",
    ".......#",
    ".......#",
    ".....##.",
)


def build_mine_art():
    """16x12 Atari composite of glyphs $B5,$B6 (top 8 rows) and $B7 at +1
    (bottom 4 rows, cols 8..15) -> the user-verified 8x12 NES mask."""
    grid = [[0] * 16 for _ in range(12)]
    for ci, code in enumerate((0xB5, 0xB6)):
        g = code & 0x7F                   # inverse glyph: pattern 3 = PF3 black
        for ly in range(8):
            b = CH4[g * 8 + ly]
            for lp in range(4):
                v = (b >> (6 - 2 * lp)) & 3
                if v:
                    grid[ly][ci * 8 + lp * 2] = 1
                    grid[ly][ci * 8 + lp * 2 + 1] = 1
    for ly in range(4):
        b = CH4[(0xB7 & 0x7F) * 8 + ly]
        for lp in range(4):
            if (b >> (6 - 2 * lp)) & 3:
                grid[8 + ly][8 + lp * 2] = 1
                grid[8 + ly][8 + lp * 2 + 1] = 1
    xs = [x for y in range(12) for x in range(16) if grid[y][x]]
    ys = [y for y in range(12) for x in range(16) if grid[y][x]]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    W = xmax - xmin + 1
    Wn = (4 * W + 4) // 5
    ncol = (Wn + 7) // 8
    if ncol != 1:
        raise SystemExit("mine: expected 1 sprite column, got %d" % ncol)
    H = ymax + 1
    mask = [[0] * 8 for _ in range(H)]
    for y in range(H):
        ink = [x for x in range(W) if grid[y][xmin + x]]
        if ink == [2, 3, 4, 5, 6, 7]:
            for x in ink:                 # capsule end: 1:1 at cols 1..6
                mask[y][x - 1] = 1
        else:
            for p in range(8):            # standard 10->8 left sample
                acol = (5 * p) // 4
                if acol < W:
                    mask[y][p] = grid[y][xmin + acol]
    got = tuple("".join("#" if v else "." for v in row) for row in mask)
    if got != MINE_TARGET_MASK:
        raise SystemExit("mine: mask differs from the user reference:\n"
                         + "\n".join(got))
    tiles = []
    for half in (0, 1):
        pat = []
        for ly in range(8):
            y = half * 8 + ly
            for lx in range(8):
                pat.append(mask[y][lx] if y < H else 0)
        tiles.append(tuple(pat))
    return tiles, {"xmin": xmin, "xmax": xmax, "ymin": ymin, "ymax": ymax,
                   "W": W, "Wn": Wn, "ncol": ncol, "mask": list(got)}


# ---- playfield-explosion burst art (record cells 4F/50 top, 51/52 bottom) --
def build_burst_art():
    """Two-glyph mode-4 burst: top row cells 4F|50 (8 rows), bottom row
    cells 51|52 (4 rows) -> 0.8x sprite columns (2 columns, 8x16 pairs).
    Normal codes: pattern 1 -> PF0 brown (palette 2 index 2), 2 -> PF1 grey
    (index 1), 3 -> PF2 gold (index 3) = SHIP_CI_NORM; prop 2."""
    grid = [[0] * 16 for _ in range(12)]

    def put(codes, row0):
        for ci, code in enumerate(codes):
            g = code & 0x7F
            for ly in range(8):
                if row0 + ly >= 12:
                    break
                b = CH4[g * 8 + ly]
                for lp in range(4):
                    v = (b >> (6 - 2 * lp)) & 3
                    if v:
                        grid[row0 + ly][ci * 8 + lp * 2] = SHIP_CI_NORM[v]
                        grid[row0 + ly][ci * 8 + lp * 2 + 1] = SHIP_CI_NORM[v]
    put((0x4F, 0x50), 0)
    put((0x51, 0x52), 8)
    xs = [x for y in range(12) for x in range(16) if grid[y][x]]
    ys = [y for y in range(12) for x in range(16) if grid[y][x]]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    W = xmax - xmin + 1
    Wn = (4 * W + 4) // 5
    ncol = (Wn + 7) // 8
    tiles = []
    for j in range(ncol):
        for half in (0, 1):
            pat = []
            for ly in range(8):
                y = half * 8 + ly
                for lx in range(8):
                    p = j * 8 + lx
                    acol = (5 * p) // 4
                    pat.append(grid[y][xmin + acol] if (y < 12 and acol < W) else 0)
            tiles.append(tuple(pat))
    return tiles, {"xmin": xmin, "xmax": xmax, "ymin": ymin, "ymax": ymax,
                   "W": W, "Wn": Wn, "ncol": ncol, "prop": 2}


# ---- collision art tables (Atari-resolution; src/collide_art.h) -----------
def build_collide_arrays():
    """Byte-exact art for the GTIA P/M-vs-playfield latch predictor
    (src/nes/gfx_display_collide.c po_collide_latch; docs/PLAY_COLLISION_SPEC.md).
    Glyph tables are the raw mode-4 charset scanlines (one pattern-byte per
    glyph line = four 2-bit patterns); ranges cover every code used by the
    SCAN-RELEVANT playfield art (target lanes + wave-row mines):
      $01-$37 CH4 (ship glyphs 01-34, mines 35-37)
      $42-$43 CH4, $49-$4E CH4, $53-$5E CH4 (ship 42/43/49-4E/53-5E)
    Codes present in the target-slot blobs are checked against the ranges.
    (Banner / boat / burst glyph latch pixels are guard-skipped young-shot
    rows and are not reproduced - see docs/STAGE4_GAMEPLAY.md section 12.)"""
    # one contiguous CH4 slice $01-$5E (94 glyphs): the latch indexes it as
    # col_glyph[((code-1)<<3)+line] with no range dispatch (round-3 second
    # pass; the 4-way dispatch cost ~600 cycles/frame with shots alive)
    glyphs = {
        # two halves: every glyph index is 8-bit (<=255) so the latch can
        # use lda (base),y; CH4 slice $01-$20 and $21-$5E
        "glyph_lo": CH4[0x01 * 8:0x21 * 8],     # 32 glyphs: 01..20
        "glyph_hi": CH4[0x21 * 8:0x5F * 8],     # 62 glyphs: 21..5E
    }
    ship = b"".join(rd(src, 16) for src in SHIP_ART_SRC)
    # every target-slot glyph code must be in the stored CH4 ranges (0 = pad)
    for c in ship:
        g = c & 0x7F
        if g and not (0x01 <= g <= 0x37 or 0x42 <= g <= 0x43
                      or 0x49 <= g <= 0x4E or 0x53 <= g <= 0x5E):
            raise SystemExit("collide: ship code %02X outside glyph tables" % c)
    glyphs["ship"] = ship
    return glyphs


# ---- shots (glyph shapes from $1F76 masks / $1F42 band) -------------------
def shot_tiles(width, height):
    """One 8x16 pair: top tile rows 0..height-1 cols 0..width-1 index 1."""
    out = []
    for half in (0, 1):
        pat = []
        for ly in range(8):
            for lx in range(8):
                if half == 0 and ly < height and lx < width:
                    pat.append(1)
                else:
                    pat.append(0)
        out.append(tuple(pat))
    return out


# ---- clouds (PMG player shapes $0945/$094D/$0955/$095D) -------------------
CLOUD_SRC = (0x0945, 0x094D, 0x0955, 0x095D)


def build_cloud_art(src, ci):
    rows = rd(src, 8)
    g = [[0] * 16 for _ in range(8)]
    for ly in range(8):
        b = rows[ly]
        for bit in range(8):
            if b & (0x80 >> bit):
                g[ly][bit * 2] = ci
                g[ly][bit * 2 + 1] = ci
    W = 16
    Wn = (4 * W + 4) // 5             # 13
    ncol = (Wn + 7) // 8              # 2
    tiles = []
    for j in range(ncol):
        for half in (0, 1):
            pat = []
            for ly in range(8):
                y = half * 8 + ly
                for lx in range(8):
                    p = j * 8 + lx
                    acol = (5 * p) // 4
                    pat.append(g[y][acol] if (half == 0 and acol < W) else 0)
            tiles.append(tuple(pat))
    return tiles, {"src": src, "Wn": Wn, "ncol": ncol}


def shift_tile(t, s):
    """Shift an 8x8 colour-index tile LEFT by s pixels (pixel x <- pixel x+s,
    right s pixels transparent) - the left-edge clip variant of a sprite
    column whose OAM x would be negative."""
    out = []
    for ly in range(8):
        for lx in range(8):
            out.append(t[ly * 8 + lx + s] if lx + s < 8 else 0)
    return tuple(out)


def x_atari(x):
    """C mirror of the runtime 0.8x rounding (round(4x/5), x in 0..319):
    q = (x*205)>>10 == x//5, r = x%5, X = 4q + round(4r/5)."""
    t = (0, 1, 2, 2, 3)
    q = (x * 205) >> 10
    r = x - 5 * q
    return 4 * q + t[r]


def xa_to_nes(xa):
    if xa > 319:
        return 256
    if xa < 0:
        return -x_atari(min(319, -xa))
    return x_atari(xa)


def boat_clip_needs(artmin, first_px, last_px):
    """(column, shift) pairs a player-sub table needs at its left positions
    (state px in first_px..last_px): origin = xa_to_nes(2*px-128) - artmin."""
    need = set()
    for px in range(first_px, last_px + 1):
        x0 = xa_to_nes(2 * px - 128) - artmin
        for c in range(7):
            X = x0 + 8 * c
            if -7 <= X <= -1:
                need.add((c, -X))
    return sorted(need)


def mine_clip_needs():
    need = set()
    for x in range(-11, 318):
        if x & 1:
            continue
        X = xa_to_nes(x + 2)
        if -7 <= X <= -1:
            need.add(-X)
    return sorted(need)


def main():
    # sanity of the C-mirror rounding helpers
    for x in range(0, 320):
        if x_atari(x) != (4 * x + 2) // 5:
            raise SystemExit("x_atari mismatch at %d" % x)
    nes_idx = nes_play_frame()
    water = 0x21
    # subs first (tiles 48..75)
    lsub_tiles, lsub_seen = sub_pairs(nes_idx, LSUB_ROWS, LSUB_COLS,
                                      LSUB_COLOUR, water, "left sub")
    psub_tiles, psub_seen = sub_pairs(nes_idx, PSUB_ROWS, PSUB_COLS,
                                      PSUB_COLOUR, water, "right sub")
    if len(lsub_tiles) != 14 or len(psub_tiles) != 14:
        raise SystemExit("sub tile count changed")

    all_tiles = []                     # (name, tuple pattern)
    def add(label, tile):
        all_tiles.append((label, tile))
        return len(all_tiles) - 1

    # tile 0 of the file is CHR tile GFX_LSUB_BASE (48)
    lsub_idx = []
    for t in lsub_tiles:
        lsub_idx.append(add("lsub", t))
    base_psub = len(all_tiles)
    psub_idx = []
    for t in psub_tiles:
        psub_idx.append(add("psub", t))
    assert base_psub == 14

    # ships
    ship_base, ship_ncol, ship_xmin, ship_prop = [], [], [], []
    ship_rep = []
    for art, src in enumerate(SHIP_ART_SRC):
        tiles, rep = build_ship_art(src, INVERSE_ART[art])
        base = len(all_tiles)
        if base % 2:
            raise SystemExit("ship art base odd")
        for t in tiles:
            add("ship%d" % art, t)
        ship_base.append(base)
        ship_ncol.append(rep["ncol"])
        ship_xmin.append(rep["xmin"])
        ship_prop.append(rep["prop"])
        ship_rep.append(rep)

    # mine
    mine_base = len(all_tiles)
    assert mine_base % 2 == 0
    mtiles, mine_rep = build_mine_art()
    for t in mtiles:
        add("mine", t)

    # record-path burst glyphs 4F/50/51/52 -> 2 sprite columns (8x16 pairs)
    burst_base = len(all_tiles)
    assert burst_base % 2 == 0
    btiles, burst_rep = build_burst_art()
    for t in btiles:
        add("burst", t)

    # shots: shape 0 = 4 px x 5 rows (band 1 FF), 1 = 2 px x 5 rows (AA 5),
    # 2 = 2 px x 4 rows (AA 4)
    shot_base = []
    for (w, h) in ((4, 5), (2, 5), (2, 4)):
        shot_base.append(len(all_tiles))
        assert shot_base[-1] % 2 == 0
        for t in shot_tiles(w, h):
            add("shot", t)

    # clouds: blob colour index 1 (P0/P1 0x0C) or 2 (P2/P3 0x0E)
    cloud_base, cloud_rep = [], []
    for i, src in enumerate(CLOUD_SRC):
        ci = 1 if i < 2 else 2
        tiles, rep = build_cloud_art(src, ci)
        cloud_base.append(len(all_tiles))
        assert cloud_base[-1] % 2 == 0
        for t in tiles:
            add("cloud%d" % i, t)
        cloud_rep.append(rep)

    # main art ends here; the left-edge clip variants follow (title boat/wake
    # families B/C/D are uploaded over the clip area at tile 186 and the play
    # scene upload restores the clip variants - see nes_upload.c)
    main_tiles = len(all_tiles)
    assert main_tiles % 2 == 0
    total = len(all_tiles)
    assert total % 2 == 0

    # ---- left-edge clip variants: boats + mine (see xa_to_nes) -----------
    lsub_need = boat_clip_needs(3, 55, 66)
    psub_need = boat_clip_needs(2, 55, 66)
    mine_need = mine_clip_needs()
    lsub_clip = [0xFF] * 64
    psub_clip = [0xFF] * 64
    for (c, s) in lsub_need:
        t = shift_tile(lsub_tiles[c * 2 + 0], s)
        b = shift_tile(lsub_tiles[c * 2 + 1], s)
        if len(all_tiles) % 2:
            raise SystemExit("clip base odd")
        base = len(all_tiles)
        add("lsubclip", t)
        add("lsubclip", b)
        lsub_clip[c * 8 + s] = GFX_LSUB_BASE_T + base
    for (c, s) in psub_need:
        t = shift_tile(psub_tiles[c * 2 + 0], s)
        b = shift_tile(psub_tiles[c * 2 + 1], s)
        if len(all_tiles) % 2:
            raise SystemExit("clip base odd")
        base = len(all_tiles)
        add("psubclip", t)
        add("psubclip", b)
        psub_clip[c * 8 + s] = GFX_LSUB_BASE_T + base
    mine_clip = [0xFF] * 8
    for s in mine_need:
        t = shift_tile(mtiles[0], s)
        b = shift_tile(mtiles[1], s)
        if len(all_tiles) % 2:
            raise SystemExit("clip base odd")
        base = len(all_tiles)
        add("mineclip", t)
        add("mineclip", b)
        mine_clip[s] = GFX_LSUB_BASE_T + base
    total = len(all_tiles)
    clip_tiles = total - main_tiles
    if total % 2:
        raise SystemExit("total play sprite tile count must be even")
    if main_tiles % 2 or clip_tiles % 2:
        raise SystemExit("play sprite main/clip tile counts must be even")
    if GFX_LSUB_BASE_T + total > 256:
        raise SystemExit("play sprite tiles exceed the 256-tile sprite table")
    chr_bytes = [b for (_l, t) in all_tiles for b in encode_tile(t)]

    # ---- generated C: bank-1 art + tables (gfx_display_lsub.c/h) ----------
    lc = ROOT / "src" / "nes" / "gfx_display_lsub.c"
    lh = ROOT / "src" / "nes" / "gfx_display_lsub.h"
    with open(lc, "w") as f:
        f.write("/* GENERATED by tools/gen_nes_sprites.py - do not edit.\n"
                " * Play-object sprite art + tables (bank 1, 8x16 sprite pairs).\n"
                " * CHR tile 0 of gfx_lsub_chr = CHR tile GFX_LSUB_BASE (48). */\n")
        f.write('#include "gfx_display_lsub.h"\n\n')
        f.write("const unsigned char gfx_lsub_chr[%d] = {" % len(chr_bytes))
        f.write(",".join(str(b) for b in chr_bytes))
        f.write("};\n\n")
        f.write("const unsigned char gfx_lsub_pal[4] = { %s };\n\n"
                % ", ".join("0x%02X" % p for p in LSUB_PALETTE))
        f.write("const unsigned char gfx_ship_base[%d] = { %s };\n"
                % (len(ship_base), ",".join(str(x) for x in ship_base)))
        f.write("const unsigned char gfx_ship_ncol[%d] = { %s };\n"
                % (len(ship_ncol), ",".join(str(x) for x in ship_ncol)))
        f.write("const unsigned char gfx_ship_xmin[%d] = { %s };\n"
                % (len(ship_xmin), ",".join(str(x) for x in ship_xmin)))
        f.write("const unsigned char gfx_ship_prop[%d] = { %s };\n"
                % (len(ship_prop), ",".join(str(x) for x in ship_prop)))
        f.write("const unsigned char gfx_type_art[11] = { %s };\n"
                % ",".join(str(x) for x in TYPE_ART))
        f.write("\n/* cloud column-pair bases per PMG blob P0..P3 */\n")
        f.write("const unsigned char gfx_cloud_base[4] = { %s };\n"
                % ",".join(str(x) for x in cloud_base))
        f.write("\n/* left-edge clip variants: absolute CHR tile of the shifted\n"
                " * column pair (0xFF = not available), indexed [c*8+s] for the\n"
                " * subs and [s] for the mine. */\n")
        f.write("const unsigned char gfx_lsub_clip[64] = { %s };\n"
                % ",".join(str(x) for x in lsub_clip))
        f.write("const unsigned char gfx_psub_clip[64] = { %s };\n"
                % ",".join(str(x) for x in psub_clip))
        f.write("const unsigned char gfx_mine_clip[8] = { %s };\n"
                % ",".join(str(x) for x in mine_clip))
    with open(lh, "w") as f:
        f.write("#ifndef GFX_DISPLAY_LSUB_H\n#define GFX_DISPLAY_LSUB_H\n")
        f.write("/* GENERATED by tools/gen_nes_sprites.py - play object sprite art\n"
                " * in bank 1 (uploaded by the boot plan at CHR tile GFX_LSUB_BASE). */\n")
        f.write("#define GD_LSUB_BANK 1\n")
        f.write("#define GFX_LSUB_BASE %d\n" % GFX_LSUB_BASE_T)
        f.write("#define GFX_PSUB_BASE %d\n" % (GFX_LSUB_BASE_T + base_psub))
        f.write("#define GFX_PLAY_SUB_PAIRS 7\n")
        f.write("#define GFX_LSUB_X0 %d\n" % LSUB_X0)
        f.write("#define GFX_PSUB_X0 %d\n" % PSUB_X0)
        f.write("#define GFX_LSUB_Y0 %d\n" % LSUB_Y0)
        f.write("#define GFX_PSUB_Y0 %d\n" % PSUB_Y0)
        f.write("#define GFX_LSUB_PROPS 0x%02X\n" % LSUB_PROPS)
        f.write("#define GFX_PSUB_PROPS 0x%02X\n" % PSUB_PROPS)
        f.write("#define GFX_SHIP_ARTS %d\n" % len(SHIP_ART_SRC))
        f.write("#define GFX_MINE_BASE %d\n" % (GFX_LSUB_BASE_T + mine_base))
        f.write("#define GFX_MINE_PROPS 0x%02X\n" % MINE_PROPS)
        f.write("#define GFX_BURST_BASE %d\n" % (GFX_LSUB_BASE_T + burst_base))
        f.write("#define GFX_BURST_XMIN %d\n" % burst_rep["xmin"])
        f.write("#define GFX_BURST_PROPS 0x%02X\n" % burst_rep["prop"])
        f.write("#define GFX_BURST_TILES %d\n" % len(btiles))
        f.write("#define GFX_SHOT_BASE0 %d\n" % (GFX_LSUB_BASE_T + shot_base[0]))
        f.write("#define GFX_SHOT_BASE1 %d\n" % (GFX_LSUB_BASE_T + shot_base[1]))
        f.write("#define GFX_SHOT_BASE2 %d\n" % (GFX_LSUB_BASE_T + shot_base[2]))
        f.write("#define GFX_SHOT0_PROPS 0x%02X\n" % SHOT0_PROPS)
        f.write("#define GFX_SHOT1_PROPS 0x%02X\n" % SHOT1_PROPS)
        f.write("#define GFX_CLOUD_BASE0 %d\n" % (GFX_LSUB_BASE_T + cloud_base[0]))
        f.write("#define GFX_CLOUD_BASE1 %d\n" % (GFX_LSUB_BASE_T + cloud_base[1]))
        f.write("#define GFX_CLOUD_BASE2 %d\n" % (GFX_LSUB_BASE_T + cloud_base[2]))
        f.write("#define GFX_CLOUD_BASE3 %d\n" % (GFX_LSUB_BASE_T + cloud_base[3]))
        f.write("#define GFX_CLOUD_PROPS 0x%02X\n" % CLOUD_PROPS)
        f.write("#define GFX_LSUB_TILES %d\n" % total)
        f.write("#define GFX_LSUB_MAIN_TILES %d\n" % main_tiles)
        f.write("#define GFX_LSUB_CLIP_BASE %d\n" % (GFX_LSUB_BASE_T + main_tiles))
        f.write("#define GFX_LSUB_CLIP_TILES %d\n" % clip_tiles)
        f.write("#define GFX_LSUB_ARTMIN 3\n")
        f.write("#define GFX_PSUB_ARTMIN 2\n")
        f.write("#define GFX_MINE_ARTMIN 2\n")
        f.write("extern const unsigned char gfx_lsub_chr[%d];\n" % len(chr_bytes))
        f.write("extern const unsigned char gfx_lsub_pal[4];\n")
        f.write("extern const unsigned char gfx_ship_base[%d];\n" % len(ship_base))
        f.write("extern const unsigned char gfx_ship_ncol[%d];\n" % len(ship_ncol))
        f.write("extern const unsigned char gfx_ship_xmin[%d];\n" % len(ship_xmin))
        f.write("extern const unsigned char gfx_ship_prop[%d];\n" % len(ship_prop))
        f.write("extern const unsigned char gfx_type_art[11];\n")
        f.write("extern const unsigned char gfx_cloud_base[4];\n")
        f.write("extern const unsigned char gfx_lsub_clip[64];\n")
        f.write("extern const unsigned char gfx_psub_clip[64];\n")
        f.write("extern const unsigned char gfx_mine_clip[8];\n")
        f.write("#endif\n")

    # ---- fixed-bank header + tiny palette/legacy-CHR module --------------
    c = ROOT / "src" / "nes" / "gfx_sprites.c"
    h = ROOT / "src" / "nes" / "gfx_sprites.h"
    with open(c, "w") as f:
        f.write("/* GENERATED by tools/gen_nes_sprites.py - do not edit.\n"
                " * Fixed-bank sprite palettes + the 15 legacy sprite CHR slots the\n"
                " * boot plan reserves before the title tiles (unused; kept zero). */\n")
        f.write('#include "gfx_sprites.h"\n\n')
        f.write("const unsigned char gfx_spr_chr[%d] = {" % (15 * 16))
        f.write(",".join(["0"] * (15 * 16)))
        f.write("};\n\n")
        f.write("const unsigned char gfx_spr_pal[4] = { %s };\n\n"
                % ", ".join("0x%02X" % p for p in PAL1))
        f.write("const unsigned char gfx_pal0[3] = { %s };\n"
                % ", ".join("0x%02X" % p for p in PAL0))
    with open(h, "w") as f:
        f.write("#ifndef GFX_SPRITES_H\n#define GFX_SPRITES_H\n")
        f.write("#define GFX_SPR_TILES 15   /* legacy sprite slots before the title tiles */\n")
        f.write("extern const unsigned char gfx_spr_chr[];\n")
        f.write("extern const unsigned char gfx_spr_pal[4];\n")
        f.write("extern const unsigned char gfx_pal0[3];\n")
        f.write("#define GFX_SPR_PAL0 0x00\n")
        f.write("#define GFX_SPR_PAL1 0x01\n")
        f.write("#define GFX_SPR_PAL2 0x02\n")
        f.write("#define GFX_SPR_PAL3 0x03\n")
        f.write("#include \"gfx_display_lsub.h\"   /* bank-1 play sprite art + tables */\n")
        f.write("#endif\n")

    # ---- collision art tables (bank 1: included by src/nes/gfx_display_collide.c) ----
    coll = build_collide_arrays()
    ch = ROOT / "src" / "collide_art.h"
    with open(ch, "w") as f:
        f.write("/* GENERATED by tools/gen_nes_sprites.py - do not edit.\n"
                " * Atari-resolution playfield art for the GTIA P/M-vs-playfield\n"
                " * latch predictor (src/nes/gfx_display_collide.c po_collide_latch; docs/PLAY_COLLISION_SPEC.md).\n"
                " * Byte-exact copies of the extracted charset/image data. */\n")
        f.write("#ifndef COLLIDE_ART_H\n#define COLLIDE_ART_H\n\n")
        names = [("col_glyph_lo", coll["glyph_lo"], "CH4 glyphs $01-$20 (32)"),
                 ("col_glyph_hi", coll["glyph_hi"], "CH4 glyphs $21-$5E (62)"),
                 ("col_ship", coll["ship"], "target-art code blobs (10 arts x 16)")]
        for name, data, note in names:
            f.write("/* %s */\nstatic const unsigned char %s[%d] = {"
                    % (note, name, len(data)))
            f.write(",".join(str(b) for b in data))
            f.write("};\n")
        f.write("\n#endif\n")

    report = {
        "tiles_total": total, "chr_bytes": len(chr_bytes),
        "lsub": {"tiles": len(lsub_tiles), "colours": {("%02X" % k): v for k, v in sorted(lsub_seen.items())},
                 "clip_pairs": len(lsub_need)},
        "psub": {"tiles": len(psub_tiles), "colours": {("%02X" % k): v for k, v in sorted(psub_seen.items())},
                 "clip_pairs": len(psub_need)},
        "ship_base": ship_base, "ship_ncol": ship_ncol,
        "ship_xmin": ship_xmin, "ship_prop": ship_prop, "ship_art": ship_rep,
        "mine_base": mine_base, "mine": mine_rep,
        "burst_base": burst_base, "burst": burst_rep,
        "mine_clip_shifts": mine_need,
        "lsub_clip": [list(x) for x in lsub_need],
        "psub_clip": [list(x) for x in psub_need],
        "shot_base": shot_base, "cloud_base": cloud_base, "clouds": cloud_rep,
        "palettes": {"pal0": PAL0, "pal1": PAL1, "pal2": PSUB_PALETTE,
                     "pal3": LSUB_PALETTE},
    }
    print(json.dumps(report, indent=1))
    print("wrote", lc, "wrote", c)


if __name__ == "__main__":
    main()
