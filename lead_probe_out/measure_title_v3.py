from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_title_v3.png").convert("RGB")
for r in (24, 25):
    y0 = 8 + r*8
    cols = []
    for c in range(32):
        n = 0
        for y in range(y0, y0+8):
            for x in range(c*8, c*8+8):
                if im.getpixel((x,y)) in ((0,0,0), (234,158,34), (51,53,0)): n += 1
        if n: cols.append(c)
    print("title v3 vis", r, "ink/dark cols:", cols)
