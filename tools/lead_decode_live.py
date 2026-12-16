#!/usr/bin/env python3
"""Lead: decode the live Atari RAM dumps from tools/lead_play_probe.py into a
320x216 image using the *register* model (not M4PAL/CMAP calibration), and
compare it pixel-by-pixel with the live Altirra screenshot (cropped x8..328).

usage: python tools/lead_decode_live.py <outdir> [title|play]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import json
from PIL import Image


def gtia_rgb_table():
    d = json.loads((ROOT / "tests" / "data" / "atari_raster_events.json").read_text())
    return d


def main() -> int:
    outdir = Path(sys.argv[1])
    which = sys.argv[2] if len(sys.argv) > 2 else "play"
    ram = (outdir / f"ram_{which}.bin").read_bytes()
    shot = Image.open(outdir / f"screen_{which}.png").convert("RGB")
    print("shot size", shot.size)
    print("DL @0500:", ram[0x0500:0x0560].hex())
    print("1F6A:", ram[0x1F6A:0x1F76].hex(), "15B2:", ram[0x15B2:0x15B8].hex(),
          "3008:", ram[0x3008:0x3011].hex())
    print("302F:", ram[0x302F:0x3033].hex(), "303B:", ram[0x303B:0x303F].hex(),
          "302B:", ram[0x302B:0x3033].hex())
    print("04C6..:", ram[0x04C6:0x04CF].hex())
    # crop: try both (8,0) and (8,8)
    for dy in (0, 8):
        c = shot.crop((8, dy, 328, dy + 216))
        c.save(outdir / f"crop_{which}_{dy}.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
