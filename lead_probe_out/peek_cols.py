import sys
from PIL import Image
for p in [r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\recon\atari_title_attract.png", r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\recon\atari_title_option_ensign.png", r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\recon\atari_title_select_player1.png"]:
    im = Image.open(p).convert("RGB")
    print("==", p.split("\\")[-1], im.size)
    for r in range(10, 20):
        cnt = {}
        for y in range(r*8, r*8+8):
            for x in range(8, 328):
                c = im.getpixel((x, y))
                cnt[c] = cnt.get(c, 0) + 1
        top = sorted(cnt.items(), key=lambda kv: -kv[1])[:4]
        print(r, top)
