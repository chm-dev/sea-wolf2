#!/usr/bin/env python3
"""Task B: how does the Atari draw the missing objects (boats/sub/clouds/sun)?

Gathers evidence from (a) the play_idle trace structure, (b) the live capture
lead_probe_out/screen_play.png, (c) the RAM dump ram_play.bin.  Read-only.
"""
import json
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from analyse_display import CMAP  # noqa: E402

# reverse map RGB -> GTIA (even value; odd aliases to it)
INV = {}
for v, rgb in CMAP.items():
    INV.setdefault(rgb, v)

print("=" * 70)
print("1) TRACE STRUCTURE (atari_trace_play_idle.json)")
print("=" * 70)
tr = json.loads((ROOT / "tests/data/atari_trace_play_idle.json").read_text())
meta = tr["meta"]
print("format.regions:", meta["format"].get("regions"))
for k, v in meta.items():
    if k == "format":
        continue
    print(f"meta[{k}] = {str(v)[:300]}")
f0 = tr["frames"][0]
print("frame0 keys:", list(f0.keys()))
if "full" in f0:
    print("full region sizes:", {r: len(f0["full"][r]) for r in f0["full"]})
# any hardware-register-ish keys anywhere in frame 0?
for k in f0:
    if k != "full":
        print(f"frame0[{k}] = {str(f0[k])[:300]}")

print()
print("=" * 70)
print("2) LIVE CAPTURE COLOURS (screen_play.png, active 320x216)")
print("=" * 70)
im = Image.open(ROOT / "lead_probe_out/screen_play.png").convert("RGB")
print("capture size:", im.size)
px = im.crop((8, 0, 328, 216)).load()
hist = Counter()
for y in range(216):
    for x in range(320):
        hist[px[x, y]] += 1
print(f"{'RGB':>16} {'count':>7}  gtia  name")
for rgb, n in hist.most_common(40):
    g = INV.get(rgb)
    print(f"{str(rgb):>16} {n:>7}  {('0x%02X' % g) if g is not None else '  -- '}")

print()
print("=" * 70)
print("3) OBJECT COLOUR ROWS (where each non-sea/non-text colour appears)")
print("=" * 70)
# sea = 0x94/0x96/0x98 ; text = 0x90 ; treat those as background
SEA = {0x94, 0x96, 0x98}
TEXT = {0x90}
# group pixels by gtia value, report row span + count
by_gtia = {}
for y in range(216):
    for x in range(320):
        g = INV.get(px[x, y])
        if g is None:
            continue
        by_gtia.setdefault(g, []).append((x, y))
for g in sorted(by_gtia):
    pts = by_gtia[g]
    ys = sorted(set(y for _, y in pts))
    xs = sorted(set(x for x, _ in pts))
    tag = "SEA" if g in SEA else ("TEXT" if g in TEXT else "OBJ?")
    print(f"gtia 0x{g:02X} {tag:5} n={len(pts):6} rows {ys[0]:3}..{ys[-1]:3} "
          f"cols {xs[0]:3}..{xs[-1]:3}")