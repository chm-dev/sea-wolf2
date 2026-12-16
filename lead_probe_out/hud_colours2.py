from PIL import Image
from collections import Counter
for f, label in ((r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\title_9116.png","title"), (r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_play_v2.png","play")):
    im = Image.open(f).convert("RGB")
    c = Counter()
    for y in range(184, 224):
        for x in range(256): c[im.getpixel((x,y))] += 1
    print(label, c.most_common(6))
