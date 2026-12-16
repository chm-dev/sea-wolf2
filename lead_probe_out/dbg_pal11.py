import sys, inspect
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
src = inspect.getsource(G.build_palettes_engine)
print("lines with assign:", [l.strip() for l in src.splitlines() if "assign" in l])
# run with a patched build_palettes that prints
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
def fake(ni, ec=frozenset()):
    # call the real one but print
    r = real(ni, ec)
    print("fake: engine cells in assign:", sum(1 for k in ec if k in r[2]), "sample", [(k, r[2][k]) for k in list(ec)[:3]])
    return r
real = G.build_palettes
G.build_palettes = fake
backdrop, pal, assign, merges, cnt, fb = G.build_palettes_engine(nes_idx, bgs, True, pre)
print("after: (9,14)=", assign.get((9,14)))
