from PIL import Image
from collections import Counter
cap = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
for x0 in (0, 4, 8, 12):
    c = Counter(cap.crop((x0, 90, x0+8, 240)).getdata())
    print("active x", x0, c.most_common(8))
# locate BK band transitions in capture y by sampling x=200
prev=None
for y in range(224):
    p = cap.getpixel((320, y))
    if p != prev:
        print(y, p); prev = p
