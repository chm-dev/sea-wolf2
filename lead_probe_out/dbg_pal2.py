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
print("bgs", {k: bgs[k] for k in sorted(bgs)})
print("ENGINE_ROWS", G.ENGINE_ROWS)
print("TITLE_CELLS n", len(G.TITLE_CELLS), "HUD_CELLS n", len(G.HUD_CELLS))
from collections import Counter
for r in G.ENGINE_ROWS:
    if r < 20 and r != 19:
        fill = bgs[r]
        c = Counter()
        for y in range(8): c.update(nes_idx[r*8+y])
        c.pop(fill, None)
        print("row", r, "fill", fill, "ink", c.most_common(2))
