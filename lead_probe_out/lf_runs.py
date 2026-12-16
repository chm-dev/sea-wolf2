import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario
from collections import Counter

trace = G.ROOT / "tests" / "data" / "atari_trace_title_attract.json"
d, regions = reconstruct(trace, 1)
sc = load_scenario("title_attract")
img = G.decode_atari(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"] == 1), None))
live = G.K.build_row_table(regions["disp"])
text_rows = {r for r in range(27) if live[(r + 1) % 27]["kind"] == "mode2"}
nes = G.resample(img, text_rows)
nes2 = G.layout_title_rows(nes, img)

def runs(frame, r, width):
    cnt = Counter()
    for y in range(8):
        cnt.update(frame[r * 8 + y][:width])
    bg = cnt.most_common(1)[0][0]
    ink = sorted({x // 8 for x in range(width)
                  if any(frame[r * 8 + y][x] != bg for y in range(8))})
    out = []
    if ink:
        s = p = ink[0]
        for c in ink[1:]:
            if c <= p + 2:
                p = c
            else:
                out.append((s, p)); s = p = c
        out.append((s, p))
    return out

for r in [12, 13, 14, 15, 17]:
    print(f"vis{r}: img(src)={runs(img, r, 320)}  nes2(dst)={runs(nes2, r, 256)}")