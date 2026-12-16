import sys, json
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
# 1) the 400-frame trace: DL LMS per hscrol row + $3008 counters
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
print("trace title frames:", d["meta"].get("frames"), len(d["frames"]) if isinstance(d["frames"], list) else "?")
# reconstruct region states without decode to see per-frame changes
regions_list = K.trace_regions(ROOT/"tests"/"data"/"atari_trace_title_attract.json")[1]
print("n states", len(regions_list))
prev = None
moves = {}
for fi, regs in enumerate(regions_list):
    live = K.build_row_table(regs["disp"]); seq = K.row_lms_sequence(live)
    lms = [seq[r] for r in (8,10,12,14,16,18,22,24)]  # src rows for the 8 hscrol pairs
    h = [regs["blk"][8+i] for i in range(9)]
    key = (tuple(lms), tuple(h))
    if prev is not None and key != prev:
        dl = [(i, a, b) for i,(a,b) in enumerate(zip(prev, key)) if a != b]
        moves.setdefault(fi, []).append(dl)
    prev = key
print("trace: frames with change:", len(moves), "first few:", list(moves.items())[:5])
# summary of distinct values per pair
for pair, r in enumerate((7,9,11,13,15,17,21,23)):
    src = r+1
    vals = []
    for regs in regions_list:
        live = K.build_row_table(regs["disp"]); seq = K.row_lms_sequence(live)
        vals.append((seq[src], regs["blk"][8+pair]))
    print("pair rows", r, "lms values", sorted(set(v[0] for v in vals))[:8], "counters", sorted(set(v[1] for v in vals)), "first", vals[:5])
