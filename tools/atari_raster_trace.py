#!/usr/bin/env python3
"""Per-frame raster-source trace for Seawolf II (Stage 0).

Records, for every frame, the display-list LMS pointers of the 16 HSCROL rows,
the per-object HSCROL counters $3008-$3010, the DLI/colour tables and the
game mode.  Analysis of the saved JSON shows which rows really move and which
palette/CHBASE changes the DLI chain performs.

Usage (AltirraBridgeServer already running):
    python tools/atari_raster_trace.py --scenario play --frames 600
    python tools/atari_raster_trace.py --scenario title --frames 300
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atari_profile_stage0 import (  # noqa: E402
    DATA, AltirraBridge, boot, find_token, press_consol, run, scenario_input,
)

ROOT = Path(__file__).resolve().parent.parent

# (display-list entry address, row index in the 27-row screen, object slot)
# Slots: 0-2 targets, 3-5 scrolling background, 7 player 0, 8 player 1.
HSCROL_ROWS = [0x0528, 0x052B, 0x052E, 0x0531, 0x0534, 0x0537, 0x053A,
               0x053D, 0x0540, 0x0543, 0x0546, 0x0549, 0x0550, 0x0553,
               0x0556, 0x0559]
# Row index in the 27x8-line screen for each HSCROL display-list entry.
ROW_SCREEN = [7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 21, 22, 23, 24]
ROW_SLOT = [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 7, 7, 8, 8]


def snapshot(a) -> dict:
    dl = a.memdump(0x051F, 0x44)
    h = a.memdump(0x3008, 0x09)
    z = a.memdump(0x04C0, 0x10)
    zp = a.memdump(0x4E, 0x02)
    colors = a.memdump(0x1F6A, 0x0C)
    tables = a.memdump(0x15B2, 0x06)
    lms = []
    for e in HSCROL_ROWS:
        off = e - 0x051F
        lms.append(dl[off + 1] | (dl[off + 2] << 8))
    return {
        "dl": dl.hex(),
        "lms": lms,
        "hscrol": list(h),
        "mode": z[6],
        "last_player": z[7],
        "level": a.memdump(0x04CE, 1)[0],
        "masks": list(zp),
        "colors": list(colors),
        "tables": list(tables),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", choices=["play", "title", "bonus"], default="play")
    ap.add_argument("--frames", type=int, default=600)
    ap.add_argument("--out")
    ap.add_argument("--token")
    args = ap.parse_args()
    with AltirraBridge.from_token_file(args.token or find_token()) as a:
        boot(a)
        if args.scenario in ("play", "bonus"):
            press_consol(a, "start")
            run(a, 20)
        if args.scenario == "bonus":
            p = a.memdump(0x04C7, 1)[0]
            a.poke(0x04C0 + p, 0)
            a.poke(0x04C2 + p, 0x99)
            a.poke(0x3087, 1)
            a.poke(0x3088, 0x3B)
            run(a, 90)
        frames = []
        for f in range(args.frames):
            if args.scenario == "play":
                scenario_input(a, "play_sweep", f, args.frames)
            else:
                a.joy(0, "centre", fire=False)
            a.frame(1)
            a.clock()
            snap = snapshot(a)
            frames.append({"f": f, **snap})
        a.joy(0, "centre", fire=False)
        a.consol()
    out = Path(args.out) if args.out else DATA / f"atari_raster_{args.scenario}.json"
    payload = {
        "scenario": args.scenario,
        "frames": args.frames,
        "hscrol_rows": [{"entry": f"${e:04X}", "screen_row": r, "slot": s}
                        for e, r, s in zip(HSCROL_ROWS, ROW_SCREEN, ROW_SLOT)],
        "trace": frames,
    }
    out.write_text(json.dumps(payload), encoding="utf-8")
    print(f"wrote {len(frames)} frames to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
