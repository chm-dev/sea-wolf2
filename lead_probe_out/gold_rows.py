from PIL import Image
from collections import Counter
cap = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
# gold (210,163,58) bbox / rows
gold = (210,163,58)
rows = Counter()
for y in range(224):
    n = sum(1 for x in range(336) if cap.getpixel((x,y)) == gold)
    if n: rows[y] = n
print("gold rows:", sorted(rows.items()))
# grey (62,60,63) and black rows in the top 160
for col in [(62,60,63),(0,0,0)]:
    rr = {}
    for y in range(224):
        xs = [x for x in range(336) if cap.getpixel((x,y)) == col]
        if xs: rr[y] = (xs[0], xs[-1], len(xs))
    print(col, "rows count", len(rr), "first 20:", sorted(rr.items())[:20])
