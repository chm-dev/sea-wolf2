#!/usr/bin/env python3
"""Seawolf II play-object layer analysis (Atari -> NES port evidence).

ANALYSIS-ONLY tool.  It reads the golden Atari traces in tests/data, the
runtime memory image and the extracted charset, and

  1. extracts the play-object art (target ships 1..10, mines, clouds, player
     boats, shot shapes, type-7 banner) into assets/atari/extracted/play_objects/
     as JSON + PNG (RGBA, original Atari pixels),
  2. writes per-frame object position tables for selected frames,
  3. checks structural invariants over every play frame of the golden traces
     (target row buffers == the type table blob, mine strip cells, cloud shapes),
  4. reconstructs the complete 320x216 Atari frame from the live state and
     compares it with the REAL Altirra screenshots pixel-by-pixel.

Frame model (see docs/PLAY_OBJECTS_SPEC.md, claims tagged there):
  * visible row v (0..25) shows display-list row v+1, row 26 shows DL row 0;
    raw screenshot (336x224) = active 320x216 at x 8..327, y 0..215;
  * mode 4: one 44-byte code line per DL row (the glyph line selects the
    charset scanline), window shift 32-2*HSCROL for DL bit-4 rows;
  * mode 2: 40 code bytes, charset $2000, bit 7 = inverse;
  * 13-event DLI colour chain; DLI5/DLI8 colours are delayed by the $1594
    jitter X=((($14>>4)&3) mapped 3->1) -> BK at y=82+X / 130+X;
  * PMG single line, players 16 px wide, missiles 4 px; player data byte at
    page offset p displays at raw y = p-16; x = (HPOS-48)*2; behind playfield
    (PRIOR $11 bit 4) -> only over transparent playfield pixels;
  * players 0-3 = the four sky clouds until DLI3 loads HPOS from $302F-$3032
    (P1 shot X); after that they carry P1's shots; missiles carry P0's shots;
  * $14 phase is anchored on the boat-drift frame (first $303B 40->41).

Empirical calibration items (not derivable from the captured tables; see spec):
  * mode-2 lit pixels render (0,14,77) = probe GTIA $90 ("ink");
  * P0 shot (missile) pixels render black ($00) in every captured frame.
Both are used by the renderer exactly as observed; the mechanism is marked
open in the spec.

Usage:  python tools/play_objects_analysis.py [--no-verify]
No emulator, no network, deterministic.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import atari_dlkit as K  # noqa: E402

OUT = ROOT / "assets" / "atari" / "extracted" / "play_objects"
SHOTS = ROOT / "shots" / "recon"
DATA = ROOT / "tests" / "data"

CH4 = (ROOT / "assets" / "atari" / "extracted" / "charset_mode4.bin").read_bytes()
IMG = K.load_image()
CH2 = IMG[0x2000 - 0x400:0x2400 - 0x400]

# Measured live GTIA -> RGB (tools/lead_colour_probe.py, tools/analyse_display.py)
CMAP = {0x00: (0x00, 0x00, 0x00), 0x04: (0x3E, 0x3C, 0x3F),
        0x0C: (0xCD, 0xC6, 0xD2), 0x0E: (0xF3, 0xEB, 0xF8),
        0x24: (0x65, 0x3D, 0x00), 0x2A: (0xD2, 0xA3, 0x3A),
        0x2E: (0xFF, 0xEA, 0x8F), 0x36: (0xAD, 0x52, 0x16),
        0x38: (0xC8, 0x6D, 0x39), 0x3A: (0xF0, 0x93, 0x65),
        0x3C: (0xFF, 0xB6, 0x8C), 0x90: (0x00, 0x0E, 0x4D),
        0x94: (0x00, 0x48, 0x9D), 0x96: (0x00, 0x6E, 0xC5),
        0x98: (0x2A, 0x88, 0xE0), 0xC4: (0x00, 0x5F, 0x00)}

# DL row pairs that display an HSCROL counter ($3008+n); visible rows.
HSCROL_ROWS = {6: 0, 7: 0, 8: 1, 9: 1, 10: 2, 11: 2, 12: 3, 13: 3, 14: 4, 15: 4,
               16: 5, 17: 5, 20: 7, 21: 7, 22: 8, 23: 8}

# DL template LMS values (runtime image $2512; the spawn/scroll code moves them)
TEMPLATE = {7: 0x2732, 8: 0x2762, 9: 0x2792, 10: 0x27C2, 11: 0x27F2, 12: 0x2822,
            13: 0x287A, 14: 0x291A, 15: 0x2A32, 16: 0x2AD2, 17: 0x2AFA,
            18: 0x2B9A, 21: 0x2C5A, 22: 0x2C8A, 23: 0x2CAA, 24: 0x2CDA}

# Target art code blobs (tables $1E8C/$1E97 -> 16 bytes each); type = index.
TARGET_TYPES = {
    1: 0x2556, 2: 0x2556, 3: 0x2566, 4: 0x2566, 5: 0x2576, 6: 0x2586,
    7: 0x2596, 8: 0x25C6, 9: 0x25E6, 10: 0x25D6}

# Mine strip cells in screen RAM: (b5 cell, b7 cell) per DL row pair, n=0..7
MINE_STRIPS = {3: (0x28A9, 0x294A), 4: (0x29E9, 0x2A8A), 5: (0x2B29, 0x2BCA)}
MINE_PAIR_ROWS = {3: (13, 14), 4: (15, 16), 5: (17, 18)}   # hscrol index -> DL rows

# PMG shape source cells ($0945 etc.) and their live copies
CLOUD_SRC = {0: 0x0945, 1: 0x094D, 2: 0x0955, 3: 0x095D}
CLOUD_DST = {0: 0x341C, 1: 0x351C, 2: 0x3620, 3: 0x3720}

SHOT_SRC = {0: 0x1F42, 8: 0x1F4A, 16: 0x1F52}       # shape by life band
SHOT_MASK_SET = 0x1F76                               # &, per slot
SHOT_MASK_CLR = 0x1F7E                               # old-glyph clear mask

# primary verification frames: (scenario, screenshot label) -> record label-1
VERIFY = [("play_idle", 413), ("play_fire", 113), ("play_fire", 713),
          ("p2_fire", 641), ("play_move", 113), ("play_move", 313),
          ("play_move", 613), ("play_idle", 13), ("play_fire", 14),
          ("p2_fire", 41), ("round_idle_expiry", 13),
          ("round_idle_expiry", 5884), ("start_during_play", 188),
          ("start_during_play", 232), ("bonus_two_player_highscore", 41),
          ("bonus_two_player_highscore", 7855)]
PRIMARY = [("play_idle", 413), ("play_fire", 113), ("play_fire", 713),
           ("p2_fire", 641)]
INVARIANTS = ["play_idle", "play_fire", "play_move", "p2_fire",
              "start_during_play"]


def r8(a, n=1):
    return IMG[a - 0x400:a - 0x400 + n]


# --------------------------------------------------------------------- art
def glyph_pixels(code, ly, charset=CH4):
    """(index 0..3, inverse) x 8 physical pixels for one glyph scanline."""
    g = charset[(code & 0x7F) * 8 + ly]
    out = []
    for lp in range(4):
        v = (g >> (6 - 2 * lp)) & 3
        out += [v, v]
    return out, bool(code & 0x80)


def code_block_png(codes_a, codes_b, charset=CH4,
                   pal=(0x94, 0x24, 0x04, 0x2A), pf3=0x00):
    """8 glyph columns x 2 rows (16 lines) RGBA; pattern 0 = transparent."""
    w, h = len(codes_a) * 8, 16
    img = [[(0, 0, 0, 0)] * w for _ in range(h)]
    for row, codes in enumerate((codes_a, codes_b)):
        for ci, code in enumerate(codes):
            for ly in range(8):
                px, inv = glyph_pixels(code, ly, charset)
                for b, v in enumerate(px):
                    col = 0 if v == 0 else (pf3 if (inv and v == 3) else pal[v])
                    img[row * 8 + ly][ci * 8 + b] = (0, 0, 0, 255) if col == 0 and v == 3 \
                        else ((CMAP[col] + (255,)) if v else (0, 0, 0, 0))
    return img


def save_rgba(img, path):
    from PIL import Image
    h, w = len(img), len(img[0])
    im = Image.new("RGBA", (w, h))
    im.putdata([img[y][x] for y in range(h) for x in range(w)])
    im.save(path)


def save_rgb(img, path):
    from PIL import Image
    h, w = len(img), len(img[0])
    im = Image.new("RGB", (w, h))
    im.putdata([img[y][x] for y in range(h) for x in range(w)])
    im.save(path)


def target_codes(t):
    src = TARGET_TYPES[t]
    b = r8(src, 16)
    return list(b[:8]), list(b[8:16])


def mine_art():
    """16x12 RGBA composite: row A = B5,B6 (8 lines), row B = B7 at x+8."""
    img = [[(0, 0, 0, 0)] * 16 for _ in range(12)]
    for row, codes in ((0, [0xB5, 0xB6]), (1, [0x00, 0xB7])):
        for ci, code in enumerate(codes):
            for ly in range(8):
                y = row * 8 + ly
                if y >= 12:
                    continue
                px, inv = glyph_pixels(code, ly)
                for b, v in enumerate(px):
                    if v == 0:
                        continue
                    col = 0x00 if (inv and v == 3) else (0x24, 0x04, 0x2A)[v - 1]
                    img[y][ci * 8 + b] = CMAP[col] + (255,)
    return img


def cloud_art():
    shapes = {p: list(r8(CLOUD_SRC[p], 8)) for p in range(4)}
    img = [[(0, 0, 0, 0)] * 64 for _ in range(8)]
    cols = {0: 0x0C, 1: 0x0C, 2: 0x0E, 3: 0x0E}
    for p, sh in shapes.items():
        for ly in range(8):
            for bit in range(8):
                if sh[ly] & (0x80 >> bit):
                    for d in range(2):
                        img[ly][p * 16 + bit * 2 + d] = CMAP[cols[p]] + (255,)
    return shapes, img


def boat_art():
    la = list(r8(0x2C5A + 12, 8))
    lb = list(r8(0x2C8A + 12, 8))
    ra = list(r8(0x2CAA + 28, 8))
    rb = list(r8(0x2CDA + 28, 8))
    left = code_block_png(la, lb)                    # rows 21-22 palette
    right = code_block_png(ra, rb)                   # rows 23-24 palette
    return {"left_codes_a": la, "left_codes_b": lb,
            "right_codes_a": ra, "right_codes_b": rb}, left, right


def shot_art():
    shapes = {band: list(r8(a, 8)) for band, a in SHOT_SRC.items()}
    return {"shapes_by_life_band": {str(k): v for k, v in shapes.items()},
            "set_masks_per_slot": list(r8(SHOT_MASK_SET, 8)),
            "clear_masks_per_slot": list(r8(SHOT_MASK_CLR, 8))}


# --------------------------------------------------------------------- trace
def load(name):
    return K.trace_regions(DATA / f"atari_trace_{name}.json")


def drift_frame(regions):
    prev = None
    for i, r in enumerate(regions):
        b = r["blk"][0x3B]
        if prev is not None and b == ((prev + 1) & 0xFF):
            return i
        prev = b
    return None


# --------------------------------------------------------------------- render
def render_frame(state, x14):
    """Return (img[216][320] GTIA values, layer[216][320] owner label)."""
    blk, disp, scr, colt, dli, pmg = (state[k] for k in
                                      ("blk", "disp", "scr", "colt", "dli", "pmgmem"))
    X = (x14 >> 4) & 3
    if X == 3:
        X = 1
    reg = {"bk": 0x36, "pf0": 0x2E, "pf1": 0x0C, "pf2": 0xC4, "pf3": 0x00,
           "chbase": 0x38, "ink": 0x00}
    pmcol = [0x0C, 0x0C, 0x0E, 0x0E]
    hpos = [blk[0x3B], blk[0x3C], blk[0x3D], blk[0x3E]]
    L = {k: [None] * 216 for k in ("bk", "pf0", "pf1", "pf2", "chbase", "ink",
                                   "pm0", "pm1", "pm2", "pm3", "h0", "h1", "h2", "h3")}
    ev = {18: {"bk": colt[9]}, 26: {"bk": colt[10]}, 34: {"bk": colt[11]},
          32: {"pm0": colt[0], "pm1": colt[1]}, 33: {"pm2": colt[2], "pm3": colt[3]},
          40: {"pf1": colt[5]}, 41: {"h0": blk[0x2F], "h1": blk[0x30]},
          42: {"h2": blk[0x31], "h3": blk[0x32]}, 44: {"pf0": colt[4]},
          45: {"pf2": colt[6], "bk": dli[6]},
          82 + X: {"bk": dli[7]}, 130 + X: {"bk": dli[8], "pf2": dli[8]},
          144: {"chbase": 0x20}, 160: {"chbase": 0x38, "pf2": colt[6], "pf1": dli[10]},
          191: {"chbase": 0x20, "pf2": dli[9], "pf1": dli[11], "ink": 0x90}}
    for y in range(216):
        for k, v in ev.get(y, {}).items():
            if k.startswith("pm"):
                pmcol[int(k[2])] = v
            elif k.startswith("h"):
                hpos[int(k[1])] = v
            else:
                reg[k] = v
        for k in ("bk", "pf0", "pf1", "pf2", "chbase", "ink"):
            L[k][y] = reg[k]
        for i in range(4):
            L["pm%d" % i][y] = pmcol[i]
            L["h%d" % i][y] = hpos[i]

    rows = K.build_row_table(disp)
    lms = K.row_lms_sequence(rows)
    op = [disp[r["dl"] - 0x500] for r in rows]
    img = [[0] * 320 for _ in range(216)]
    opaque = [[False] * 320 for _ in range(216)]
    for v in range(27):
        ridx = (v + 1) if v < 26 else 0
        l = lms[ridx]
        kind = rows[ridx]["kind"]
        for ly in range(8):
            y = v * 8 + ly
            bk, pf0, pf1, pf2 = L["bk"][y], L["pf0"][y], L["pf1"][y], L["pf2"][y]
            if kind == "blank" or l is None:
                for x in range(320):
                    img[y][x] = bk
                continue
            buf = disp if 0x0500 <= l < 0x0600 else scr
            base = l - (0x0500 if 0x0500 <= l < 0x0600 else 0x2500)
            if kind == "mode4":
                hsc = 0
                if (op[ridx] & 0x10) and (ridx - 1) in HSCROL_ROWS:
                    hsc = 32 - 2 * blk[8 + HSCROL_ROWS[ridx - 1]]
                codes = buf[base:base + 44]
                CH = CH4 if L["chbase"][y] == 0x38 else CH2
                for x in range(320):
                    fx = x + hsc
                    ci = fx >> 3
                    if ci < 0 or ci >= len(codes):
                        img[y][x] = bk
                        continue
                    code = codes[ci]
                    g = CH[(code & 0x7F) * 8 + ly]
                    vv = (g >> (6 - 2 * ((fx & 7) >> 1))) & 3
                    if vv:
                        opaque[y][x] = True
                    img[y][x] = ((bk, pf0, pf1, reg["pf3"]) if code & 0x80
                                 else (bk, pf0, pf1, pf2))[vv]
            else:
                codes = buf[base:base + 40]
                for x in range(320):
                    ci = x >> 3
                    if ci >= 40:
                        img[y][x] = bk
                        continue
                    code = codes[ci]
                    bit = (CH2[(code & 0x7F) * 8 + ly] >> (7 - (x & 7))) & 1
                    if code & 0x80:
                        bit ^= 1
                    if bit:
                        img[y][x] = L["ink"][y]
                        opaque[y][x] = True
                    else:
                        img[y][x] = bk
    lay = [["bg"] * 320 for _ in range(216)]
    for p in range(4):
        page = pmg[(1 + p) * 256:(2 + p) * 256]
        for pidx in range(256):
            y = pidx - 16
            if not (0 <= y < 216) or not page[pidx]:
                continue
            val = page[pidx]
            x0 = (L["h%d" % p][y] - 48) * 2
            for bit in range(8):
                if val & (0x80 >> bit):
                    for d in range(2):
                        x = x0 + bit * 2 + d
                        if 0 <= x < 320 and not opaque[y][x]:
                            img[y][x] = L["pm%d" % p][y]
                            lay[y][x] = "player%d" % p
    mpage = pmg[0:256]
    hposm = [blk[0x2B], blk[0x2C], blk[0x2D], blk[0x2E]]
    for pidx in range(256):
        y = pidx - 16
        if not (0 <= y < 216) or not mpage[pidx]:
            continue
        for m in range(4):
            bits2 = (mpage[pidx] >> (2 * m)) & 3
            if not bits2:
                continue
            x0 = (hposm[m] - 48) * 2
            for k in range(2):
                if bits2 & (2 >> k):
                    for d in range(2):
                        x = x0 + k * 2 + d
                        if 0 <= x < 320 and not opaque[y][x]:
                            img[y][x] = 0x00        # observed: P0 shot pixels black
                            lay[y][x] = "missile%d" % m
    return img, lay


# --------------------------------------------------------------------- positions
def slot_fields(blk, s):
    return {"occ": blk[0x45 + s], "type": blk[0x48 + s], "aux": blk[0x4B + s],
            "e4e": blk[0x4E + s], "dir": blk[0x51 + s], "ctr": blk[0x54 + s],
            "timer": blk[0x57 + s]}


def extract_positions(state, x14):
    blk, disp = state["blk"], state["disp"]
    rows = K.build_row_table(disp)
    lms = K.row_lms_sequence(rows)
    out = {"clouds": {}, "targets": [], "mines": [], "player_boats": {},
           "shots": []}
    for p in range(4):
        hpos = blk[0x3B + p]
        out["clouds"]["P%d" % p] = {
            "hpos": hpos, "x_px": (hpos - 48) * 2, "y_px": 12 if p < 2 else 16,
            "shape_src": "$%04X" % CLOUD_SRC[p],
            "colour": "$0C" if p < 2 else "$0E"}
    for s in range(3):
        f = slot_fields(blk, s)
        ra, rb = 7 + 2 * s, 8 + 2 * s
        k = lms[ra] - TEMPLATE[ra]
        c = blk[8 + s]
        # art box top-left x (first code cell, char 44 of the 44-byte fetch)
        x_box = 8 * (44 - k) - 32 + 2 * c
        out["targets"].append({"slot": s, **f, "lms_a": lms[ra], "lms_b": lms[rb],
                               "k": k, "hscrol": c, "x_box": x_box,
                               "y_px": 48 + 16 * s,
                               "art": TARGET_TYPES.get(f["type"]) and
                               "$%04X" % TARGET_TYPES[f["type"]]})
    for cidx, (ra, rb) in MINE_PAIR_ROWS.items():
        k = lms[ra] - TEMPLATE[ra]
        c = blk[8 + cidx]
        cellA, cellB = MINE_STRIPS[cidx]
        xs = []
        for n in range(8):
            x = 8 * (cellA + 10 * n - lms[ra]) - (32 - 2 * c)
            xs.append(x)
        out["mines"].append({"pair": cidx, "rows_dl": [ra, rb],
                             "y_px": 96 + 16 * (cidx - 3), "k": k,
                             "hscrol": c, "lms_a": lms[ra],
                             "x_b5_period": xs,
                             "visible_indices": [n for n, x in enumerate(xs)
                                                 if -16 <= x < 320]})
    for p, (ra, rb) in enumerate(((21, 22), (23, 24))):
        X = blk[0x8D + p]
        k = lms[ra] - TEMPLATE[ra]
        c = blk[8 + 6 + p] if p == 0 else blk[0x10]
        out["player_boats"]["P%d" % p] = {
            "x_state": X, "lms_a": lms[ra], "k": k, "hscrol": c,
            "x_left_px": 2 * X - 128, "y_px": 160 + 32 * p,
            "width_px": 64, "height_px": 16}
    for slot in range(8):
        life = blk[0x23 + slot]
        sx = blk[0x2B + slot]
        if life or sx:
            out["shots"].append({
                "slot": slot, "player": slot >> 2, "life": life, "x": sx,
                "glyph_offset": blk[0x13 + slot],
                "y_top_px": (blk[0x13 + slot] - 16) if blk[0x13 + slot] else None,
                "x_px_left": (sx - 48) * 2,
                "via": "missile M%d (4 px)" % (slot & 3) if slot < 4 else
                       "player P%d (16 px)" % (slot & 3)})
    return out


# --------------------------------------------------------------------- invariants
def check_invariants(name):
    d, regions = load(name)
    drift = drift_frame(regions)
    stats = Counter()
    fails = []
    mine_odd = []
    for i, r in enumerate(regions):
        if r["os"][6] != 0:
            continue
        scr, blk = r["scr"], r["blk"]
        stats["play_frames"] += 1
        for s in range(3):
            f = slot_fields(blk, s)
            t = f["type"]
            cellA = 0x275E - 0x2500 + 0x60 * s     # row A codes (table A: $275E/$27BE/$281E)
            cellB = 0x278E - 0x2500 + 0x60 * s     # row B codes (table B: $278E/$27EE/$284E)
            gotA = list(scr[cellA:cellA + 8])
            gotB = list(scr[cellB:cellB + 8])
            if t in TARGET_TYPES:
                # type 7 (super-sub, slot 1 only) has three art frames selected
                # by its ctr ($3055): <$40 art A ($2596), $40..$7F art B ($25A6),
                # >=$80 art C ($25B6) - foreground routine $0F70-$0FA6.
                src = TARGET_TYPES[t]
                if t == 7:
                    ctr7 = blk[0x55]
                    src = 0x2596 if ctr7 < 0x40 else (0x25A6 if ctr7 < 0x80 else 0x25B6)
                expA, expB = list(r8(src, 8)), list(r8(src + 8, 8))
                stats["target_art_checked"] += 1
                ok = (gotA == expA and gotB == expB)
                if not ok and t in (9, 10, 11):
                    # the row buffer shows the previous explosion art for one
                    # frame after type++ (refresh happens when timer==8)
                    prev = {9: 8, 10: 9, 11: 10}[t]
                    srcp = TARGET_TYPES.get(prev, 0x25C6)
                    ok = gotA == list(r8(srcp, 8)) and gotB == list(r8(srcp + 8, 8))
                    if ok:
                        stats["target_art_one_frame_lag"] += 1
                if not ok:
                    fails.append([name, i, "target_art", s, t, gotA, gotB, hex(src)])
            elif t in (0, 11) and not f["occ"]:
                if any(gotA) or any(gotB):
                    stats["empty_slot_residual_art"] += 1
        for cidx in MINE_STRIPS:
            cellA, cellB = MINE_STRIPS[cidx]
            for n in range(8):
                a = scr[cellA + 10 * n - 0x2500:cellA + 10 * n - 0x2500 + 2]
                b = scr[cellB + 10 * n - 0x2500 - 1:cellB + 10 * n - 0x2500 + 1]
                if list(a) == [0xB5, 0xB6] and b == bytes([0x00, 0xB7]):
                    stats["mine_cells_ok"] += 1
                else:
                    # NOT a failure: the playfield-explosion record blit ($0D7E +
                    # $12E3) and the 2 post-INIT boundary frames overwrite strip
                    # cells with burst glyph codes / zeros (see spec).
                    stats["mine_cells_other"] += 1
                    if len(mine_odd) < 12:
                        mine_odd.append([name, i, cidx, n, a.hex(), b.hex()])
        for p, dst in CLOUD_DST.items():
            shape = r["pmgmem"][dst - 0x3300:dst - 0x3300 + 8]
            if list(shape) != list(r8(CLOUD_SRC[p], 8)):
                fails.append([name, i, "cloud_shape", p, shape.hex()])
            else:
                stats["cloud_shapes_ok"] += 1
    if mine_odd:
        stats["mine_cells_other_first_samples"] = mine_odd
    return stats, fails


# --------------------------------------------------------------------- main
def main(argv):
    OUT.mkdir(parents=True, exist_ok=True)
    report = {"tool": "tools/play_objects_analysis.py", "art": {}, "invariants": {},
              "verification": [], "notes": {
                  "coords": "320x216 active area = raw screenshot x 8..327, y 0..215",
                  "ink": "mode-2 lit pixels observed (0,14,77) = probe GTIA $90",
                  "p0_shots": "P0 missile pixels observed GTIA $00 (black)"}}

    # ---------------- art extraction
    art = {"charset": {"mode4": "$3800 (assets/atari/extracted/charset_mode4.bin)",
                       "mode2": "$2000 (runtime image)"},
           "palette_gtia_to_rgb": {"$%02X" % k: "#%02X%02X%02X" % v
                                   for k, v in CMAP.items()},
           "target_types": {}, "mines": {}, "clouds": {}, "player_boats": {},
           "shots": {}, "type7_banner": {}}
    for t in sorted(TARGET_TYPES):
        a, b = target_codes(t)
        art["target_types"][str(t)] = {
            "src_pointer": "$%04X" % TARGET_TYPES[t],
            "codes_row_a": ["$%02X" % c for c in a],
            "codes_row_b": ["$%02X" % c for c in b],
            "inverse_codes": any(c & 0x80 for c in a + b)}
        save_rgba(code_block_png(a, b), OUT / f"target_type_{t}.png")
    art["mines"] = {
        "glyphs": {"b5 ($35)": r8(0x3800 + 0x35 * 8, 8).hex(" "),
                   "b6 ($36)": r8(0x3800 + 0x36 * 8, 8).hex(" "),
                   "b7 ($37)": r8(0x3800 + 0x37 * 8, 8).hex(" ")},
        "codes": {"row_a": ["$B5", "$B6"], "row_b": ["$00", "$B7"]},
        "strip_cells": {str(k): {"b5_cells": ["$%04X" % (v[0] + 10 * n) for n in range(8)],
                                 "b7_cells": ["$%04X" % (v[1] + 10 * n) for n in range(8)],
                                 "dl_rows": list(MINE_PAIR_ROWS[k])}
                        for k, v in MINE_STRIPS.items()},
        "sizes_px": {"row_a": "16 x 8 per mine (B5+B6)", "row_b": "8 x 4 (B7 at +8 px)",
                     "composite": "16 x 12"}}
    save_rgba(mine_art(), OUT / "mine_16x12.png")
    shapes, cloudimg = cloud_art()
    art["clouds"] = {"shapes_hex": {("P%d" % p): bytes(v).hex(" ") for p, v in shapes.items()},
                     "src_cells": {("P%d" % p): "$%04X" % a for p, a in CLOUD_SRC.items()},
                     "live_cells": {("P%d" % p): "$%04X" % a for p, a in CLOUD_DST.items()},
                     "size_px": "16 x 8 per cloud (8 bits x 2 px), single-line PMG",
                     "colours": {"P0/P1": "$0C", "P2/P3": "$0E"},
                     "initial_hpos": [0x40, 0x48, 0xC0, 0xC8],
                     "y_rows_px": {"P0/P1": 12, "P2/P3": 16}}
    save_rgba(cloudimg, OUT / "clouds_4x16x8.png")
    boats, left, right = boat_art()
    art["player_boats"] = {"left": {k: ["$%02X" % c for c in v] for k, v in boats.items() if k.startswith("left")},
                           "right": {k: ["$%02X" % c for c in v] for k, v in boats.items() if k.startswith("right")},
                           "size_px": "64 x 16 each (8 glyph cols x 2 rows)",
                           "x_left_px": "2*$308D-128 (P0), 2*$308E-128 (P1)",
                           "y_px": "160 (P0 rows 21-22), 192 (P1 rows 23-24)"}
    save_rgba(left, OUT / "player_boat_left_64x16.png")
    save_rgba(right, OUT / "player_boat_right_64x16.png")
    art["shots"] = shot_art()
    art["type7_banner"] = {
        "dl_patch": "rows 19-20 -> opcodes $44/$84 (mode 4) LMS $26E6 / $270E",
        "codes_row_a": ["$%02X" % c for c in r8(0x26E6 + 12, 9)],
        "codes_row_b": ["$%02X" % c for c in r8(0x270E + 12, 5)],
        "y_px": 144, "note": "uses CHBASE $20 (mode-2 charset) as mode-4 glyphs"}
    report["art"] = {"files": sorted(p.name for p in OUT.glob("*.png"))}
    (OUT / "art.json").write_text(json.dumps(art, indent=1) + "\n", encoding="utf-8")

    # ---------------- motion tables (per play frame) for three scenarios
    motion = {}
    for name in ("play_idle", "play_move", "play_fire"):
        d, regions = load(name)
        drift = drift_frame(regions)
        rows_out = []
        for i, r in enumerate(regions):
            if r["os"][6] != 0:
                continue
            blk, disp = r["blk"], r["disp"]
            rows = K.build_row_table(disp)
            lms = K.row_lms_sequence(rows)
            e = {"f": i}
            for s in range(3):
                f = slot_fields(blk, s)
                ra = 7 + 2 * s
                k = lms[ra] - TEMPLATE[ra]
                e["t%d" % s] = [f["occ"], f["type"], f["ctr"], blk[8 + s], k,
                                8 * (44 - k) - 32 + 2 * blk[8 + s]]
            e["wave_k"] = [lms[13] - TEMPLATE[13], lms[15] - TEMPLATE[15],
                           lms[17] - TEMPLATE[17]]
            e["wave_c"] = [blk[0x0B], blk[0x0C], blk[0x0D]]
            e["mine0_x"] = [8 * (MINE_STRIPS[3][0] + 10 * n - lms[13]) - (32 - 2 * blk[0x0B])
                            for n in range(8)]
            e["cloud_hpos"] = [blk[0x3B], blk[0x3C], blk[0x3D], blk[0x3E]]
            e["cloud_x"] = [(blk[0x3B + p] - 48) * 2 for p in range(4)]
            e["px"] = [blk[0x8D], blk[0x8E]]
            e["sub_x"] = [2 * blk[0x8D] - 128, 2 * blk[0x8E] - 128]
            e["shots"] = [[blk[0x23 + j], blk[0x2B + j]] for j in range(8)]
            rows_out.append(e)
        motion[name] = {"drift_frame": drift, "frames": rows_out}
    (OUT / "motion.json").write_text(json.dumps(motion, separators=(",", ":")) + "\n",
                                     encoding="utf-8")
    # ---------------- invariants
    for name in INVARIANTS:
        stats, fails = check_invariants(name)
        report["invariants"][name] = {"stats": dict(stats), "fail_count": len(fails),
                                      "first_fails": fails[:5]}
        print(f"invariants {name}: {dict(stats)} fails={len(fails)}")
    (OUT / "invariants.json").write_text(json.dumps(report["invariants"], indent=1) + "\n",
                                         encoding="utf-8")

    # ---------------- verification against real Atari screenshots
    cache = {}
    pos = {}
    for name, label in VERIFY:
        if name not in cache:
            d, regions = load(name)
            cache[name] = (d, regions, drift_frame(regions))
        d, regions, drift = cache[name]
        rec = label - 1
        if rec >= len(regions) or regions[rec]["os"][6] != 0:
            report["verification"].append({"scenario": name, "label": label,
                                           "record": rec, "skipped": "not a play frame"})
            print(f"verify {name} {label}: skipped (mode != 0 / out of range)")
            continue
        x14 = (rec - drift) & 0xFF
        img, lay = render_frame(regions[rec], x14)
        shots = {s["frame"]: s["path"] for s in d.get("screenshots", [])}
        from PIL import Image
        im = Image.open(ROOT / shots[label]).convert("RGB")
        mism = []
        for y in range(216):
            for x in range(320):
                if im.getpixel((x + 8, y)) != CMAP.get(img[y][x]):
                    mism.append((x, y, img[y][x], lay[y][x], im.getpixel((x + 8, y))))
        entry = {"scenario": name, "label": label, "record": rec,
                 "x14": x14, "mismatch_px": len(mism),
                 "mismatch_of": 320 * 216,
                 "mismatch_obj_field_px": sum(1 for m in mism if m[1] < 192),
                 "mismatch_examples": [[m[0], m[1], "$%02X" % m[2], m[3]] for m in mism[:8]]}
        report["verification"].append(entry)
        print(f"verify {name:28s} label {label:5d} rec {rec:5d} $14={x14:3d}: "
              f"{len(mism)} / {320 * 216} px mismatch")
        if (name, label) in PRIMARY:
            save_rgb([[CMAP.get(v, (255, 0, 255)) for v in row] for row in img],
                     OUT / f"reconstructed_{name}_{rec}.png")
            diff = [[(255, 0, 255) if im.getpixel((x + 8, y)) != CMAP.get(img[y][x])
                     else tuple(int(c * 0.35) for c in CMAP.get(img[y][x]))
                     for x in range(320)] for y in range(216)]
            save_rgb(diff, OUT / f"diff_{name}_{rec}.png")
            pos[f"{name}_{rec}"] = {"x14": x14, **extract_positions(regions[rec], x14)}
    (OUT / "verification.json").write_text(json.dumps(report, indent=1) + "\n",
                                           encoding="utf-8")
    (OUT / "positions.json").write_text(json.dumps(pos, indent=1) + "\n", encoding="utf-8")
    ok = [v for v in report["verification"] if "mismatch_px" in v]
    print(f"verification: {sum(1 for v in ok if v['mismatch_px'] == 0)}/{len(ok)} play "
          f"screenshots pixel-exact; total mismatching px {sum(v['mismatch_px'] for v in ok)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))







