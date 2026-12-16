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
pre=[r[:] for r in nes_idx]
bgs = G.mask_engine_cells(nes_idx)
cells = {}
for cy in range(15):
    for cx in range(16):
        s=set()
        for yy in range(cy*16, min(cy*16+16,224)):
            if yy<8: continue
            for xx in range(cx*16, cx*16+16):
                s.add(nes_idx[yy-8][xx])
        cells[(cy,cx)] = s
eng = set((nt//2,c//2) for (nt,c) in G.HUD_CELLS+G.TITLE_CELLS)
cnt = Counter(frozenset(cells[k]) for k in cells if k not in eng)
for s,n in cnt.most_common(10):
    print(n, sorted(s))
