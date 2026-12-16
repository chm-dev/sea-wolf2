from PIL import Image
from collections import Counter
cap = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
dec = Image.open(r"lead_probe_out/decode_title.png").convert("RGB")
for y0 in range(0,9):
    for x0 in range(0,17):
        same = 0; tot = 0
        for y in range(0,216,8):
            for x in range(0,320,8):
                a = dec.getpixel((x,y)); b = cap.getpixel((x+x0,y+y0))
                tot += 1
                if a == b: same += 1
        if same > tot*0.9:
            print("offset", x0, y0, same, "/", tot)
for (dx,dy) in [(8,4),(8,8),(8,0)]:
    cm = Counter()
    for y in range(0,216):
        for x in range(0,320):
            a = dec.getpixel((x,y)); b = cap.getpixel((x+dx,y+dy))
            if a != b: cm[(a,b)] += 1
    print((dx,dy), "diffs", sum(cm.values()), cm.most_common(8))
