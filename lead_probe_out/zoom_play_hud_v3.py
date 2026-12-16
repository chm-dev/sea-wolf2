from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_play_v3.png").convert("RGB")
crop = im.crop((0, 184, 256, 224))
crop = crop.resize((crop.width*3, crop.height*3), Image.NEAREST)
crop.save(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_play_hud_v3.png")
from collections import Counter
c=Counter()
for y in range(184,224):
    for x in range(256): c[im.getpixel((x,y))]+=1
print(c.most_common(5))
