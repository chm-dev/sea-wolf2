import sys
from pathlib import Path
from collections import Counter
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
import analyse_display as A
from analyse_display import reconstruct, load_scenario
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))
img, meta = A.decode_frame(regions, sc["row_table"], fs)
# row 22 (y 176..183) is the ripples row of the sub; print decoded colours vs capture colours
from collections import Counter
for ry in (176, 184, 168):
    c = Counter(); r = Counter()
    for y in range(ry, ry+8):
        for x in range(60, 160):
            c[img[y][x]] += 1
            r[ref.getpixel((x,y))] += 1
    print("y", ry, "decoded", c.most_common(4))
    print("        capture", r.most_common(4))
