import sys
from pathlib import Path
from collections import Counter
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct, decode_frame, load_scenario
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
sc = load_scenario("title_attract")
img, meta = decode_frame(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"]==1), None))
cap = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB")
for shift in (0, 32, -32):
    c = Counter()
    for y in range(158, 178):
        for x in range(60, 132):
            sx = x + shift
            if not (0 <= sx < 320): continue
            p = cap.getpixel((x+8, y))
            c[(img[y][sx], p)] += 1
    print("shift", shift, c.most_common(8))
# print decode rows 160..175 for x 96..159 and capture x 64..127
for y in range(160, 176):
    s = "".join({0x98:".", 0x2A:"G", 0x24:"B", 0x04:"g"}.get(img[y][x], "?") for x in range(96,160))
    t = "".join({(0,0,0):"K", (42,136,224):".", (210,163,58):"G", (101,61,0):"B", (62,60,63):"g"}.get(cap.getpixel((x+8,y)), "?") for x in range(64,128))
    print(y, s, "|", t)
