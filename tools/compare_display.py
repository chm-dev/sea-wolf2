#!/usr/bin/env python3
"""Stage 3: compare a decoded golden frame against an Atari reference capture.

Decodes tests/data/atari_trace_<scenario>.json frame N with the display model
(tools/analyse_display.py) and compares it with a 336x224 Altirra capture
(shots/recon/*.png, shots/stage0/*.png) cropped to the active 320x216 area
(the same crop tools/make_08_preview.py uses: capture row = screen line - 8,
top 8 lines filled with the sampled top-border colour).

usage: python tools/compare_display.py <scenario> <frame> <reference.png> [--out PNG]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from analyse_display import CMAP, decode_frame, load_scenario, reconstruct  # noqa: E402
from PIL import Image  # noqa: E402


def active_crop(im: Image.Image) -> Image.Image:
    assert im.size == (336, 224), im.size
    # Verified 2026-12-16 against the live Altirra capture (cross-correlation
    # shift 0): the 336x224 frame carries the 320x216 playfield at rows 0..215
    # (x 8..327); the extra 8 rows are at the bottom, not the top.  The old
    # crop shifted everything down 8 lines and capped the match rate.
    px = im.load()
    out = Image.new("RGB", (320, 216))
    out.paste(im.crop((8, 0, 328, 216)), (0, 0))
    _ = px  # keep load() for parity
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("frame", type=int)
    ap.add_argument("reference")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    trace = ROOT / "tests" / "data" / f"atari_trace_{args.scenario}.json"
    d, regions = reconstruct(trace, args.frame)
    sc = load_scenario(args.scenario)
    row_table = sc["row_table"] if sc else None
    frame_state = None
    if sc:
        for fr in sc["frames"]:
            if fr["f"] == args.frame:
                frame_state = fr
                break
    img, meta = decode_frame(regions, row_table, frame_state)

    ref = active_crop(Image.open(args.reference).convert("RGB"))
    rpx = ref.load()

    same = diff = 0
    diff_rows = {}
    for y in range(216):
        for x in range(320):
            rgb = CMAP.get(img[y][x], (255, 0, 255))
            if rgb == rpx[x, y]:
                same += 1
            else:
                diff += 1
                diff_rows.setdefault(y // 8, 0)
                diff_rows[y // 8] += 1
    total = same + diff
    print(f"scenario={args.scenario} frame={args.frame} ref={Path(args.reference).name}")
    print(f"pixels matching: {same}/{total} = {100.0 * same / total:.2f}%")
    if diff_rows:
        worst = sorted(diff_rows.items(), key=lambda kv: -kv[1])[:8]
        print("rows with most differences (display row: changed px):",
              ", ".join(f"{r}:{n}" for r, n in worst))

    if args.out:
        sheet = Image.new("RGB", (320 * 2 + 8, 216), (32, 32, 32))
        dec = Image.new("RGB", (320, 216))
        dpx = dec.load()
        for y in range(216):
            for x in range(320):
                dpx[x, y] = CMAP.get(img[y][x], (255, 0, 255))
        sheet.paste(dec, (0, 0))
        sheet.paste(ref, (328, 0))
        sheet.save(args.out)
        print("wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())