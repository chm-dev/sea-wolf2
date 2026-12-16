import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario
from collections import Counter
for scen in ("title_attract",):
    trace = G.ROOT/"tests"/"data"/f"atari_trace_{scen}.json"
    d, regions = reconstruct(trace, 1)
    sc = load_scenario(scen)
    img = G.decode_atari(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"]==1), None))
    live = G.K.build_row_table(regions["disp"])
    text_rows = {r for r in range(27) if live[(r+1)%27]["kind"]=="mode2"}
    nes = G.resample(img, text_rows)
    nes_idx = [[G.gtia_to_nes(v) for v in row] for row in nes]
    nes_idx = G.quantize_cells(nes_idx)
    pre = [r[:] for r in nes_idx]
    bgs = G.mask_engine_cells(nes_idx)
    print("all colours in nes_idx:", sorted(Counter(c for row in nes_idx for c in row).items(), key=lambda kv:-kv[1]))
