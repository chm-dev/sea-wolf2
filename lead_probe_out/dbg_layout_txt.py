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
# show the source columns used for row 12 (text colour 0x04) in img and in nes
from collections import Counter
def cols_of(frame, r, is_index=False):
    out = []
    for c in range(40):
        ink = 0
        for y in range(8):
            for x in range(8):
                px = frame[r*8+y][c*8+x] if c*8+x < len(frame[r*8+y]) else None
                if px is not None and px not in (0x96, 0x98, 0x36, 17) and px != 0:
                    ink += 1
        if ink: out.append((c, ink))
    return out
print("img row12 text cols:", cols_of(img, 12))
print("nes2 row12 text cols:", cols_of(nes2, 12, True))
