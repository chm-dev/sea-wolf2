from PIL import Image
from collections import Counter
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_play_v2.png").convert("RGB")
# columns of the teal blocks at y 200..216
for r in (24, 25):
    y0 = 8 + r*8
    cols = []
    for c in range(32):
        n = 0
        for y in range(y0, y0+8):
            for x in range(c*8, c*8+8):
                if im.getpixel((x,y)) == (0,124,141): n += 1
        if n: cols.append(c)
    print("row", r, "teal cols:", cols)
# grey pixels
gx=[];gy=[]
for y in range(240):
    for x in range(256):
        if im.getpixel((x,y)) == (102,102,102):
            gx.append(x); gy.append(y)
print("grey bbox", (min(gx),max(gx),min(gy),max(gy)) if gx else None, len(gx))
