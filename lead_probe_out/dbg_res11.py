import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
# what does build_palettes_engine do with a reserved list?
r = G.build_palettes_engine.__doc__
print(r[:200])
# quick: find all engine pairs for play by building the pairs as the function would:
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
backdrop, pal, assign, merges, cnt, fb = G.build_palettes_engine(nes_idx, bgs, True, pre)
eng = set((nt//2,c//2) for (nt,c) in G.HUD_CELLS + G.TITLE_CELLS)
print("engine cells pal usage", Counter(assign[k] for k in eng))
