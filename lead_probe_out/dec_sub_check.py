import sys
from pathlib import Path
from collections import Counter
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct, decode_frame, load_scenario, CMAP
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
row_table = sc["row_table"]
fs = next((f for f in sc["frames"] if f["f"] == 1), None)
print("frame_state", None if fs is None else fs.get("f"))
img, meta = decode_frame(regions, row_table, fs)
print("rows 18-21 meta:", [(m["row"], m["kind"], m["colours"]) for m in meta[17:23]])
for y in range(152, 176):
    vals = Counter(img[y])
    print(y, dict(vals))
