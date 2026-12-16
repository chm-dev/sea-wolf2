#!/usr/bin/env python3
"""Search the Altirra analysis palette: map each observed object colour (from
the live capture) to the GTIA value(s) that produce it, and dump the full
palette for reference."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from atari_profile_stage0 import AltirraBridge, find_token

# Observed object colours in the live play capture (lead-verified, task brief)
OBSERVED = {
    "sub black":   (0x00, 0x00, 0x00),
    "sub grey":    (0x3E, 0x3C, 0x3F),
    "sub brown":   (0x65, 0x3D, 0x00),
    "ship gold":   (0xD2, 0xA3, 0x3A),
    "ship white":  (0xF3, 0xEB, 0xF8),
    "clouds":      (0xCD, 0xC6, 0xD2),
    "sun":         (0xFF, 0xEA, 0x8F),
    "sea 94":      (0x00, 0x48, 0x9D),
    "sea 96":      (0x00, 0x6E, 0xC5),
    "sea 98":      (0x2A, 0x88, 0xE0),
    "text 000E4D": (0x00, 0x0E, 0x4D),
    "green 005F00":(0x00, 0x5F, 0x00),
}

with AltirraBridge.from_token_file(find_token()) as a:
    pal = a.palette()
    # Build RGB -> list of GTIA values (bit0-ignored: only even values distinct)
    rgb_to_vals = {}
    for v in range(256):
        rgb = (pal[v * 3], pal[v * 3 + 1], pal[v * 3 + 2])
        rgb_to_vals.setdefault(rgb, []).append(v)
    print("=== observed object colour -> GTIA value(s) ===")
    for name, rgb in OBSERVED.items():
        vals = rgb_to_vals.get(rgb, [])
        # collapse bit0 twins
        evens = sorted({v & 0xFE for v in vals})
        print(f"  {name:14s} #{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X} -> "
              + (", ".join(f"${v:02X}" for v in evens) if evens else "NOT IN PALETTE"))
    print("\n=== full palette (even values only, $00-$FF step 2) ===")
    for v in range(0, 256, 2):
        r, g, b = pal[v * 3], pal[v * 3 + 1], pal[v * 3 + 2]
        print(f"  ${v:02X}: #{r:02X}{g:02X}{b:02X}")
    a.close()