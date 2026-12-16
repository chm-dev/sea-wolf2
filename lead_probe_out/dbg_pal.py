import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
import json
# rebuild the same way main does:
from analyse_display import reconstruct, load_scenario
trace = G.ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(trace, 1)
sc = load_scenario("title_attract")
img = G.decode_atari(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"]==1), None))
live = G.K.build_row_table(regions["disp"])
text_rows = {r for r in range(27) if live[(r+1)%27]["kind"]=="mode2"}
nes = G.resample(img, text_rows)
nes_idx = [[G.gtia_to_nes(v) for v in row] for row in nes]
nes_idx = G.quantize_cells(nes_idx)
bgs = G.mask_engine_cells(nes_idx)
print("bgs", bgs)
backdrop, pal, assign, merges, cnt, fb = G.build_palettes_engine(nes_idx, bgs, True)
print("pal", pal)
for cell in sorted(set((nt//2, c//2) for (nt,c) in G.TITLE_CELLS)):
    print("title cell", cell, "pal", assign.get(cell), pal[assign.get(cell,0)])
for cell in sorted(set((nt//2, c//2) for (nt,c) in G.HUD_CELLS)):
    print("hud cell", cell, "pal", assign.get(cell), pal[assign.get(cell,0)])
