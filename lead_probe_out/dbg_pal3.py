import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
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
backdrop, pal, assign, merges, cnt, fb = G.build_palettes_engine(nes_idx, bgs, True)
print("pal", pal)
print("fb", fb)
from collections import Counter
c = Counter(assign[(nt//2, col//2)] for (nt,col) in G.TITLE_CELLS)
print("title cell palette counts", c)
# how many non-engine cells use each palette
usage = Counter(p for k,p in assign.items() if k not in set((nt//2,col//2) for (nt,col) in G.TITLE_CELLS+G.HUD_CELLS))
print("non-engine usage", usage)
