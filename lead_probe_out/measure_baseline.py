from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\baseline_check.png").convert("RGB")
# rows: NES y = 8 + r*8; text rows visible 12..17 -> y 104..151
def spans(row, y0, y1, x0=0, x1=256):
    cols = []
    for c in range(x0//8, x1//8):
        ink = 0
        for y in range(y0, y1):
            for x in range(c*8, c*8+8):
                p = im.getpixel((x,y))
                if p not in ((0,110,197),(42,136,224),(0,0,0),(0,0,0)):
                    ink += 1
        if ink: cols.append(c)
    return cols
for r in range(11, 19):
    print("vis row", r, "ink cols:", spans(r, 8+r*8, 8+r*8+8))
