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
backdrop, pal, assign, merges, cnt, fb = G.build_palettes_engine(nes_idx, bgs, True, [[x for x in r] for r in nes_idx])
print("pal", pal)
# count how many distinct tiles each region would generate (approx): count distinct 8x8 local-index grids
# reuse pack internals: replicate quickly via G.pack? simpler: count distinct raw 8x8 colour tuples
def local(cy, cx, gr, gc):
    pi = assign[(cy, cx)]
    lm = {c:i for i,c in enumerate(pal[pi])}
    return tuple(lm.get(nes_idx[gr*8+ly][gc*8+lx],0) for ly in range(8) for lx in range(8))
seen=set(); region=Counter()
for gr in range(27):
    for gc in range(32):
        cy=(8+8*gr)//16; cx=gc//2
        t=local(cy,cx,gr,gc)
        if t not in seen:
            seen.add(t); region[gr//4]+=1
print("approx distinct tiles", len(seen), "by row band:", dict(region))
