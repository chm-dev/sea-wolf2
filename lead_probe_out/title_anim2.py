import sys, json
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
regions_list = K.trace_regions(ROOT/"tests"/"data"/"atari_trace_title_attract.json")[1]
PAIR_CTR = [0,1,2,3,4,5,7,8]   # visible rows 7,9,11,13,15,17,21,23 -> counter $3008+idx
ROWS = [7,9,11,13,15,17,21,23]
series = []
for regs in regions_list:
    live = K.build_row_table(regs["disp"]); seq = K.row_lms_sequence(live)
    lms = [seq[r+1] for r in ROWS]
    ctr = [regs["blk"][8+ci] for ci in PAIR_CTR]
    series.append((lms, ctr))
print("distinct lms per pair:", [sorted(set(s[0][i] for s in series)) for i in range(8)])
print("distinct ctr per pair:", [sorted(set(s[1][i] for s in series)) for i in range(8)])
# per frame for frames 0..40
for fi in range(0, 44):
    lms, ctr = series[fi]
    print(f"{fi:3d} L", " ".join(f"{v & 0xFFFF:5d}" for v in lms), " C", "".join(str(c) for c in ctr))
# full-period summary for row 7 LMS and counter: count transitions
for i in range(8):
    vals = [s[0][i] for s in series]
    ch = [fi for fi in range(1,len(vals)) if vals[fi]!=vals[fi-1]]
    print("pair", i, "row", ROWS[i], "LMS changes at frames:", ch[:20], "n", len(ch), "min", min(vals), "max", max(vals))
