from PIL import Image
from collections import Counter
def bands(name, y0=0, y1=240, x0=0, x1=256):
    im = Image.open(name).convert("RGB")
    prev=None; out=[]
    for y in range(y0,y1):
        c = Counter(im.crop((x0,y,x1,y+1)).getdata()).most_common(1)[0][0]
        if c != prev: out.append((y,c)); prev=c
    return out
print("Atari:", bands(r"shots/recon/atari_title_attract.png", 0, 216, 8, 328))
print("render:", bands(r"lead_probe_out/nes_title_new.png"))
print("real:", bands(r"shots/remediation/gate_title_v9.png"))
