import sys, json
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import load_scenario
from PIL import Image
import numpy as np
sc = load_scenario("title_attract")
cap = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
a = np.array(cap)
gold = (a[:,:,0]==210)&(a[:,:,1]==163)&(a[:,:,2]==58)
ys,xs = np.where(gold[176:200,:])
print("gold boat bbox x", xs.min(), xs.max(), "y", ys.min()+176, ys.max()+176)
# scan frames for x[12] and x[14]
for fr in sc["frames"]:
    x = fr["x"]
    if x[12] in (11350, 11354):
        print("f", fr["f"], "LMS row21", hex(x[12]), "row23", hex(x[14]), "c", fr["c"][12:16])
