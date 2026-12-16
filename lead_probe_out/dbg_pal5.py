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
# instrument: import and run the pieces
import types
src = open(G.__file__, encoding="utf-8").read()
# monkeypatch build_palettes to print usage
orig = G.build_palettes
def bp(nes_idx, engine_cells=frozenset()):
    r = orig(nes_idx, engine_cells)
    print("build_palettes engine_cells count", len(engine_cells))
    print("assign usage", Counter(p for k,p in r[2].items() if k not in engine_cells))
    return r
G.build_palettes = bp
backdrop, pal, assign, merges, cnt, fb = G.build_palettes_engine(nes_idx, bgs, True)
print("fb", fb, "pal", pal)
