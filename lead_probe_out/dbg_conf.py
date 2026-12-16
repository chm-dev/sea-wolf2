import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario
for scen, name in (("title_attract","title"), ("play_idle","play")):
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
    backdrop, pal, assign, merges, cnt, fb = G.build_palettes_engine(nes_idx, bgs, True, pre)
    eng_cells = set((nt//2, c//2) for (nt,c) in G.HUD_CELLS + G.TITLE_CELLS)
    bad = []
    for cy in range(15):
        for cx in range(16):
            s = set()
            for yy in range(cy*16, min(cy*16+16, 224)):
                if yy < 8: continue
                s.update(nes_idx[yy-8][cx*16:cx*16+16])
            p = pal[assign[(cy,cx)]]
            miss = s - set(p)
            if miss:
                bad.append(((cy,cx), sorted(miss), p, (cy,cx) in eng_cells))
    print("==", name, "conflict cells", len(bad))
    for b in bad[:25]:
        print("  ", b)
