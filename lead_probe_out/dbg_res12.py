import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario
from collections import Counter
trace = G.ROOT/"tests"/"data"/"atari_trace_play_idle.json"
d, regions = reconstruct(trace, 1)
sc = load_scenario("play_idle")
img = G.decode_atari(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"]==1), None))
live = G.K.build_row_table(regions["disp"])
text_rows = {r for r in range(27) if live[(r+1)%27]["kind"]=="mode2"}
nes = G.resample(img, text_rows)
nes_idx = [[G.gtia_to_nes(v) for v in row] for row in nes]
nes_idx = G.quantize_cells(nes_idx)
pre = [r[:] for r in nes_idx]
bgs = G.mask_engine_cells(nes_idx)
# compute extra for HUD pair (17,17)
owner = {}
for (nt, col) in G.HUD_CELLS + G.TITLE_CELLS:
    owner.setdefault((nt//2, col//2), []).append((nt, col))
cells_ = [c for c,(f,i) in {(nt//2,col//2):(bgs[nt-1], bgs[nt-1]) for nt,col in G.HUD_CELLS}.items() if (f,i)==(17,17)]
ex = Counter()
for c_rc in cells_:
    cy, cx = c_rc
    owned_rows = {nt for (nt,c) in owner[c_rc]}
    colsx = sorted({c for (nt,c) in owner[c_rc]})
    for o in (cy*2, cy*2+1):
        if o in owned_rows: continue
        py = (o-1)*8
        for col in colsx:
            for yy in range(8):
                row = nes_idx[py+yy]
                for xx in range(col*8, col*8+8):
                    v = row[xx]
                    if v != 17: ex[v] += 1
print("HUD extra top", ex.most_common(6))
