import sys, json
from pathlib import Path
from collections import Counter
from PIL import Image
import numpy as np
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import CMAP
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
print("Atari water colours (CMAP):", {hex(k): v for k,v in CMAP.items() if k in (0x94,0x96,0x98,0x90,0x9A,0x9C,0x9E,0x36,0x38,0x3A,0x3C)})
# Atari title capture: row bands (modal colour per row) at x=200 active
cap = Image.open(ROOT/"shots/recon/atari_title_attract.png").convert("RGB")
prev=None
for y in range(216):
    c = Counter(cap.crop((8,y,328,y+1)).getdata()).most_common(1)[0][0]
    if c != prev:
        print("ATARI row", y, c, "gtia", [hex(k) for k,v in CMAP.items() if v==c]); prev=c
print("---- NES title frame (real Mesen) bands at x=200")
nes = Image.open(ROOT/"shots/remediation/gate_title_v9.png").convert("RGB")
prev=None
for y in range(8, 224):
    c = nes.getpixel((200,y))
    if c != prev:
        print("NES row", y, c); prev=c
print("NES frame palette colours:", Counter(nes.getdata()).most_common(12))
# current title report
r = json.loads((ROOT/"build/stage3/title_report.json").read_text())
print("title report distinct_nes_colours", r.get("distinct_nes_colours"), "palettes", r.get("palettes"))
print("NES_PAL candidates (from generator):")
import gen_nes_display as G
for i,p in enumerate(G.NES_PAL):
    if p[2] > 100 and p[0] < 120:   # blue-ish
        print("  idx", hex(i), p)
