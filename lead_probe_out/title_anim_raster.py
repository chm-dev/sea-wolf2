import json
from pathlib import Path
d = json.loads(Path("tests/data/atari_raster_title.json").read_text())
tr = d["trace"]
print("frames", len(tr), "keys", list(tr[0].keys()))
ROWS = [7,9,11,13,15,17,21,23]
# lms has 16 entries: pairs (7,8),(9,10),(11,12),(13,14),(15,16),(17,18),(21,22),(23,24) -> use even idx? entry order unknown
# print first 3 frames fully
for f in tr[:3]:
    print(f["f"], "hscrol", f["hscrol"], "lms", f["lms"], "colors", f["colors"], "tables", f["tables"], "mode", f["mode"], "last_player", f["last_player"])
# distinct values per lms entry and hscrol entry
import collections
nl = len(tr[0]["lms"]); nh = len(tr[0]["hscrol"])
for i in range(nl):
    vals = [f["lms"][i] for f in tr]
    print("lms", i, "distinct", len(set(vals)), "min", min(vals), "max", max(vals), "first5", vals[:5])
for i in range(nh):
    vals = [f["hscrol"][i] for f in tr]
    print("hscrol", i, "distinct", len(set(vals)), "vals", sorted(set(vals)), "first8", vals[:8])
