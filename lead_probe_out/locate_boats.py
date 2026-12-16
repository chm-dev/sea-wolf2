from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\baseline_check.png").convert("RGB")
W,H = im.size
# gold colour (234,158,34); dark ink (51,53,0); black (0,0,0)
for name, col in (("gold",(234,158,34)),("dark",(51,53,0)),("black",(0,0,0))):
    xs=[];ys=[]
    for y in range(150,H):
        for x in range(W):
            if im.getpixel((x,y))==col:
                xs.append(x);ys.append(y)
    if xs: print(name, "x", min(xs), max(xs), "y", min(ys), max(ys), "n", len(xs))
