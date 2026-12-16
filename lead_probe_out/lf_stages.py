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
print("text_rows (mode2 visible rows):", sorted(text_rows))

nes = G.resample(img, text_rows)
nes2 = G.layout_title_rows(nes, img)

def render(frame, rows, width, label):
    print(f"\n=== {label} (width {width}) ===")
    for r in rows:
        # dominant colour across the whole row band
        cnt = Counter()
        for y in range(8):
            cnt.update(frame[r * 8 + y][:width])
        bg = cnt.most_common(1)[0][0]
        for y in range(8):
            line = "".join("#" if frame[r * 8 + y][x] != bg else "." for x in range(width))
            print(f"vis{r:2d} y{y} {line}")
        print()

# decoded img is 320px = 40 cols. Show cols 0..319 for the text rows.
render(img, [12, 13, 14, 15, 17], 320, "DECODED img (Atari 320px)")