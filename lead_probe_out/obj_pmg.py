#!/usr/bin/env python3
"""Task B part 2: PMG shapes, COLPM values, position tables, and whether the
boat rows carry any mode-4 screen data.  Read-only."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from analyse_display import reconstruct  # noqa: E402

trace = ROOT / "tests/data/atari_trace_play_idle.json"
d, regions = reconstruct(trace, 1)

def rd(region, addr, n):
    base = {"os":0x04C0,"blk":0x3000,"disp":0x0500,"scr":0x2500,"dli":0x15AC,
            "colt":0x1F6A,"zp":0x004E,"pmgmem":0x3300}[region]
    off = addr - base
    b = regions[region]
    return b[off:off+n] if 0 <= off and off+n <= len(b) else None

print("=== COLT ($1F6A..$1F75) colour preset table ===")
colt = rd("colt", 0x1F6A, 12)
names = ["COLPM0","COLPM1","COLPM2","COLPM3","COLPF0","COLPF1","COLPF2",
         "??71","??72","COLBK_a","COLBK_b","COLBK_c"]
for i, v in enumerate(colt):
    print(f"  $1F{0x6A+i:02X} {names[i]:8} = 0x{v:02X}")

print()
print("=== BLK position tables ($3000 page) ===")
# missile X positions $302B-$3032, player X positions $303B-$303E
ms = rd("blk", 0x302B, 8)
ps = rd("blk", 0x303B, 8)
print("  $302B-$3032 (missile X?):", " ".join(f"{v:02X}" for v in ms) if ms else "n/a")
print("  $303B-$3042 (player X?):", " ".join(f"{v:02X}" for v in ps) if ps else "n/a")
# GTIA shadow $3095-$309C (VBI copy of $D000-$D007)
sh = rd("blk", 0x3095, 8)
print("  $3095-$309C (GTIA $D000-$D007 shadow):", " ".join(f"{v:02X}" for v in sh) if sh else "n/a")
# dump the whole $3000-$305F page to see the layout
page = rd("blk", 0x3000, 0x60)
print("  $3000-$305F:")
for row in range(0, 0x60, 16):
    seg = page[row:row+16]
    print(f"    $30{row:02X}: " + " ".join(f"{v:02X}" for v in seg))

print()
print("=== PMG shape memory ($3300-$37FF) — non-zero runs ===")
pm = regions["pmgmem"]
# find contiguous non-zero runs
runs = []
i = 0
while i < len(pm):
    if pm[i] != 0:
        j = i
        while j < len(pm) and pm[j] != 0:
            j += 1
        runs.append((i, j))
        i = j
    else:
        i += 1
for a, b in runs:
    addr = 0x3300 + a
    print(f"  $ {addr:04X}..${0x3300+b-1:04X}  ({b-a} bytes)")
    # show the bytes
    seg = pm[a:b]
    for r in range(0, len(seg), 16):
        chunk = seg[r:r+16]
        print(f"     +{r:03X}: " + " ".join(f"{v:02X}" for v in chunk))

print()
print("=== Screen data in the boat display rows (20-23) ===")
# mode-4 row = 8 scanlines x 40 bytes.  Use the live DL row LMS via build_row_table.
import atari_dlkit as K
live_rows = K.build_row_table(regions["disp"])
seq = K.row_lms_sequence(live_rows)
scr = regions["scr"]
for vis in range(27):
    src = (vis + 1) % 27
    kind = live_rows[src]["kind"]
    lms = seq[src]
    if kind != "mode4" or lms is None:
        continue
    if not (0x2500 <= lms < 0x2600):
        continue
    off = lms - 0x2500
    # 8 scanlines x 40 bytes
    rowbytes = scr[off:off+320]
    nonzero = sum(1 for v in rowbytes if v != 0)
    # count distinct byte values
    distinct = sorted(set(rowbytes))
    print(f"  vis row {vis:2} (dl {src:2}) LMS ${lms:04X}: nonzero={nonzero}/320 "
          f"distinct={len(distinct)} min=0x{min(rowbytes):02X} max=0x{max(rowbytes):02X}")