from PIL import Image
from collections import Counter
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\baseline_check.png").convert("RGB")
# rows 18..23 (t=8+r*8); find non-background colours per row band
for r in range(17, 24):
    c = Counter()
    for y in range(8+r*8, 8+r*8+8):
        for x in range(0, 256):
            c[im.getpixel((x,y))] += 1
    print("vis", r, c.most_common(5))
