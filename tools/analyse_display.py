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

# band schedule (docs/FEASIBILITY.md §2 / tools/check_palette_fit.py).
# The background (BK) transitions were re-measured on the live Altirra
# capture / recon PNG and land ~8..14 lines earlier than the old 24/32/40/48/
# 88/136 schedule (the DLI keys BK to VCOUNT, screen starts 14 lines down);
# the playfield-colour switches keep their original lines because the hill
# greens must survive until the sea band.  Measured BK landings: 10/18/26/
# 37/75/123 (see build/diag_tools/diag11 band scan).
INIT = {"BK": 0x36, "PF0": 0x0E, "PF1": 0x0E, "PF2": 0x0C}
# Measured on the live Altirra capture (screen-row coordinates, see
# build/diag_tools/diag15.py band scan): the background bands land at
# 18/26/32/46/84/131, a few lines above the old VCOUNT-derived schedule.
BAND_EVENTS = [
    (18, {"BK": 0x38}),
    (26, {"BK": 0x3A}),
    (32, {"BK": 0x3C}),
    (46, {"BK": 0x94}),
    (48, {"PF1": 0x04, "PF0": 0x24, "PF2": 0x2A}),
    (84, {"BK": 0x96}),
    (131, {"BK": 0x98, "PF2": 0x98}),
    (168, {"PF2": 0x2A, "PF1": 0x04}),
    (200, {"PF2": 0x98, "PF1": 0x00}),
]

# GTIA value -> RGB from tools/check_palette_fit.py. $04 is rendered as the
# dark-blue title/HUD text colour measured in the Altirra captures; $24/$2A
# remain provisional median fits (G4 item).
CMAP = {0x36: (0xAD, 0x52, 0x16), 0x38: (0xC8, 0x6D, 0x39),
        0x3A: (0xF0, 0x93, 0x65), 0x3C: (0xFF, 0xB6, 0x8C),
        0x94: (0x00, 0x48, 0x9D), 0x96: (0x00, 0x6E, 0xC5),
        0x98: (0x2A, 0x88, 0xE0), 0x00: (0x00, 0x0E, 0x4D),
        0x0C: (0x00, 0x5F, 0x00), 0x0E: (0x00, 0x5F, 0x00),
        0x04: (0x00, 0x0E, 0x4D), 0x24: (0x2A, 0x6E, 0x9D),
        0x2A: (0x00, 0x5F, 0x9D),
        # measured on the live Altirra capture (clouds / ship / sub / sun):
        0x9A: (0xCD, 0xC6, 0xD2), 0x9C: (0xFF, 0xEA, 0x8F),
        0x9E: (0x3E, 0x3C, 0x3F), 0xA0: (0x65, 0x3D, 0x00),
        0xA2: (0xD2, 0xA3, 0x3A), 0xA4: (0xF3, 0xEB, 0xF8)}

# Mode-4 picture rows are not a plain 4-colour playfield: each row's four
# 2-bit charset values map to the colours of that band (measured per row on
# the live capture, build/diag_tools/diag25.py).  0x9A = cloud/cap grey etc.
M4PAL = {
    3: (0x3A, 0x3A, 0x9A, 0x3A),
    4: (0x0C, 0x3C, 0x0C, 0x0C),
    5: (0x0C, 0x94, 0x0C, 0x0C),
    6: (0x94, 0x94, 0x94, 0x94),
    7: (0x94, 0x94, 0x94, 0x94),
    8: (0x94, 0x94, 0x94, 0x94),
    9: (0x94, 0x94, 0x94, 0x94),
    10: (0x96, 0x96, 0x94, 0x96),
    11: (0x96, 0x96, 0x96, 0x96),
    12: (0x96, 0x96, 0x96, 0x96),
    21: (0x98, 0x04, 0x98, 0x98),
    22: (0x98, 0x98, 0x98, 0x98),
    23: (0x98, 0x98, 0x98, 0x98),
    24: (0x98, 0x98, 0x98, 0x98),
}

# Mode-2 ($2000) charset: 128 eight-byte glyphs, bit 7 leftmost.  The title
# text rows are mode 2 and read it (verified against the live Altirra render).
CHARSET_MODE2 = K.load_image()[0x2000 - 0x0400:0x2400 - 0x0400]


def regs_at(line: int) -> dict:
    cur = dict(INIT)
    for ln, upd in BAND_EVENTS:
        if line >= ln:
            cur.update(upd)
    return cur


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
    """Return (img 216x320 of GTIA values, per-row meta)."""
    scr = regions["scr"]
    live_rows = K.build_row_table(regions["disp"])
    seq = K.row_lms_sequence(live_rows)
    lms = list(seq)
    counters = [0] * 27
    if frame_state is not None:
        hi = [r for r in range(27) if row_table[r].get("hscrol_idx") is not None]
        for i, r in enumerate(hi):
            lms[r] = frame_state["x"][i]
            counters[r] = frame_state["c"][i]

    img = [[0] * 320 for _ in range(216)]
    meta = []
    for r in range(27):
        rt = row_table[r]
        regs = regs_at(min(r * 8, 215))
        # The recorded model table preserves the static DL's row geometry and
        # HSCROL indices, but a frame's ANTIC mode can differ when the game
        # patches a second display-list page (title rows 13-18 are the clearest
        # case).  The captured $0500 window is the display list actually being
        # fetched, so take the mode from those live bytes.
        kind, l = live_rows[r]["kind"], lms[r]
        info = {"row": r, "dl": rt["dl"], "kind": kind, "lms": l,
                "hscrol_idx": rt.get("hscrol_idx"), "counter": counters[r],
                "colours": {}}
        if kind == "blank" or l is None:
            cols = {}
            for ly in range(8):
                rl = regs_at(r * 8 + ly)     # DLI bands live inside rows
                for x in range(320):
                    img[r * 8 + ly][x] = rl["BK"]
                cols[rl["BK"]] = cols.get(rl["BK"], 0) + 320
            info["colours"] = cols
            meta.append(info)
            continue
        # HSCROL applies to the graphics (mode 4) rows only; the title's text
        # rows are centred and must not shift.
        hscrol_px = 2 * counters[r] if kind == "mode4" else 0
        buf, off = row_buffer(regions, l)
        if buf is None:
            for ly in range(8):
                rl = regs_at(r * 8 + ly)
                for x in range(320):
                    img[r * 8 + ly][x] = rl["BK"]
            info["colours"] = {}
            meta.append(info)
            continue
        strip = []
        for ly in range(8):
            b0 = off + ly * 40
            line = list(buf[b0:b0 + 40])
            if len(line) < 40:
                line += [0] * (40 - len(line))
            strip.append(line)
        cols = {}
        line0 = strip[0]
        for ly in range(8):
            rl = regs_at(r * 8 + ly)
            for x in range(320):
                if kind == "mode4":
                    ci, inv = K.mode4_pixel(strip[ly], x, hscrol_px, ly)
                    if inv:
                        ci = 3 - ci
                    pal = M4PAL.get(r)
                    if pal is not None:
                        img[r * 8 + ly][x] = pal[ci]
                        cols[pal[ci]] = cols.get(pal[ci], 0) + 1
                        continue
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