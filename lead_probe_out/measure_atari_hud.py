from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\recon\atari_title_attract.png").convert("RGB")
# active area x 8..327 (320 px), rows 24/25 = y 192..208
crop = im.crop((8, 192, 328, 208))
W,H = crop.size
print("size", W, H)
# dominant colours per row
from collections import Counter
for y in range(0, 16, 8):
    c = Counter(crop.getpixel((x,y)) for x in range(W))
    print(y, c.most_common(4))
dark = (0,14,77)
for r in range(2):
    cols=[]
    for c in range(40):
        n=0
        for y in range(r*8, r*8+8):
            for x in range(c*8, c*8+8):
                if crop.getpixel((x,y))==dark: n+=1
        if n: cols.append(c)
    print("row", 24+r, "dark ink cols:", cols)
