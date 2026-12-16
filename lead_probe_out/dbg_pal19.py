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
bgs = G.mask_engine_cells(nes_idx)
all_engine = frozenset((nt // 2, col // 2) for (nt, col) in G.TITLE_CELLS) | frozenset((nt // 2, col // 2) for (nt, col) in G.HUD_CELLS)
src = inspect.getsource(G.build_palettes)
out=[]
for ln in src.splitlines():
    out.append(ln)
    if "chosen.append(cand[best])" in ln:
        out.append("        print('CHOSEN', len(chosen), sorted(cand[best]))")
    if "if not uncov:" in ln:
        out.append("            print('ITER uncov', len(uncov), 'chosen', len(chosen))")
ns = dict(G.__dict__)
exec("\n".join(out), ns)
ns["build_palettes"](nes_idx, all_engine)
