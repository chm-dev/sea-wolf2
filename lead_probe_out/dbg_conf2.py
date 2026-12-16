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
backdrop, pal, assign, merges, cnt, fb = G.build_palettes_engine(nes_idx, bgs, True, pre)
# check conflicts: cell colours vs palette
eng = set((nt//2,c//2) for (nt,c) in G.HUD_CELLS+G.TITLE_CELLS)
bad = 0; details=[]
for cy in range(15):
    for cx in range(16):
        s=set()
        for yy in range(cy*16, min(cy*16+16,224)):
            if yy<8: continue
            s.update(nes_idx[yy-8][cx*16:cx*16+16])
        p=pal[assign[(cy,cx)]]
        miss = s - set(p)
        if miss and (cy,cx) not in eng:
            bad += 1
            if len(details)<8: details.append(((cy,cx), sorted(s), p, sorted(miss)))
print("conflict cells (non-engine)", bad)
for x in details: print("  ", x)
