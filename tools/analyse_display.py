#!/usr/bin/env python3
"""Stage 3 analysis: decode golden display states and inspect what moves.

Reads a trace (tests/data/atari_trace_*.json), reconstructs one frame, and
decodes it to a 320x216 GTIA-value image with the validated display model
(tools/atari_dlkit.py + the band schedule of tools/check_palette_fit.py).
The row geometry / live LMS pointers / HSCROL counters come from
docs/display_model_state.json when the scenario is present there, so this
decodes exactly the state Stage 3 has to render.

usage: python tools/analyse_display.py <scenario> <frame> [--dump PNG]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import atari_dlkit as K  # noqa: E402

# Colour-register state at the top of the frame (before any DLI fires).
# Top-of-frame colour-register state: the OS VBI restores COLPM0-3 and
# COLPF0-3 from the COLOR shadows $02C0-$02C7 and COLBK from $02C8 (measured
# live in lead_probe_out/ram_play.bin: 0C 0C 0E 0E 2E 0C C4 00 36 -> PM0-3
# grey, PF0=$2E sun yellow, PF1=$0C cloud grey, PF2=$C4 hill green,
# PF3=$00 black, BK=$36; the old 0E/0E/0C values were guesses that mis-coloured
# the hill and cloud bands).  PF3/COLPF3 ($D019) is never written by the game
# (ATARI_RE_SPEC §3.2); live walk 2026-12-16 shows COLPF3=$00 on every
# scanline.  It is the fifth playfield colour of the inverse ANTIC-mode-4
# cells that draw the black submarine.
INIT = {"BK": 0x36, "PF0": 0x2E, "PF1": 0x0C, "PF2": 0xC4, "PF3": 0x00}

# Per-handler WSYNC landing schedule (register model).  Each entry is
# (landing_scanline, register, value): the GTIA colour register takes effect
# on `landing_scanline`.  A DLI fires at VCOUNT = handler's line; the handler
# burns N WSYNCs before the colour write, and the visible screen starts 9
# lines below VCOUNT 0, so landing = line + N - 9.  Derived from the handlers
# in docs/atari_disasm_0400.txt ($13F0/$140C/$1428/$1453/$1505/$1522/$153F/
# $1573) and cross-checked against tests/data/atari_raster_events.json.
# Verified on the live Altirra capture: the measured BK bands
# 0x36/0x38/0x3A/0x3C/0x94/0x96/0x98 land at scanlines
# 0/18/26/34/45/82/130 exactly.  (DLI2 $1428 also loads COLPM0-3=$1F6A=0x2A
# one WSYNC earlier at line 32; the playfield decode never reads the PM
# colours, so it is omitted here.)
REG_SCHEDULE = [
    (18, "BK", 0x38),    # DLI0  $13F0  VCOUNT 24,  3 WSYNC -> COLBK $1F73
    (26, "BK", 0x3A),    # DLI1  $140C  VCOUNT 32,  3 WSYNC -> COLBK $1F74
    (34, "BK", 0x3C),    # DLI2  $1428  VCOUNT 40,  3 WSYNC -> COLBK $1F75
    (40, "PF1", 0x04),   # DLI3  $1453  VCOUNT 48,  1 WSYNC -> COLPF1 $1F6F
    (44, "PF0", 0x24),   # DLI3  $1453  VCOUNT 48,  5 WSYNC -> COLPF0 $1F6E
    (45, "PF2", 0x2A),   # DLI3  $1453  VCOUNT 48,  6 WSYNC -> COLPF2 $1F70
    (45, "BK", 0x94),    # DLI3  $1453  VCOUNT 48,  6 WSYNC -> COLBK  $15B2
    (82, "BK", 0x96),    # DLI5  $153F  VCOUNT 88,  3 WSYNC -> COLBK  $15B3
    (130, "BK", 0x98),   # DLI8  $1573  VCOUNT 136, 3 WSYNC -> COLBK  $15B4
    (130, "PF2", 0x98),  # DLI8  $1573  VCOUNT 136, 3 WSYNC -> COLPF2 $15B4
    (160, "PF2", 0x2A),  # DLI10 $1505  VCOUNT 168, 1 WSYNC -> COLPF2 $1F70
    (160, "PF1", 0x04),  # DLI10 $1505  VCOUNT 168, 1 WSYNC -> COLPF1 $15B6
    (192, "PF2", 0x98),  # DLI12 $1522  VCOUNT 200, 1 WSYNC -> COLPF2 $15B5
    (192, "PF1", 0x00),  # DLI12 $1522  VCOUNT 200, 1 WSYNC -> COLPF1 $15B7
]

# GTIA value -> RGB, measured LIVE with tools/lead_colour_probe.py: disable the
# DLI (NMIEN $D40E=0 so the game cannot re-programme the registers), write one
# value V to every GTIA colour register (COLPM0-3 $D012-$D015, COLPF0-3
# $D016-$D019, COLBK $D01A), advance one frame, read the modal RGB of the
# 320x216 active area.  GTIA ignores colour bit 0, so odd values alias the
# preceding even value.  This supersedes the tools/check_palette_fit.py medians,
# which mis-attributed $00/$0C/$0E (the HUD text is $90 and the hill green is
# $C4, not $00/$0C/$0E) and carried bogus $9A-$A4 "cloud/sun/ship" entries:
# those GTIA values are blue-ish, and the objects are actually drawn with the
# playfield colours $00/$04/$0C/$0E/$24/$2A/$2E (see the colour-probe report).
CMAP = {0x00: (0x00, 0x00, 0x00), 0x04: (0x3E, 0x3C, 0x3F),
        0x0C: (0xCD, 0xC6, 0xD2), 0x0E: (0xF3, 0xEB, 0xF8),
        0x24: (0x65, 0x3D, 0x00), 0x2A: (0xD2, 0xA3, 0x3A),
        0x2E: (0xFF, 0xEA, 0x8F), 0x36: (0xAD, 0x52, 0x16),
        0x38: (0xC8, 0x6D, 0x39), 0x3A: (0xF0, 0x93, 0x65),
        0x3C: (0xFF, 0xB6, 0x8C), 0x90: (0x00, 0x0E, 0x4D),
        0x94: (0x00, 0x48, 0x9D), 0x96: (0x00, 0x6E, 0xC5),
        0x98: (0x2A, 0x88, 0xE0), 0x9A: (0x60, 0xAE, 0xFF),
        0x9C: (0x89, 0xD0, 0xFF), 0x9E: (0xB3, 0xF4, 0xFF),
        0xA0: (0x00, 0x04, 0x21), 0xA2: (0x00, 0x2C, 0x4D),
        0xA4: (0x00, 0x52, 0x74), 0xC4: (0x00, 0x5F, 0x00)}

# Mode-2 ($2000) charset: 128 eight-byte glyphs, bit 7 leftmost.  The title
# text rows are mode 2 and read it (verified against the live Altirra render).
CHARSET_MODE2 = K.load_image()[0x2000 - 0x0400:0x2400 - 0x0400]


def _reg_table() -> list[dict]:
    """Per-scanline colour-register values (216 dicts) built from REG_SCHEDULE.

    regs[y] is the {BK, PF0, PF1, PF2, PF3} state visible on scanline y: INIT plus
    every schedule entry whose landing_scanline <= y.  This is the per-line
    register model the HANDOFF asks for -- the DLI lands *inside* a character
    row, so one row can show two colours for the same 2-bit index.
    """
    cur = dict(INIT)
    sched = sorted(REG_SCHEDULE)
    tbl = []
    i = 0
    for y in range(216):
        while i < len(sched) and sched[i][0] <= y:
            cur[sched[i][1]] = sched[i][2]
            i += 1
        tbl.append(dict(cur))
    return tbl


def reconstruct(trace_path: Path, frame: int):
    d = json.loads(trace_path.read_text())
    regions = d["meta"]["format"]["regions"]
    cur = {r: bytearray(d["frames"][0]["full"][r]) for r in regions}
    for i in range(1, frame + 1):
        for r, diff in d["frames"][i].items():
            if r == "i":
                continue
            for off, v in diff.items():
                cur[r][int(off)] = v
    return d, {r: bytes(v) for r, v in cur.items()}


def load_scenario(name: str):
    p = ROOT / "docs" / "display_model_state.json"
    if not p.exists():
        return None
    dm = json.loads(p.read_text())
    for sc in dm["scenarios"]:
        if sc["scenario"] == name:
            return sc
    return None


def row_buffer(regions: dict, lms: int):
    """Screen-RAM rows live at $2500-$2FFF; the HUD rows (LMS $0580/$05A8)
    live in the $0500-$05FF display-window buffer captured as region 'disp'."""
    if lms is None:
        return None, 0
    if 0x0500 <= lms < 0x0600:
        return regions["disp"], lms - 0x0500
    return regions["scr"], lms - 0x2500


def decode_frame(regions: dict, row_table, frame_state):
    """Return (img 216x320 of GTIA values, per-row meta).

    Register model (HANDOFF "Still broken / open"):
      * visible screen row r is fetched from display-list row (r + 1) % 27 --
        the DL starts one row above the visible area and the last visible row
        wraps to the blank DL row 0;
      * colours come from the per-handler WSYNC landing schedule (REG_SCHEDULE
        -> _reg_table), not the old calibrated M4PAL/BAND_EVENTS tables, so a
        DLI landing inside a character row shows two colours for one 2-bit
        index;
      * mode 4 (five-colour glyph mode): the glyph byte carries four 2-bit
        indices; the colour map is BK/PF0/PF1/PF2, except that screen-code
        bit 7 swaps the `11` pattern's PF2 for the fifth colour PF3/COLPF3
        (the pixel bits are not complemented).  Mode 2 remains one bit per
        pixel with bit 7 true inverse.
    """
    blk = regions.get("blk", b"")
    live_rows = K.build_row_table(regions["disp"])
    seq = K.row_lms_sequence(live_rows)
    lms = list(seq)
    # HSCROL counter per display-list row (0 for the rows that do not scroll).
    counters = [0] * 27
    if frame_state is not None:
        hi = [r for r in range(27) if row_table[r].get("hscrol_idx") is not None]
        for i, r in enumerate(hi):
            lms[r] = frame_state["x"][i]
            counters[r] = frame_state["c"][i]
    else:
        # Live capture: the scroll counters live in the blk region ($3008..).
        for r, idx in K.HSCROL_ROWS.items():
            if 8 + idx < len(blk):
                counters[r] = blk[8 + idx]

    regs = _reg_table()
    img = [[0] * 320 for _ in range(216)]
    meta = []
    for r in range(27):                 # visible row
        src = (r + 1) % 27              # display-list row this visible row shows
        # The recorded model table preserves the static DL's row geometry and
        # HSCROL indices, but a frame's ANTIC mode can differ when the game
        # patches a second display-list page (title rows 13-18 are the clearest
        # case).  The captured $0500 window is the display list actually being
        # fetched, so take the mode from those live bytes.
        kind, l = live_rows[src]["kind"], lms[src]
        rt = row_table[src] if row_table else live_rows[src]
        info = {"row": r, "dl": rt["dl"], "kind": kind, "lms": l,
                "hscrol_idx": rt.get("hscrol_idx"), "counter": counters[src],
                "colours": {}}
        if kind == "blank" or l is None:
            cols = {}
            for ly in range(8):
                rl = regs[r * 8 + ly]     # DLI bands live inside rows
                for x in range(320):
                    img[r * 8 + ly][x] = rl["BK"]
                cols[rl["BK"]] = cols.get(rl["BK"], 0) + 320
            info["colours"] = cols
            meta.append(info)
            continue
        # DL bit 4 = HSCROL enable on a mode line (the title rows 7-12 and
        # 21-24 are $54/$D4, the mode-2 text rows are $42/$C2 -> bit clear,
        # rows 3-6 are $C4/$84/$04 -> bit clear).  With bit 4 set ANTIC
        # prefetches 4 glyph bytes (32 physical px) and HSCROL delays the
        # display by 2 px per counter unit, so the visible source window
        # starts at 8*LMS + 32 - 2*counter (px from the LMS byte; a 44-byte
        # fetch, not 40).  Verified live 2026-12-16 against real Altirra end
        # frames: title rows 6-11 15360/15360 px at title_attract frame 399
        # with this rule (old +2c rule 91.5%), play rows 20-23 exact at +32 px
        # with counter 0.  Bit-4-clear mode-4 rows have no shift/prefetch.
        dl = live_rows[src].get("dl")
        op = 0
        if dl is not None and 0x0500 <= dl < 0x0500 + len(regions["disp"]):
            op = regions["disp"][dl - 0x0500]
        hscrol_on = kind == "mode4" and bool(op & 0x10)
        hscrol_px = (32 - 2 * counters[src]) if hscrol_on else 0
        buf, off = row_buffer(regions, l)
        if buf is None:
            for ly in range(8):
                rl = regs[r * 8 + ly]
                for x in range(320):
                    img[r * 8 + ly][x] = rl["BK"]
            info["colours"] = {}
            meta.append(info)
            continue
        strip = []
        nlen = 44 if kind == "mode4" else 40   # 44: HSCROL rows fetch 4 extra glyph bytes
        for ly in range(8):
            b0 = off + ly * 40
            line = list(buf[b0:b0 + nlen])
            if len(line) < nlen:
                line += [0] * (nlen - len(line))
            strip.append(line)
        cols = {}
        line0 = strip[0]
        for ly in range(8):
            rl = regs[r * 8 + ly]
            for x in range(320):
                if kind == "mode4":
                    # Mode-4 rows: the game stores ONE code line per row at
                    # the LMS (the strip's first scanline = the visible top of
                    # that hill); every scanline of the row uses those codes,
                    # only the charset glyph scanline varies. Verified against
                    # the live Altirra render: line0 fetch = 94.82% play vs
                    # per-scanline ly*40 walk = 88.41%.
                    ci, inv = K.mode4_pixel(line0, x, hscrol_px, ly)
                    if inv:
                        # ANTIC modes 4/5 are FIVE-colour character modes:
                        # screen-code bit 7 switches the `11` pixel pattern
                        # from the fourth colour PF2 to the fifth playfield
                        # colour PF3 = COLPF3 (the pixel bits themselves are
                        # NOT complemented; live comparison 2026-12-16: the
                        # inverse sub art $B8-$C0 is pixel-identical to the
                        # normal boat art $38-$40 except every $2A gold pixel
                        # is $00 black).  The sub is drawn with inverse codes;
                        # COLBK=sea, PF0=$24, PF1=$04 and COLPF3=$00 (black,
                        # never written by the game; the OS VBI loads it from
                        # shadow $02C7), so its hull is BLACK on the Atari
                        # (capture colours 00/04/24/98, no $2A).  Mapping the
                        # `11` pattern to PF2 ($2A gold) is the "inverted gold
                        # submarine" bug.
                        reg = ("BK", "PF0", "PF1", "PF3")[ci]
                    else:
                        reg = ("BK", "PF0", "PF1", "PF2")[ci]
                else:
                    # Mode 2 text row: the 40 bytes at the LMS are the
                    # character codes of the whole 8-line row -- every
                    # scanline uses the same codes (verified against the
                    # live Altirra render: the game stores one code line per
                    # text row, glyphs come from the $2000 charset, bit 7
                    # leftmost, code bit 7 inverts).
                    fx = x + hscrol_px
                    gx = fx >> 3
                    code = line0[gx] if 0 <= gx < 40 else 0
                    on = (CHARSET_MODE2[(code & 0x7F) * 8 + ly]
                          >> (7 - (fx & 7))) & 1
                    if code & 0x80:
                        on ^= 1
                    reg = "PF1" if on else "BK"
                v = rl[reg]
                img[r * 8 + ly][x] = v
                cols[v] = cols.get(v, 0) + 1
        info["colours"] = cols
        meta.append(info)
    return img, meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("frame", type=int)
    ap.add_argument("--dump", default=None)
    args = ap.parse_args()

    trace = ROOT / "tests" / "data" / f"atari_trace_{args.scenario}.json"
    if not trace.exists():
        raise SystemExit(f"no trace {trace}")
    d, regions = reconstruct(trace, args.frame)

    sc = load_scenario(args.scenario)
    row_table, frame_state = None, None
    if sc is not None:
        row_table = sc["row_table"]
        for fr in sc["frames"]:
            if fr["f"] == args.frame:
                frame_state = fr
                break
        if frame_state is None:
            print(f"note: frame {args.frame} not in the display-model dump")

    img, meta = decode_frame(regions, row_table, frame_state)
    for m in meta:
        dl = m["dl"]
        if isinstance(dl, str):
            dl = int(dl.lstrip("$"), 16)
        print(f"row {m['row']:2d} dl=${dl:04X} {m['kind']:5s} "
              f"lms={('$%04X' % m['lms']) if m['lms'] is not None else '-':6s} "
              f"hidx={m['hscrol_idx']} cnt={m['counter']} "
              f"colours={m['colours']}")

    if args.dump:
        from PIL import Image
        im = Image.new("RGB", (320, 216))
        px = im.load()
        for y in range(216):
            for x in range(320):
                px[x, y] = CMAP.get(img[y][x], (255, 0, 255))
        im.save(args.dump)
        print("wrote", args.dump)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())