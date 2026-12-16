from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_title_v4.png").convert("RGB")
for r in (24, 25):
    y0 = 8 + r*8
    cols = []
    for c in range(32):
        n = 0
        for y in range(y0, y0+8):
            for x in range(c*8, c*8+8):
                if im.getpixel((x,y)) in ((0,0,0),(234,158,34),(51,53,0),(0,124,141)): n += 1
        if n: cols.append(c)
    print("title v4 row", r, "cols", cols)
# count dark vs teal vs gold in the HUD region
from collections import Counter
c = Counter()
for y in range(192+8, 224):
    for x in range(256): c[im.getpixel((x,y))]+=1
print(c.most_common(6))
