from PIL import Image
from collections import Counter
cap = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
# full image colours
print("cap colours:", Counter(cap.getdata()).most_common(20))
# sub region in capture: x 60..136, y 156..180
for (x0,y0,x1,y1) in [(60,156,136,180),(150,175,230,195)]:
    c = Counter(cap.crop((x0,y0,x1,y1)).getdata())
    print((x0,y0,x1,y1), c.most_common(10))
# black pixel bbox
import numpy as np
a = np.array(cap)
blk = (a[:,:,0]==0)&(a[:,:,1]==0)&(a[:,:,2]==0)
ys,xs = np.where(blk)
print("black bbox", xs.min(), xs.max(), ys.min(), ys.max(), "count", blk.sum())
# bbox of black in left half and right half
for lo,hi in [(0,168),(168,336)]:
    sub = blk[:, lo:hi]
    ys,xs = np.where(sub)
    if len(xs): print("half",lo,hi,"bbox x",xs.min()+lo,xs.max()+lo,"y",ys.min(),ys.max(),"n",len(xs))
