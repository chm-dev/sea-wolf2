import sys
from pathlib import Path
from collections import Counter
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct, decode_frame, load_scenario, CMAP
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
sc = load_scenario("title_attract")
img, meta = decode_frame(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"]==1), None))
for y in range(160, 176):
    s = "".join({0x98:".", 0x2A:"G", 0x24:"B", 0x04:"g", 0x00:"K"}.get(img[y][x], "?") for x in range(96,160))
    print(y, s, dict(Counter(img[y][96:160])))
