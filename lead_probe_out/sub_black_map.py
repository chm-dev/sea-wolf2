import sys
from pathlib import Path
from collections import Counter
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import analyse_display as A
from analyse_display import reconstruct, load_scenario
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))
img, _ = A.decode_frame(regions, sc["row_table"], fs)
# what GTIA value does CMAP map to black?
black = [k for k,v in A.CMAP.items() if v == (0,0,0)]
print("CMAP values -> black:", black)
# what values appear in the capture black pixels region, decoded as what?
c = Counter()
for r in range(20, 24):
    for y in range(r*8, r*8+8):
        for x in range(320):
            if ref.getpixel((x,y)) == (0,0,0):
                c[img[y][x]] += 1
print("decoded values at capture-black px:", c.most_common())
