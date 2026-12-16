import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
regions_list = K.trace_regions(ROOT/"tests"/"data"/"atari_trace_attract_timeout.json")[1]
print("states", len(regions_list))
PAIR_CTR = [0,1,2,3,4,5,7,8]
ROWS = [7,9,11,13,15,17,21,23]
prev=None
changes={i:0 for i in range(8)}
ranges={i:[10**9,-1] for i in range(8)}
for fi, regs in enumerate(regions_list):
    live = K.build_row_table(regs["disp"]); seq = K.row_lms_sequence(live)
    lms = [seq[r+1] for r in ROWS]
    ctr = [regs["blk"][8+ci] for ci in PAIR_CTR]
    for i in range(8):
        ranges[i][0]=min(ranges[i][0], lms[i] if lms[i] is not None else 10**9); ranges[i][1]=max(ranges[i][1], lms[i] if lms[i] is not None else -1)
        if prev is not None and (lms[i],ctr[i]) != prev[i]:
            changes[i]+=1
    prev = [(lms[i],ctr[i]) for i in range(8)]
print("change counts", changes)
print("ranges", ranges)
# show first frame where each pair moves and its pattern
prev=None
firstmove={}
for fi, regs in enumerate(regions_list):
    live = K.build_row_table(regs["disp"]); seq = K.row_lms_sequence(live)
    lms = [seq[r+1] for r in ROWS]; ctr = [regs["blk"][8+ci] for ci in PAIR_CTR]
    if prev is not None:
        for i in range(8):
            if (lms[i],ctr[i])!=prev[i] and i not in firstmove:
                firstmove[i]=(fi, prev[i], (lms[i],ctr[i]))
    prev=[(lms[i],ctr[i]) for i in range(8)]
print("first moves", firstmove)
