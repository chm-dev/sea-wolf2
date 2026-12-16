import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import decode_frame, reconstruct, row_buffer, load_scenario, REG_SCHEDULE, INIT
from collections import Counter
from pathlib import Path
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
live = K.build_row_table(regions["disp"])
seq = K.row_lms_sequence(live)
img, meta = decode_frame(regions, sc["row_table"], fs)
for r in (10, 11):
    src = (r+1)%27
    lms = seq[src]
    buf, off = row_buffer(regions, lms)
    codes = list(buf[off:off+40])
    nz = [(i, f"{c:02X}") for i, c in enumerate(codes) if c]
    print("vis", r, "<- dl", src, "lms", hex(lms), "non-zero:", nz)
    c = Counter(img[r*8+y][x] for y in range(8) for x in range(320))
    print("  colours", c.most_common(6))
# register table for scanlines
from analyse_display import _reg_table
regs = _reg_table()
for y in (168, 172, 176, 180, 184):
    print(y, regs[y])
