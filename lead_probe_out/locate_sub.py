from PIL import Image
from collections import Counter
for name in [r"shots/recon/atari_title_attract.png", r"lead_probe_out/nes_title.png", r"shots/remediation/gate_title_v8.png"]:
    im = Image.open(name).convert("RGB")
    print(name, im.size, Counter(im.getdata()).most_common(12))
# locate dark pixels in atari title
im = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
w,h = im.size
for y in range(0,h,8):
    row = "".join("#" if im.getpixel((x,y)) == (0,0,0) else ("g" if im.getpixel((x,y)) == (62,60,63) else ("b" if im.getpixel((x,y)) == (101,61,0) else ".")) for x in range(0,w,4))
    print(f"{y:3d} {row}")
