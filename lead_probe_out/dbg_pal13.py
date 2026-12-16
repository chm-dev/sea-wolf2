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
print("keys in assign that are NOT cells:", [k for k in assign if not isinstance(k, tuple) or len(k)!=2][:10])
print("num assign keys", len(assign), "num grid cells", 15*16)
print("usage all keys:", Counter(assign.values()))
print("usage non-engine:", Counter(p for k, p in assign.items() if k not in all_engine))
print("pad", [q for q in range(4) if sum(1 for k,p in assign.items() if k not in all_engine and p==q)==0])
