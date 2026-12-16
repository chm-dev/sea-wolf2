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
# print ink columns per row 12..17 (col positions where the row has the text colour)
for r in range(11, 19):
    cols = []
    for c in range(32):
        ink = 0
        for y in range(8):
            for x in range(8):
                if nes2[r*8+y][c*8+x] not in (0x96, 0x98, 0x36):
                    ink += 1
        if ink: cols.append(c)
    print("row", r, "ink cols", cols)
