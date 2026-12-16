from PIL import Image
from collections import Counter
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\baseline_check.png").convert("RGB")
c = Counter()
for r in range(11, 18):
    for y in range(8+r*8, 8+r*8+8):
        for x in range(0, 256):
            c[im.getpixel((x, y))] += 1
for col, n in c.most_common(10):
    print(col, n)
