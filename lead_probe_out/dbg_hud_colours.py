import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario
for scen in ("play_idle","title_attract"):
    trace = G.ROOT/"tests"/"data"/f"atari_trace_{scen}.json"
    d, regions = reconstruct(trace, 1)
    sc = load_scenario(scen)
    img = G.decode_atari(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"]==1), None))
    # HUD rows 24/25 (vis) colour at HUD cell areas
    for r in (24, 25):
        from collections import Counter
        c = Counter()
        for y in range(8): c.update(img[r*8+y])
        print(scen, "row", r, c.most_common(3))
