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
    out.append(ln)
    st = ln.strip()
    ind = ln[:len(ln)-len(ln.lstrip())] + "    "
    if st.startswith("q = next((z for z in range(4)"):
        out.insert(len(out)-1, ind + "print('LOOKUP fill/ink', fill, ink)")
    if st.startswith("eng_fb.append((fill, ink, q))"):
        out.append(ind + "print('APPEND-FB', fill, ink, q)")
    if st.startswith("if q is None:") and "slot" in src[src.index(ln):src.index(ln)+200]:
        pass
ns = dict(G.__dict__)
exec("\n".join(out), ns)
r = ns["build_palettes_engine"](nes_idx, bgs, True, pre)
print("pal", r[1], "fb", r[5])
print("post (9,14)", r[2].get((9,14)))
