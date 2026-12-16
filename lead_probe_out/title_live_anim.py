import sys, time
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
from PIL import Image, ImageChops
from io import BytesIO
a = al.connect()
al.boot(a)
a.pause()
print("booted; antic", a.antic().get('beam_y'))
frames = []
for i in range(12):
    a.frame(1); a.clock(); a.pause()
    frames.append(Image.open(BytesIO(a.screenshot())).convert("RGB"))
# diff consecutive
for i in range(1, len(frames)):
    d = ImageChops.difference(frames[i], frames[i-1])
    bb = d.getbbox()
    if bb:
        # per-row count of differing pixels
        import numpy as np
        arr = np.array(d)
        rows = [(y, int((arr[y].sum(axis=1)>0).sum())) for y in range(224)]
        nz = [(y,n) for y,n in rows if n]
        print(i, "bbox", bb, "changed rows:", [(y,n) for y,n in nz][:40])
    else:
        print(i, "no change")
# save a couple
frames[0].save(r"lead_probe_out/title_live_a.png")
frames[-1].save(r"lead_probe_out/title_live_b.png")
a.close()
