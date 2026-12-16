import sys
from pathlib import Path
from collections import Counter, defaultdict
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
import analyse_display as A
from analyse_display import reconstruct, load_scenario, _reg_table, row_buffer
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))
live = K.build_row_table(regions["disp"]); seq = K.row_lms_sequence(live)
regs = _reg_table()

# 1) find capture-black pixel x-range on rows 20-23
print("=== capture black pixels rows 20-23 ===")
for r in range(20,24):
    xs = [x for x in range(320) for y in range(r*8,r*8+8) if ref.getpixel((x,y))==(0,0,0)]
    if xs:
        print(f"row {r}: x {min(xs)}..{max(xs)} count={len(xs)}")

# 2) screen codes on boat rows
print("\n=== screen codes rows 20-23 (line0) ===")
for r in range(20,24):
    src=(r+1)%27; lms=seq[src]; buf,off = row_buffer(regions,lms)
    line0=list(buf[off:off+40])
    print(f"row {r} src={src} lms=${lms:04X} codes:", ' '.join(f'{c:02X}' for c in line0))

# 3) per-pixel: color index (pre-inverse), inverse flag, capture colour
print("\n=== mapping (ci,inv) -> capture colours, rows 20-23 ===")
m = defaultdict(Counter)
for r in range(20,24):
    src=(r+1)%27; lms=seq[src]; buf,off = row_buffer(regions,lms)
    line0=list(buf[off:off+40])
    for y in range(r*8,r*8+8):
        ly = y - r*8
        for x in range(320):
            ci, inv = K.mode4_pixel(line0, x, 0, ly)
            m[(ci,inv)][ref.getpixel((x,y))]+=1
for k in sorted(m):
    print(k, m[k].most_common(6))