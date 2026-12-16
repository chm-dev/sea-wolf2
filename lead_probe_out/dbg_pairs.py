import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario
from collections import Counter
for scen in ("play_idle","title_attract"):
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
    # simulate the pair construction quickly:
    ink_src = pre
    row_ink = {}
    for r in G.TITLE_ROWS_ENGINE:
        fill = bgs[r]
        allc = Counter()
        for y in range(8): allc.update(ink_src[r*8+y])
        allc.pop(fill, None)
        row_ink[r] = allc.most_common(1)[0][0] if allc else None
    pair = {}
    for (nt, col) in G.HUD_CELLS: pair[(nt//2,col//2)] = (bgs[nt-1], bgs[nt-1])
    for (nt, col) in G.TITLE_CELLS:
        r = nt-1; ink = row_ink.get(r); ink = bgs[r] if ink is None else ink
        pair[(nt//2,col//2)] = (bgs[r], ink)
    print(scen, "row_ink", row_ink, "pairs", Counter(pair.values()))
