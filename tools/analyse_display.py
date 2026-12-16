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

# band schedule (docs/FEASIBILITY.md §2 / tools/check_palette_fit.py)
INIT = {"BK": 0x36, "PF0": 0x0E, "PF1": 0x0E, "PF2": 0x0C}
BAND_EVENTS = [
    (24, {"BK": 0x38}),
    (32, {"BK": 0x3A}),
    (40, {"BK": 0x3C}),
    (48, {"PF1": 0x04, "PF0": 0x24, "PF2": 0x2A, "BK": 0x94}),
    (88, {"BK": 0x96}),
    (136, {"BK": 0x98, "PF2": 0x98}),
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
        0x2A: (0x00, 0x5F, 0x9D)}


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
            for ly in range(8):
                for x in range(320):
                    img[r * 8 + ly][x] = regs["BK"]
            info["colours"] = {regs["BK"]: 8 * 320}
            meta.append(info)
            continue
        hscrol_px = 2 * counters[r]          # 1 counter step = 2 physical px
        buf, off = row_buffer(regions, l)
        if buf is None:
            for ly in range(8):
                for x in range(320):
                    img[r * 8 + ly][x] = regs["BK"]
            info["colours"] = {regs["BK"]: 8 * 320}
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
        for ly in range(8):
            for x in range(320):
                if kind == "mode4":
                    ci, inv = K.mode4_pixel(strip[ly], x, hscrol_px, ly)
                    if inv:
                        ci = 3 - ci
                    reg = ("BK", "PF0", "PF1", "PF2")[ci]
                else:
                    ci, inv = K.mode2_pixel(strip[ly], x, hscrol_px)
                    reg = "BK" if ci == 0 else "PF1"
                    if inv:
                        reg = "PF1" if ci == 0 else "BK"
                v = regs[reg]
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