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
pair = Counter()
for r in range(20, 24):   # boat rows of the left sub
    for y in range(r*8, r*8+8):
        for x in range(40, 200):
            pair[(img[y][x], ref.getpixel((x,y)))] += 1
for (g, rgb), n in pair.most_common(12):
    print(f"decoded ${g:02X} -> capture {rgb}: {n}")
