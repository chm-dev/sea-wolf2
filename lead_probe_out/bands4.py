from PIL import Image
from collections import Counter
def bands(name):
    im = Image.open(name).convert("RGB")
    prev=None; out=[]
    for y in range(240):
        c = Counter(im.crop((0,y,256,y+1)).getdata()).most_common(1)[0][0]
        if c != prev: out.append((y,c)); prev=c
    return out
print("mem3 shot:", bands(r"lead_probe_out/nes_mem_title.png"))
print("gate v9  :", bands(r"shots/remediation/gate_title_v9.png"))
