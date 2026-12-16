from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_play_v2.png").convert("RGB")
teal = (0,124,141)
xs=[];ys=[]
for y in range(240):
    for x in range(256):
        if im.getpixel((x,y))==teal:
            xs.append(x); ys.append(y)
print("teal bbox x", min(xs), max(xs), "y", min(ys), max(ys), "count", len(xs))
# columns histogram
from collections import Counter
cols = Counter(x//8 for x in xs if 180 <= ys[xs.index(x)] if False)
cols = Counter(x//8 for x,y in zip(xs,ys) if y>=190)
print(sorted(cols.items()))
