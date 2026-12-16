import sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
pmg = regions["pmgmem"]; blk = regions["blk"]
hp = [blk[0x3B+i] for i in range(4)]
print("HPOSP (from $303B-3E, VBI write):", [hex(h) for h in hp])
shapes = {0: pmg[0x341C-0x3300:0x341C-0x3300+8], 1: pmg[0x351C-0x3300:0x351C-0x3300+8],
          2: pmg[0x3620-0x3300:0x3620-0x3300+8], 3: pmg[0x3720-0x3300:0x3720-0x3300+8]}
# player y positions (VPOS set by the VBI? the player vertical position is set by the DLI switching width / using the
# GTIA "$D000 write while...". The Atari sets players' vertical extent via VDELAY or by timing: writing HPOSP
# mid-scanline makes the player appear from that scanline down until changed. The DLI at 0x1462 (band 4, VCOUNT 48+?)
# sets HPOSP0-3 from $302F-$3032 (shot X) => "player starts at this scanline". The VBI $0994 writes HPOS=$303B-$303E.
# So players are visible from the scanline where HPOS was set? Standard trick: changing HPOS mid-line is used for
# vertical positioning of players (the position register written at a line = top of player). 
# The DLI bands: DLI3 at line 40 (VCOUNT 48): HPOS=$302F-$3032 (0,0,0,0 => off screen). DLI4 at 0x14A7 (VCOUNT 56)?: not.
# Let's not model; just check the capture: the sub black bbox x 64..127 y 160..174 -> 15 px tall, 64 wide -> that is
# exactly 2 players (8 px wide x8 double width=16px?) at x=65/73... times size 4x? SIZEP=0 => normal 8px wide, 8px tall.
# 64 px wide => ... hmm 4 players x 16px (size=1 double) would be 64. y160..174 = 15 px <= 2*8.
# Let's look: what does the capture look like at rows 160..174 across x=64..127?
im = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))
for y in range(158, 178, 2):
    s = ""
    for x in range(60, 132, 2):
        p = im.getpixel((x,y))
        s += "#" if p == (0,0,0) else ("g" if p == (62,60,63) else ("b" if p == (101,61,0) else "."))
    print(y, s)
