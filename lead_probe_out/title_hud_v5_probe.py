from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_title_v4.png").convert("RGB")
# first title_HUD row of old build had dark block at 4-10 and 18-23; check now
for r in (24, 25):
    y0 = 8 + r*8
    line = ""
    for c in range(32):
        dark = 0
        for y in range(y0, y0+8):
            for x in range(c*8, c*8+8):
                if im.getpixel((x,y)) == (0,0,0): dark += 1
        line += "#" if dark > 8 else "."
    print(r, line)
