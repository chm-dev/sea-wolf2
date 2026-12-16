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
out=[]
for ln in src.splitlines():
    st = ln.strip()
    out.append(ln)
    if st == "eng_fb.append((fill, ink, q))":
        ind = ln[:len(ln)-len(ln.lstrip())]
        out.append(ind + "print('APPEND-FB', fill, ink, q, 'cells', len(cells_))")
    if st.startswith("if cell_rc in done:"):
        ind = ln[:len(ln)-len(ln.lstrip())] + "    "
        out.append(ind + "print('ITER', cell_rc, 'done' if cell_rc in done else 'new')")
ns = dict(G.__dict__)
exec("\n".join(out), ns)
r = ns["build_palettes_engine"](nes_idx, bgs, True, pre)
print("pal", r[1], "fb", r[5], "post (9,14)", r[2].get((9,14)))
