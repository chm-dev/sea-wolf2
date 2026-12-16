from PIL import Image
from collections import Counter
im = Image.open(r"lead_probe_out/live_pmg_on.png").convert("RGB")
prev=None
for y in range(216):
    c = Counter(im.crop((8,y,328,y+1)).getdata()).most_common(1)[0][0]
    if c != prev:
        print(y, c); prev = c
