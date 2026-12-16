import sys, inspect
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
pre = [r[:] for r in nes_idx]
bgs = G.mask_engine_cells(nes_idx)
# extract function source and rewrite the 'for (fill, ink) in order:' line by adding a print after append
src = inspect.getsource(G.build_palettes_engine)
src = src.replace("        reserved.append((fill, ink, top2))\n        extra.update(ex)",
                  "        reserved.append((fill, ink, top2))\n        print('APPENDED', fill, ink, top2, 'nres', len(reserved))\n        extra.update(ex)")
ns = dict(G.__dict__)
exec(src, ns)
r = ns["build_palettes_engine"](nes_idx, bgs, True, pre)
print("pal", r[1]); print("fb", r[5])
