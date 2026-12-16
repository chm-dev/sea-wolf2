#!/usr/bin/env python3
"""check_scene_decode.py - regression guard for the scene generator's decode.

Compares gen_nes_display.decode_atari() (the input the scene generator packs
into CHR/nametable/attribute/palette tables) against the validated display
model analyse_display.decode_frame() - the same path tools/compare_display.py
checks against the Altirra capture - for the scenario/frame pairs the shipped
scenes are generated from.  Requires 100% pixel identity (216x320) and exits
non-zero on any mismatch, so a future edit that re-diverges the generator from
the corrected display model fails here. The model itself is checked against the
Altirra captures by tools/compare_display.py and tools/check_decode_structure.py
(STAGE7_REPORT.md §13: mode-4 glyph fetch, live DL row modes and HSCROL).

usage: python tools/check_scene_decode.py [scenario:frame ...]
       (no args = the two shipped scene pairs)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from analyse_display import decode_frame, load_scenario, reconstruct  # noqa: E402
import gen_nes_display as G  # noqa: E402

# (scenario, frame) the shipped scenes are generated from:
#   src/nes/gfx_display_title.c <- title_attract f1
#   src/nes/gfx_display_play.c  <- play_idle f0 (with --mask-engine-rows)
DEFAULT_PAIRS = [("title_attract", 1), ("play_idle", 0)]


def check(scenario: str, frame: int) -> bool:
    trace = ROOT / "tests" / "data" / f"atari_trace_{scenario}.json"
    if not trace.exists():
        print(f"FAIL {scenario} f{frame}: no trace {trace}")
        return False
    _d, regions = reconstruct(trace, frame)
    sc = load_scenario(scenario)
    row_table = sc["row_table"] if sc else None
    frame_state = None
    if sc:
        frame_state = next((f for f in sc["frames"] if f["f"] == frame), None)
    ref, _meta = decode_frame(regions, row_table, frame_state)
    gen = G.decode_atari(regions, row_table, frame_state)
    diffs = [(y, x) for y in range(216) for x in range(320)
             if ref[y][x] != gen[y][x]]
    if diffs:
        rows = sorted({y for y, _ in diffs})
        print(f"FAIL {scenario} f{frame}: {len(diffs)}/69120 differing pixels, "
              f"display rows {rows[0]}-{rows[-1]} ({len(rows)} rows)")
        for y, x in diffs[:5]:
            print(f"    y={y} x={x}: gen=0x{gen[y][x]:02X} "
                  f"validated=0x{ref[y][x]:02X}")
        return False
    print(f"PASS {scenario} f{frame}: 216x320 identical "
          f"(frame_state={'yes' if frame_state else 'no'})")
    return True


def main() -> int:
    pairs = []
    for arg in sys.argv[1:]:
        scen, _, fr = arg.partition(":")
        pairs.append((scen, int(fr)))
    if not pairs:
        pairs = list(DEFAULT_PAIRS)
    results = [check(s, f) for s, f in pairs]   # no short-circuit: check all
    print("CHECK PASS" if all(results) else "CHECK FAIL")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())