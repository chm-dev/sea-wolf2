import sys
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
# run the generator main up to packing by importing and calling main? simpler: run main with --name title but capture namemap?
# Instead print the colour at a few pixels of row12 to see text placement
for r in (12,13,14):
    for y in range(2):
        print(r, y, [nes_idx[r*8+y][x] for x in range(88, 104)])
