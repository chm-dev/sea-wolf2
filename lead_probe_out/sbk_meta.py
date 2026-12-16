import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import analyse_display as A
from analyse_display import reconstruct, load_scenario
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
img, meta = A.decode_frame(regions, sc["row_table"], fs)
print("row_table hscrol_idx:")
for r in range(27):
    hi = sc["row_table"][r].get("hscrol_idx")
    if hi is not None:
        print(f"  dl row {r}: hscrol_idx={hi}")
print("\ndecode meta rows 18-25:")
for m in meta:
    if 18 <= m["row"] <= 25:
        lms = m['lms']
        print(f"  vis row {m['row']:2d} kind={m['kind']:5s} lms={('$%04X'%lms) if lms else '-':7s} hidx={m['hscrol_idx']} cnt={m['counter']}")
print("\nfs x:", fs["x"])
print("fs c:", fs["c"])