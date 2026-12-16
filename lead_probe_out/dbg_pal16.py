import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from collections import Counter
import gen_nes_display as G
# synthetic: 4x4 grid of cells, two of them engine cells
nes = [[0]*256 for _ in range(216)]
# make all cells colour 1, engine cell (0,0) colour 2
for y in range(8, 40):
    for x in range(0, 32):
        nes[y][x] = 1
eng = frozenset([(0,0)])
b, pal, assign, merges, cnt = G.build_palettes(nes, eng)
print("pal", pal, "usage non-engine", Counter(p for k,p in assign.items() if k not in eng), "assign eng", assign.get((0,0)))
print("chosen count covers", merges)
