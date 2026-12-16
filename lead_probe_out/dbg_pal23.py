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
    stripped = ln.strip()
    ind = ln[:len(ln)-len(ln.lstrip())]
    if stripped == "if cell_rc in done:":
        continue
    if stripped == "continue" and out and out[-1].strip() == "if cell_rc in done:":
        continue
    if stripped == "if cell_rc in done:":
        out.append(ind + "print('ITER', cell_rc, 'done' if cell_rc in done else 'new', pair_of_cell.get(cell_rc))")
    if "q = next((z for z in range(4)" in ln:
        out.append(ind.replace('q','')+ind + "print('LOOKUP', fill, ink, '->', q)")
ns = dict(G.__dict__)
exec("\n".join(out), ns)
