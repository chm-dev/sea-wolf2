#!/usr/bin/env python3
"""Explore the live Altirra bridge state (read-only): GTIA register map,
current register values, and the analysis palette RGB for the colour values
of interest. Cross-checks the palette against the known measured anchors."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from atari_profile_stage0 import AltirraBridge, find_token

# Known measured anchors from docs/atari_palette_fit.md (screenshot-measured)
ANCHORS = {0x36: (0xAD, 0x52, 0x16), 0x38: (0xC8, 0x6D, 0x39),
           0x3A: (0xF0, 0x93, 0x65), 0x3C: (0xFF, 0xB6, 0x8C),
           0x94: (0x00, 0x48, 0x9D), 0x96: (0x00, 0x6E, 0xC5),
           0x98: (0x2A, 0x88, 0xE0), 0x00: (0x00, 0x0E, 0x4D),
           0x0C: (0x00, 0x5F, 0x00)}
WANT = [0x04, 0x24, 0x2A, 0x9A, 0x9C, 0x9E, 0xA0, 0xA2, 0xA4,
        0x00, 0x0C, 0x0E, 0x36, 0x38, 0x3A, 0x3C, 0x94, 0x96, 0x98]

with AltirraBridge.from_token_file(find_token()) as a:
    print("ping:", a.ping())
    cfg = a.config()
    print("config video:", {k: v for k, v in cfg.items() if 'video' in str(k).lower() or 'pal' in str(k).lower() or 'ntsc' in str(k).lower()} if isinstance(cfg, dict) else cfg)
    g = a.gtia()
    print("\n=== GTIA state ===")
    if isinstance(g, dict):
        for k, v in g.items():
            print(f"  {k}: {v}")
    ant = a.antic()
    print("\n=== ANTIC state (subset) ===")
    if isinstance(ant, dict):
        for k, v in ant.items():
            if not isinstance(v, (dict, list)):
                print(f"  {k}: {v}")
    pal = a.palette()
    print("\n=== analysis palette RGB (palette[i*3:i*3+3]) ===")
    for v in WANT:
        r, gg, b = pal[v * 3], pal[v * 3 + 1], pal[v * 3 + 2]
        # bit0-ignored twin
        r2, gg2, b2 = pal[(v & 0xFE) * 3], pal[(v & 0xFE) * 3 + 1], pal[(v & 0xFE) * 3 + 2]
        tag = ""
        if v in ANCHORS:
            exp = ANCHORS[v]
            tag = f"  anchor=#{exp[0]:02X}{exp[1]:02X}{exp[2]:02X} match={ (r,gg,b)==exp }"
        print(f"  ${v:02X}: #{r:02X}{gg:02X}{b:02X}  (twin ${v & 0xFE:02X}: #{r2:02X}{gg2:02X}{b2:02X}){tag}")
    a.close()