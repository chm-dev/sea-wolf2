from PIL import Image
from collections import Counter
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_play_v2.png").convert("RGB")
for y in range(176, 232, 8):
    c = Counter(im.getpixel((x,y)) for x in range(256))
    print(y, c.most_common(4))
