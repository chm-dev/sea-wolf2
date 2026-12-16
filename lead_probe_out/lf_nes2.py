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

def render(frame, rows, label):
    print(f"\n=== {label} ===")
    for r in rows:
        cnt = Counter()
        for y in range(8):
            cnt.update(frame[r * 8 + y][:256])
        bg = cnt.most_common(1)[0][0]
        # column extent of foreground
        cols = set()
        for y in range(8):
            for x in range(256):
                if frame[r * 8 + y][x] != bg:
                    cols.add(x // 8)
        ext = f"cols {min(cols)}-{max(cols)}" if cols else "empty"
        print(f"-- vis{r} ({ext}) --")
        for y in range(8):
            line = "".join("#" if frame[r * 8 + y][x] != bg else "." for x in range(256))
            print(line)
        print()

render(nes2, [12, 13, 14, 15, 17], "layout_title_rows OUTPUT (nes2), 256px")