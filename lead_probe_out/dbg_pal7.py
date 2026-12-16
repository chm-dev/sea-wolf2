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
print("bgs", {k: bgs[k] for k in sorted(bgs)})
for r in G.TITLE_ROWS_ENGINE:
    fill = bgs[r]
    c = Counter()
    for y in range(8): c.update(pre[r*8+y])
    c.pop(fill, None)
    print("pre row", r, "fill", fill, "top", c.most_common(3))
backdrop, pal, assign, merges, cnt, fb = G.build_palettes_engine(nes_idx, bgs, True, pre)
print("pal", pal, "fb", fb)
from collections import Counter as C2
print("title cells pal", C2(assign.get((nt//2, c//2)) for (nt,c) in G.TITLE_CELLS))
