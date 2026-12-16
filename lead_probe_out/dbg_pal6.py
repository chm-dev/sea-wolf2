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
bgs = G.mask_engine_cells(nes_idx)
# replicate the engine loop manually to see where it breaks
title_text_rows = {r for r in G.ENGINE_ROWS if r < 20 and r != 19}
title_cells = frozenset((nt // 2, col // 2) for (nt, col) in G.TITLE_CELLS)
engine_cells = frozenset((nt // 2, col // 2) for (nt, col) in G.HUD_CELLS)
all_engine = engine_cells | title_cells
backdrop, pal_bytes, assign, merges, cnt = G.build_palettes(nes_idx, all_engine)
print("before:", assign.get((9,13)), assign.get((10,0)))
print("all_engine has (9,13)?", (9,13) in all_engine)
row_ink = {}
for r in title_text_rows:
    fill = bgs[r]
    allc = Counter()
    for y in range(8): allc.update(nes_idx[r*8+y])
    allc.pop(fill, None)
    row_ink[r] = allc.most_common(1)[0][0] if allc else fill
print("row_ink", row_ink)
pair_of_cell = {}
for (nt, col) in G.HUD_CELLS: pair_of_cell[(nt//2,col//2)] = (bgs[nt-1], None)
for (nt, col) in G.TITLE_CELLS:
    r = nt-1
    pair_of_cell[(nt//2,col//2)] = (bgs[r], row_ink.get(r))
pair_cells = {}
for cell, (fill, fg) in pair_of_cell.items():
    pair_cells.setdefault((fill, fg), []).append(cell)
print("pairs", {k: len(v) for k,v in pair_cells.items()})
