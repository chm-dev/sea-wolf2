from PIL import Image
from collections import Counter
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\recon\atari_title_attract.png").convert("RGB")
# active area x 8..327, rows 20-23 -> y 160..191
c = Counter()
for y in range(160, 192):
    for x in range(8, 168):   # left half (sub)
        c[im.getpixel((x,y))] += 1
print("sub region colours:")
for col, n in c.most_common(8): print("  ", col, n)
