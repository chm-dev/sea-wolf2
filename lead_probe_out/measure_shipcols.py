from PIL import Image
from collections import Counter
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\baseline_check.png").convert("RGB")
for r in range(19, 24):
    c = Counter()
    for y in range(8+r*8, 8+r*8+8):
        for x in range(0,256):
            p = im.getpixel((x,y))
            if p != (21,95,217): c[p] += 1
    print("vis", r, c.most_common(8))
# also the gold ship region x 180-256
print("---gold x180+")
for r in range(23, 27):
    c = Counter()
    for y in range(8+r*8, 8+r*8+8):
        for x in range(180,256):
            p = im.getpixel((x,y))
            if p != (21,95,217): c[p] += 1
    print("vis", r, c.most_common(6))
