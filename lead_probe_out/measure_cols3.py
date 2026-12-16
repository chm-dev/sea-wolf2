from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\baseline_check.png").convert("RGB")
TEXT = (51, 53, 0)
def ink_cols(row):
    out = []
    for c in range(32):
        n = 0
        for y in range(8+row*8, 8+row*8+8):
            for x in range(c*8, c*8+8):
                if im.getpixel((x, y)) == TEXT:
                    n += 1
        if n: out.append(c)
    return out
for r in range(11, 19):
    print("vis row", r, ink_cols(r))
