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
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB")
refc = ref.crop((8, 0, 328, 216))

def score(img):
    # compare decoded img (GTIA values -> CMAP RGB) with the capture, over rows 18-24 (sub rows)
    bad = 0; tot = 0
    for y in range(18*8, 25*8):
        for x in range(0, 320, 2):
            g = img[y][x]
            rgb = A.CMAP.get(g, (255,0,255))
            r = refc.getpixel((x, y))
            tot += 1
            if rgb != r: bad += 1
    return bad, tot

img0, _ = A.decode_frame(regions, sc["row_table"], fs)
print("current decode rows 18-24 mismatch:", score(img0))
for start in (160, 164, 168, 172, 176, 180, 184, 188):
    A.REG_SCHEDULE.append((start, "PF1", 0x00))
    img, _ = A.decode_frame(regions, sc["row_table"], fs)
    print("PF1=0 from line", start, "mismatch:", score(img))
    A.REG_SCHEDULE.pop()
