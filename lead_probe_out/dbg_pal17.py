import sys, inspect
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
pre = [r[:] for r in nes_idx]
bgs = G.mask_engine_cells(nes_idx)
title_cells = frozenset((nt // 2, col // 2) for (nt, col) in G.TITLE_CELLS)
engine_cells = frozenset((nt // 2, col // 2) for (nt, col) in G.HUD_CELLS)
all_engine = engine_cells | title_cells
from collections import Counter
cnt = Counter()
for y in range(216):
    for x in range(256):
        cnt[nes_idx[y][x]] += 1
print("colour counts", cnt.most_common())
print("top4", cnt.most_common(4))
backdrop, pal, assign, merges, cnt2 = G.build_palettes(nes_idx, all_engine)
print("pal", pal, "merges", merges)
