import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario
from collections import Counter
trace = G.ROOT/"tests"/"data"/"atari_trace_play_idle.json"
d, regions = reconstruct(trace, 1)
sc = load_scenario("play_idle")
img = G.decode_atari(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"]==1), None))
live = G.K.build_row_table(regions["disp"])
text_rows = {r for r in range(27) if live[(r+1)%27]["kind"]=="mode2"}
nes = G.resample(img, text_rows)
nes_idx = [[G.gtia_to_nes(v) for v in row] for row in nes]
nes_idx = G.quantize_cells(nes_idx)
pre = [r[:] for r in nes_idx]
bgs = G.mask_engine_cells(nes_idx)
# Replicate engine's reserved construction step by step
from collections import Counter
title_text_rows = G.TITLE_ROWS_ENGINE
title_cells = frozenset((nt // 2, col // 2) for (nt, col) in G.TITLE_CELLS)
engine_cells = frozenset((nt // 2, col // 2) for (nt, col) in G.HUD_CELLS)
all_engine = engine_cells | title_cells
ink_src = pre
row_ink = {}
for r in title_text_rows:
    fill = bgs[r]; allc = Counter()
    for y in range(8): allc.update(ink_src[r*8+y])
    allc.pop(fill, None)
    row_ink[r] = allc.most_common(1)[0][0] if allc else None
pair_of_cell = {}
for (nt, col) in G.HUD_CELLS: pair_of_cell[(nt//2,col//2)] = (bgs[nt-1], bgs[nt-1])
for (nt, col) in G.TITLE_CELLS:
    r = nt-1; ink = row_ink.get(r)
    if ink is None: ink = bgs[r]
    pair_of_cell[(nt//2,col//2)] = (bgs[r], ink)
print("pair counts", Counter(pair_of_cell.values()))
print("n title cells in set: ", len(title_cells & set(pair_of_cell)), "engine", len(engine_cells & set(pair_of_cell)))
print("all_engine", len(all_engine), "pair keys", len(pair_of_cell))
