import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import decode_frame, reconstruct, row_buffer, load_scenario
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
for r in range(19, 24):
    src = (r+1)%27
    lms = seq[src]
    buf, off = row_buffer(regions, lms) if lms else (None, 0)
    codes = list(buf[off:off+40]) if buf else []
    print("vis", r, "<- dl", src, live[src]["kind"], "lms", hex(lms) if lms else None)
    print("  codes", " ".join(f"{c:02X}" for c in codes))
    c = Counter(img[r*8+y][x] for y in range(8) for x in range(320))
    print("  colours", c.most_common(5))
