#!/usr/bin/env python3
"""Structural guard for the corrected Atari display decode.

The percentage reported by compare_display.py is useful as a regression metric,
but a flat-colour frame can score deceptively well.  This check verifies the
two structures that were missing/broken when mode 4 treated screen codes as
raw colour indices:

* the hill band (visible rows 3-5) contains both sky and hill colours; and
* text-sized dark runs exist in the title's mode-2 text rows (visible
  12-17) and in the bottom HUD rows (visible 24-25).

Row shift: the decode shows DL row r+1 on visible row r, so these visible
indices are one less than the display-list row numbers quoted in the spec.

Usage: python tools/check_decode_structure.py [scenario:frame ...]
(no args checks title_attract:f1 and play_idle:f0).
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from analyse_display import decode_frame, load_scenario, reconstruct  # noqa: E402

SKY = {0x38, 0x3A, 0x3C}
HILLS = {0xC4}  # measured live RGB #005F00; $0C/$0E are cloud grey / white (probe)
_DEFAULTS = [("title_attract", 1), ("play_idle", 0)]


def row_values(img, row: int) -> Counter:
    return Counter(img[row * 8 + ly][x]
                   for ly in range(8) for x in range(320))


def check(scenario: str, frame: int) -> bool:
    trace = ROOT / "tests" / "data" / f"atari_trace_{scenario}.json"
    if not trace.exists():
        print(f"FAIL {scenario} f{frame}: missing {trace}")
        return False
    _d, regions = reconstruct(trace, frame)
    sc = load_scenario(scenario)
    row_table = sc["row_table"] if sc else None
    state = None
    if sc:
        state = next((f for f in sc["frames"] if f["f"] == frame), None)
    img, _meta = decode_frame(regions, row_table, state)

    hill = Counter()
    for row in range(3, 6):
        hill.update(row_values(img, row))
    sky_n = sum(hill[v] for v in SKY)
    hill_n = sum(hill[v] for v in HILLS)
    mid_text = sum(img[row * 8 + ly][x] == 0x04
                   for row in range(12, 18) for ly in range(8) for x in range(320))
    # Row shift: visible row r shows DL row r+1, so the HUD (DL rows 25-26)
    # lands on visible rows 24-25.
    hud_text = sum(img[row * 8 + ly][x] == 0x00
                   for row in range(24, 26) for ly in range(8) for x in range(320))

    ok = sky_n >= 500 and hill_n >= 500 and mid_text >= 250 and hud_text >= 50
    print(("PASS" if ok else "FAIL") +
          f" {scenario} f{frame}: hill band sky={sky_n} green={hill_n}; "
          f"text dark mid={mid_text} HUD={hud_text}")
    return ok


def main() -> int:
    pairs = []
    for arg in sys.argv[1:]:
        scenario, _, frame = arg.partition(":")
        pairs.append((scenario, int(frame)))
    if not pairs:
        pairs = list(_DEFAULTS)
    results = [check(s, f) for s, f in pairs]
    print("STRUCTURE PASS" if all(results) else "STRUCTURE FAIL")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())