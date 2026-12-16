import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario
from collections import Counter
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
backdrop, pal_bytes, assign, merges, cnt = G.build_palettes(nes_idx, all_engine)
usage = Counter(p for k, p in assign.items() if k not in all_engine)
print("usage", usage)
print("pal0 has 17?", 17 in pal_bytes[0], "pal0", pal_bytes[0])
print("pal1", pal_bytes[1], "17 in?", 17 in pal_bytes[1])
print("pad", [q for q in range(4) if usage[q]==0])
# Check what assign is for a title cell after build_palettes
print("before engine assign (9,14)", assign.get((9,14)), "(10,0)", assign.get((10,0)))
