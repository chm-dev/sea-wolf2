import sys
from pathlib import Path
from collections import Counter
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct, decode_frame, load_scenario, CMAP
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
sc = load_scenario("title_attract")
img, meta = decode_frame(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"]==1), None))
cap = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB")
# capture active x = cap x - 8 ; y same
sub = Counter()
for y in range(160, 176):
    for x in range(64, 128):
        p = cap.getpixel((x+8, y))
        sub[(img[y][x], p)] += 1
print("decode value -> capture colour in sub area:")
for k,v in sorted(sub.items(), key=lambda kv:-kv[1]): print(k, v)
# where are the 0x2A decode pixels? print bit pattern rows
for y in range(160, 176):
    s = ""
    for x in range(64, 128):
        v = img[y][x]
        s += {0x98:".", 0x2A:"G", 0x24:"B", 0x04:"g"}.get(v, "?")
    t = ""
    for x in range(64, 128):
        p = cap.getpixel((x+8, y))
        t += {(0,0,0):"K", (0,4,4):"", (42,136,224):".", (210,163,58):"G", (101,61,0):"B", (62,60,63):"g"}.get(p, "?")
    print(y, s, "|", t)
