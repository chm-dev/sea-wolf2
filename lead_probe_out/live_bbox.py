from PIL import Image
import numpy as np
for name in [r"lead_probe_out/live_pmg_on.png", r"lead_probe_out/live_pmg_off.png", r"shots/recon/atari_title_attract.png"]:
    im = Image.open(name).convert("RGB")
    a = np.array(im)
    blk = (a[:,:,0]==0)&(a[:,:,1]==0)&(a[:,:,2]==0)
    ys, xs = np.where(blk)
    # black in left part of lower screen (y>120) only
    m = blk[120:,:]
    ys2, xs2 = np.where(m)
    print(name, im.size, "black total", blk.sum(), "lower-left black bbox x", xs2.min(), xs2.max(), "y", ys2.min()+120, ys2.max()+120)
    # rows of the cloud/horizon: sample at x=250
    prev=None; tr=[]
    for y in range(200):
        p = im.getpixel((300,y))
        if p != prev: tr.append((y,p)); prev=p
    print("  transitions at x=300:", tr[:12])
