import sys, json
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
nes2 = G.layout_title_rows(nes, img)
nes_idx = [[G.gtia_to_nes(v) for v in row] for row in nes2]
nes_idx = G.quantize_cells(nes_idx)
# build the packed result like main does partially: just count colours per row
for r in range(11, 19):
    from collections import Counter
    c = Counter(nes_idx[r*8+y][x] for y in range(8) for x in range(256))
    print("row", r, c.most_common(6))
