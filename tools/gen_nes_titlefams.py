#!/usr/bin/env python3
"""Seawolf II NES - title boat/wake art families B/C/D (generated sprite data).

The Atari title screen's three scrolling water row-pairs (visible rows 6-11)
do not keep their f1 boat art: at each screen-RAM rewrite event the 7-cell
top+bottom block in the strip is replaced by one of four glyph families.
  A (f1)  top 07 08 09 0A 0B 0C 0D  bottom 11 12 12 12 12 12 13
  B       top 01 02 03 04 05 06 00  bottom 0E 0F 0F 0F 0F 10 00
  C       top 00 14 15 16 17 00 00  bottom 00 1C 1D 1D 1E 00 00
  D       top 00 18 19 1A 1B 00 00  bottom 00 1F 1D 1D 20 00 00
(derived from tests/data/atari_trace_attract_timeout.json screen-RAM diffs:
frames 117,274,280,524,541,749,978,1158,1381,1699,1980,2017,2136,2612,2862,
3065,3324,3336,3362,3558,3721,3760,4059,4065,4168).

Family A is the existing f1 sprite set (src/nes/gfx_title_boats.c). This
generator extracts the art bitmap of B/C/D from one Atari frame where the
family is fully on screen in its row-pair, resampled to the NES 256-px grid
with the same 0.8x rule as the scene generator:
  B: attract_timeout f241, row pair 0 (rows 6-7)
  C: attract_timeout f361, row pair 2 (rows 10-11)
  D: attract_timeout f700, row pair 2 (rows 10-11)
Then, for each of the three title boats, it re-slices the bitmap on an 8-px
sprite grid with its left art pixel at the same offset as family A's art
(artmin from gfx_title_boats.c: 6, 6, 0), dedupes 8x8 2bpp tiles, and emits
src/nes/gfx_titlefams.c/.h. Descriptor format matches gd_tboat_desc:
3 bytes per sprite (dx, dy, local tile); 42-byte stride per boat, padded.

The CHR blob is uploaded at tile GFX_LSUB_CLIP_BASE (186), the area after
the play base sprite art (gfx_lsub_chr main 138 tiles + GFX_LSUB_BASE 48);
the play scene restores its left-edge clip variants there and the title
scene restores this blob - see nes_upload.c. Tile numbers in gd_tf_desc are
local (0..GD_TF_TILES-1); the runtime adds the base when it copies a
descriptor set into RAM.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from analyse_display import reconstruct, load_scenario, decode_frame  # noqa: E402
import atari_dlkit as K  # noqa: E402
import gen_nes_display as G  # noqa: E402

TRACE = ROOT / "tests" / "data" / "atari_trace_attract_timeout.json"
SCEN = "attract_timeout"
# family -> (frame, band 0/1/2)
PICKS = (("B", 241, 0), ("C", 361, 2), ("D", 700, 2))
TITLE_COL = {0x2D: 1, 0x07: 2, 0x27: 3}  # grey, brown, gold -> sprite palette
STRIDE = 42  # 14 sprites * 3 bytes, max for one 2-row x 7-cell band


def read_c_array(name: str) -> list[int]:
    src = (ROOT / "src" / "nes" / "gfx_title_boats.c").read_text()
    m = re.search(r"const unsigned char %s\[\d+\] = \{([^}]*)\};" % name, src)
    if not m:
        raise SystemExit("%s not found in gfx_title_boats.c" % name)
    return [int(x) for x in m.group(1).split(",") if x.strip()]


def extract_bitmap(frame: int, band: int):
    """Return (art, x0, y0, band_top, frame_ok) with art[row][col] = 0..3."""
    d, regions = reconstruct(TRACE, frame)
    sc = load_scenario(SCEN)
    rt = sc["row_table"]
    fs = next((x for x in sc["frames"] if x["f"] == frame), None)
    img, _meta = decode_frame(regions, rt, fs)
    nes = G.resample(img, set())
    nes_idx = [[G.gtia_to_nes(v) for v in row] for row in nes]
    ra, rb = 6 + 2 * band, 7 + 2 * band
    band_top = ra * 8
    ys = range(band_top, band_top + 16)
    water = {}
    for y in ys:
        water[y] = Counter(nes_idx[y]).most_common(1)[0][0]
    pts = []
    for y in ys:
        w = water[y]
        for x in range(256):
            if nes_idx[y][x] != w:
                pts.append((x, y, nes_idx[y][x]))
    if not pts:
        raise SystemExit("frame %d band %d: no art" % (frame, band))
    # must be one complete (unclipped) cluster, not touching the screen edges
    xs = [p[0] for p in pts]
    ys2 = [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys2), max(ys2)
    if x0 < 2 or x1 > 253 or y0 < band_top or y1 > band_top + 15:
        raise SystemExit("frame %d band %d: art bbox %d..%d,%d..%d is not "
                         "cleanly inside the band" % (frame, band, x0, x1, y0, y1))
    # cluster check: no blank 8-px column inside the bbox
    col_hit = [any(c * 8 <= x < c * 8 + 8 for (x, _y, _c) in pts)
               for c in range(32)]
    runs = 0
    c = 0
    while c < 32:
        if col_hit[c]:
            runs += 1
            while c < 32 and col_hit[c]:
                c += 1
        else:
            c += 1
    if runs != 1:
        raise SystemExit("frame %d band %d: %d art clusters" % (frame, band, runs))
    art = [[0] * (x1 - x0 + 1) for _ in range(y1 - y0 + 1)]
    for (x, y, c) in pts:
        ci = TITLE_COL.get(c)
        if ci is None:
            raise SystemExit("frame %d band %d: unexpected colour %02X at "
                             "(%d,%d)" % (frame, band, c, x, y))
        art[y - y0][x - x0] = ci
    # verify every art pixel of the bbox was assigned exactly once
    filled = sum(1 for row in art for v in row if v)
    if filled != len(pts):
        raise SystemExit("frame %d band %d: pixel count mismatch" % (frame, band))
    return art, x0, y0, band_top, water


def main() -> int:
    first = read_c_array("gd_tboat_first")
    count = read_c_array("gd_tboat_count")
    artmin = read_c_array("gd_tboat_artmin")
    artmax = read_c_array("gd_tboat_artmax")
    if len(first) != 3 or len(count) != 3 or len(artmin) != 3:
        raise SystemExit("unexpected gfx_title_boats arrays")
    # family A artmin is the art's offset from the runtime origin per boat;
    # the new families anchor their left art pixel at the same offset.
    phases = list(artmin)
    print("family A phases (artmin per boat):", phases, "artmax:", artmax)

    tiles: list[tuple] = []
    tile_id: dict[tuple, int] = {}
    fams = []
    for name, frame, band in PICKS:
        art, x0, y0, band_top, water = extract_bitmap(frame, band)
        h = len(art)
        w = len(art[0])
        y_off = y0 - band_top
        print("family %s: frame %d band %d art %dx%d, x0=%d, y=%d..%d "
              "(band+%d)" % (name, frame, band, w, h, x0, y0, y0 + h - 1, y_off))
        boats = []
        for b in range(3):
            p = phases[b]
            cols = (p + w + 7) // 8
            desc = []
            for half in (0, 1):
                for col in range(cols):
                    pat = []
                    anypx = False
                    for ly in range(8):
                        y = half * 8 + ly
                        for lx in range(8):
                            x = col * 8 + lx - p
                            v = 0
                            if 0 <= x < w and y_off <= y < y_off + h:
                                v = art[y - y_off][x]
                            pat.append(v)
                            if v:
                                anypx = True
                    if not anypx:
                        continue
                    key = tuple(pat)
                    if key not in tile_id:
                        tile_id[key] = len(tiles)
                        tiles.append(key)
                    desc.append((col * 8, half * 8, tile_id[key]))
            if len(desc) * 3 > STRIDE:
                raise SystemExit("family %s boat %d: %d sprites exceed stride"
                                 % (name, b, len(desc)))
            boats.append(desc)
        # reconstruct: each boat's descriptors+tiles over a 16-row band,
        # with the art at phase p, must equal the extracted bitmap
        for b in range(3):
            p = phases[b]
            rec = [[0] * (p + w) for _ in range(16)]
            for (dx, dy, ti) in boats[b]:
                t = tiles[ti]
                for ly in range(8):
                    for lx in range(8):
                        v = t[ly * 8 + lx]
                        if v:
                            rec[dy + ly][dx + lx] = v
            exp = [[0] * (p + w) for _ in range(16)]
            for yy in range(h):
                for xx in range(w):
                    exp[y_off + yy][p + xx] = art[yy][xx]
            if rec != exp:
                raise SystemExit("family %s boat %d: reconstruction mismatch"
                                 % (name, b))
        fams.append((name, boats))

    # emit tile bytes (local colour indices 0..3)
    chr_bytes: list[int] = []
    for key in tiles:
        chr_bytes.extend(G.tile_bytes(list(key)))

    # ---- motion table: per-frame boat screen-x deltas from the trace S ----
    # x = x0 + 0.8*(S(frame1) - S(frame)); S = 8*LMS + 32 - 2*HSCROL from
    # the visible top row of each pair (rows 6/8/10).  Most frames are 0 or
    # +/-2 Atari px; the rare LMS repoints (+/-384, -154, ...) are stored in
    # a small jump table.  Codes: 0=hold, 1=+2, 2=-2, 3=jump, 4 per byte.
    d, regions_list = K.trace_regions(TRACE)
    rows = (6, 8, 10)
    nfr = len(regions_list)
    S = [[0] * nfr for _ in range(3)]
    for fi, regs in enumerate(regions_list):
        live = K.build_row_table(regs["disp"])
        seq = K.row_lms_sequence(live)
        for p, vis in enumerate(rows):
            l = seq[(vis + 1) % 27]
            c = regs["blk"][8 + p]
            S[p][fi] = (l * 8 + 32 - 2 * c) if l is not None else 0
    MOT_FRAMES = 4400
    MOT_BYTES = (MOT_FRAMES + 3) // 4
    motion = [[0] * MOT_BYTES for _ in range(3)]
    jumps = []                      # (frame, pair, signed delta)
    for p in range(3):
        for f in range(1, MOT_FRAMES + 1):
            ds = 0
            if 2 <= f < nfr:
                ds = S[p][f] - S[p][f - 1]
            if ds == 0:
                code = 0
            elif ds == 2:
                code = 1
            elif ds == -2:
                code = 2
            else:
                code = 3
                jumps.append((f, p, ds))
            idx = f - 1
            motion[p][idx >> 2] |= code << (2 * (idx & 3))
    jumps.sort()
    print("motion frames:", MOT_FRAMES, "jumps:", len(jumps),
          "max |delta|:", max((abs(d) for _, _, d in jumps), default=0))

    cpath = ROOT / "src" / "nes" / "gfx_titlefams.c"
    hpath = ROOT / "src" / "nes" / "gfx_titlefams.h"
    with open(cpath, "w") as f:
        f.write("/* GENERATED by tools/gen_nes_titlefams.py - title boat/wake\n"
                " * art families B, C, D (8x8 2bpp sprite tiles; local colour\n"
                " * indices 0 transparent / 1 grey 0x2D / 2 brown 0x07 / 3 gold 0x27).\n"
                " * Family A (f1) stays in gfx_title_boats.c.  Descriptor format:\n"
                " * 3 bytes (dx, dy, local tile), 42-byte stride per boat.\n"
                " * Frames: B attract_timeout f241 band0, C f361 band2, D f700 band2;\n"
                " * the left art pixel sits at family A's artmin per boat (%s). */\n"
                % ",".join(str(x) for x in phases))
        f.write('#include "gfx_titlefams.h"\n\n')
        f.write("const unsigned char gd_tf_chr[%d] = {" % len(chr_bytes))
        f.write(",".join(str(x) for x in chr_bytes))
        f.write("};\n\n")
        f.write("const unsigned char gd_tf_count[3][3] = {\n")
        for name, boats in fams:
            f.write("    {%s}, /* %s */\n" % (",".join(str(len(d)) for d in boats), name))
        f.write("};\n\n")
        f.write("const unsigned char gd_tf_artmin[3][3] = {\n")
        for name, boats in fams:
            f.write("    {%s}, /* %s */\n" % (",".join(str(p) for p in phases), name))
        f.write("};\n\n")
        wlist = []
        for name, boats in fams:
            # width = max art pixel extent + 1 = max(dx + tile pixel extent)
            # recompute from the descriptors/tiles
            ext = []
            for b in range(3):
                mx = 0
                for (dx, dy, ti) in boats[b]:
                    t = tiles[ti]
                    for ly in range(8):
                        for lx in range(8):
                            if t[ly * 8 + lx]:
                                mx = max(mx, dx + lx)
                ext.append(mx)
            wlist.append(ext)
        f.write("const unsigned char gd_tf_artmax[3][3] = {\n")
        for name, ext in zip([n for n, _ in fams], wlist):
            f.write("    {%s}, /* %s */\n" % (",".join(str(x) for x in ext), name))
        f.write("};\n\n")
        f.write("const unsigned char gd_tf_desc[3][3][%d] = {\n" % STRIDE)
        for fi, (name, boats) in enumerate(fams):
            f.write("    { /* family %s */\n" % name)
            for b, desc in enumerate(boats):
                vals = []
                for (dx, dy, ti) in desc:
                    vals.extend((dx, dy, ti))
                vals += [0] * (STRIDE - len(vals))
                f.write("        {%s}%s\n" % (",".join(str(v) for v in vals),
                                              "," if b < 2 else ""))
            f.write("    }%s\n" % ("," if fi < len(fams) - 1 else ""))
        f.write("};\n")
        f.write("\n/* title motion: packed per-frame S deltas (see gfx_titlefams.h);\n"
                " * jump records are sorted by frame, then pair. */\n")
        f.write("const unsigned char gd_tf_motion[3][%d] = {\n" % MOT_BYTES)
        for p in range(3):
            vals = ",".join(str(v) for v in motion[p])
            f.write("    {%s}%s\n" % (vals, "," if p < 2 else ""))
        f.write("};\n")
        f.write("const unsigned int gd_tf_jmp_frame[%d] = {%s};\n"
                % (len(jumps), ",".join(str(j[0]) for j in jumps)))
        f.write("const unsigned char gd_tf_jmp_pf[%d] = {%s};\n"
                % (len(jumps), ",".join(str(j[1]) for j in jumps)))
        f.write("const int gd_tf_jmp_delta[%d] = {%s};\n"
                % (len(jumps), ",".join(str(j[2]) for j in jumps)))
    with open(hpath, "w") as f:
        f.write("#ifndef GFX_TITLEFAMS_H\n#define GFX_TITLEFAMS_H\n")
        f.write("#define GD_TF_TILES %d\n" % len(tiles))
        f.write("#define GD_TF_DESC_STRIDE %d\n" % STRIDE)
        f.write("#define GD_TF_FRAMES %d\n" % MOT_FRAMES)
        f.write("#define GD_TF_MOTION_BYTES %d\n" % MOT_BYTES)
        f.write("#define GD_TF_JUMPS %d\n" % len(jumps))
        f.write("extern const unsigned char gd_tf_chr[GD_TF_TILES * 16];\n")
        f.write("extern const unsigned char gd_tf_count[3][3];\n")
        f.write("extern const unsigned char gd_tf_artmin[3][3];\n")
        f.write("extern const unsigned char gd_tf_artmax[3][3];\n")
        f.write("extern const unsigned char gd_tf_desc[3][3][GD_TF_DESC_STRIDE];\n")
        f.write("extern const unsigned char gd_tf_motion[3][GD_TF_MOTION_BYTES];\n")
        f.write("extern const unsigned int gd_tf_jmp_frame[];\n")
        f.write("extern const unsigned char gd_tf_jmp_pf[];\n")
        f.write("extern const int gd_tf_jmp_delta[];\n")
        f.write("#endif\n")
    print("tiles:", len(tiles), "chr bytes:", len(chr_bytes))
    print("wrote", cpath)
    print("wrote", hpath)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
