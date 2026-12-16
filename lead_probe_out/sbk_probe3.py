import sys, json
from pathlib import Path
from collections import Counter
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
import analyse_display as A
from analyse_display import reconstruct, load_scenario
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)

# colt region $1F6A len 12: COLPM0-3, COLPF0-3, COLBK
colt = regions["colt"]
names = ["COLPM0","COLPM1","COLPM2","COLPM3","COLPF0","COLPF1","COLPF2","COLPF3","COLBK","?","?","?"]
print("=== colt $1F6A ===")
for i,n in enumerate(names):
    if i < len(colt):
        print(f"  ${0x1F6A+i:04X} {n}: ${colt[i]:02X}")

# blk region $3000 len 179. HPOSP shadow $303B-$303E = offsets 0x3B..0x3E
blk = regions["blk"]
print("\n=== blk HPOSP shadow $303B-$303E ===")
for off in range(0x3B, 0x3F):
    print(f"  $30{off:02X}: ${blk[off]:02X}")
# also VCOUNT shadow, NMIST, etc around $3000-$3010
print("blk[0:16]:", ' '.join(f'{b:02X}' for b in blk[0:16]))

# pmgmem $3300 len 1280. Check if any non-zero
pmg = regions["pmgmem"]
nz = [(i,b) for i,b in enumerate(pmg) if b]
print(f"\n=== pmgmem $3300: {len(nz)} non-zero bytes ===")
# PMG memory layout: each player/missile is 8 bytes per scanline? Actually PMG is
# stored as 2 bits per pixel, 8 scanlines per player. Let's just show first non-zero runs.
if nz:
    print("first 40 non-zero:", [(hex(i),hex(b)) for i,b in nz[:40]])

# Check the dli region $15AC len 12 (DLI vectors?)
dli = regions["dli"]
print("\n=== dli $15AC ===", ' '.join(f'{b:02X}' for b in dli))