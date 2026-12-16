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
# find where assign is set in the engine function by re-implementing the loop with prints
title_text_rows = G.TITLE_ROWS_ENGINE
title_cells = frozenset((nt // 2, col // 2) for (nt, col) in G.TITLE_CELLS)
engine_cells = frozenset((nt // 2, col // 2) for (nt, col) in G.HUD_CELLS)
all_engine = engine_cells | title_cells
backdrop, pal_bytes, assign, merges, cnt = G.build_palettes(nes_idx, all_engine)
usage = Counter(p for k, p in assign.items() if k not in all_engine)
pad = [q for q in range(4) if usage[q] == 0]
print("pad", pad, "usage", usage)
print("assign[(9,14)] now", assign.get((9,14)))
print("all_engine contains (9,14)", (9,14) in all_engine)
# Check the key type: (9,14) is (cy,cx)?  NT 13 -> cell 13//2=6, cols 14-33 -> cell 7
print("cell of nt13 col 14:", (13//2, 14//2))
print("what is assign keys sample:", list(assign)[:3])
