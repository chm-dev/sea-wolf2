import sys
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
from PIL import Image, ImageChops
from io import BytesIO
import numpy as np
a = al.connect()
a.pause()
def sample(label):
    frames = []
    for i in range(8):
        a.frame(1); a.clock(); a.pause()
        frames.append(Image.open(BytesIO(a.screenshot())).convert("RGB"))
    for i in range(1, len(frames)):
        d = ImageChops.difference(frames[i], frames[i-1]); bb = d.getbbox()
        if not bb: continue
        arr = np.array(d)
        nz = [(y, int((arr[y].sum(axis=1)>0).sum())) for y in range(224)]
        nz = [(y,n) for y,n in nz if n]
        # compress to bands
        bands=[]; 
        for y,n in nz:
            if bands and y-bands[-1][1]<=1: bands[-1][1]=y; bands[-1][2]=max(bands[-1][2],n)
            else: bands.append([y,y,n])
        print(label, i, "bands", bands)
    frames[-1].save(label+".png")
a.frame(800); a.clock(); sample("t800")
a.frame(1200); a.clock(); sample("t2000")
a.frame(2000); a.clock(); sample("t4000")
a.close()
