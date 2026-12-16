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
src = inspect.getsource(G.build_palettes_engine)
lines = src.splitlines()
out=[]
for ln in lines:
    out.append(ln)
    if "usage = Counter(p for k, p in assign.items() if k not in all_engine)" in ln:
        out.append("    print('PAD-START', pad if 'pad' in dir() else 'n/a')")
    if "pad = [q for q in range(4) if usage[q] == 0]" in ln:
        out.append("    print('USAGE', usage); print('PAD', pad); print('n pairs', len(pair_cells))")
    if "assign[c_] = q" in ln:
        out.append("            print('SET', c_, fill, ink, q)")
ns = dict(G.__dict__)
exec("\n".join(out), ns)
r = ns["build_palettes_engine"](nes_idx, bgs, True, pre)
