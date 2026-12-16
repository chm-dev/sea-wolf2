import sys
from pathlib import Path
from collections import Counter
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct, load_scenario
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
sc = load_scenario("title_attract"); fs = next(f for f in sc["frames"] if f["f"]==1)
live = K.build_row_table(regions["disp"]); seq = K.row_lms_sequence(live)
lms = list(seq)
hi = [r for r in range(27) if sc["row_table"][r].get("hscrol_idx") is not None]
for i,r in enumerate(hi): lms[r] = fs["x"][i]
# visible row 20..23 => src = 21..24
for vr in (20,21,22,23):
    src = (vr+1)%27
    l = lms[src]
    lr = live[src]
    buf = regions["disp"] if 0x500 <= l < 0x600 else regions["scr"]
    off = (l - 0x500) if 0x500 <= l < 0x600 else (l - 0x2500)
    print(f"vis {vr} src {src} kind {lr['kind']} lms ${l:04X} codes:", " ".join(f"{b:02X}" for b in buf[off:off+40]))
    inv = [i for i,b in enumerate(buf[off:off+40]) if b & 0x80]
    print("   cols with bit7 set:", inv)
