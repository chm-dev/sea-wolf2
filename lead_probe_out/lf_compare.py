import re, sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario

# ---- expected frame through the full pipeline ----
trace = G.ROOT / "tests" / "data" / "atari_trace_title_attract.json"
d, regions = reconstruct(trace, 1)
sc = load_scenario("title_attract")
img = G.decode_atari(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"] == 1), None))
live = G.K.build_row_table(regions["disp"])
text_rows = {r for r in range(27) if live[(r + 1) % 27]["kind"] == "mode2"}
nes = G.resample(img, text_rows)
nes = G.layout_title_rows(nes, img)          # <-- the layout under test
nes_idx = [[G.gtia_to_nes(v) for v in row] for row in nes]
nes_idx = G.quantize_cells(nes_idx)

# ---- decode the emitted C tables back to NES colour indices ----
SRC = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\src\nes\gfx_display_title.c"
src = open(SRC, encoding="utf-8").read()
def arr(pat):
    return [int(x) for x in re.search(pat, src).group(1).split(",")]
tiles = arr(r"gd_title_chr\[\d+\] = \{([^}]*)\}")
namemap = arr(r"gd_title_map\[960\] = \{([^}]*)\}")
pal = arr(r"gd_title_pal\[16\] = \{([^}]*)\}")
attrv = arr(r"gd_title_attr\[64\] = \{([^}]*)\}")

def cellpal(cy, cx):
    ar, ac = cy // 2, cx // 2
    a = attrv[ar * 8 + ac]
    q = {0: a & 3, 1: (a >> 2) & 3, 2: (a >> 4) & 3, 3: (a >> 6) & 3}[(cy % 2) * 2 + (cx % 2)]
    return pal[q * 4:q * 4 + 4]

decoded = [[0] * 256 for _ in range(216)]
for R in range(1, 28):                 # NT rows 1..27
    for c in range(32):
        t = namemap[R * 32 + c]
        tb = tiles[t * 16:(t + 1) * 16]
        cy = ((R - 1) * 8) // 16
        cx = c // 2
        p = cellpal(cy, cx)
        for y in range(8):
            for x in range(8):
                b0 = (tb[y] >> (7 - x)) & 1
                b1 = (tb[8 + y] >> (7 - x)) & 1
                decoded[(R - 1) * 8 + y][c * 8 + x] = p[b0 + 2 * b1]

# ---- compare ----
diff = 0
first = []
for y in range(216):
    for x in range(256):
        if decoded[y][x] != nes_idx[y][x]:
            diff += 1
            if len(first) < 20:
                first.append((y, x, nes_idx[y][x], decoded[y][x]))
print("total differing pixels:", diff, "of", 216 * 256)
print("first diffs (y, x, expected, decoded):")
for f in first:
    print("  ", f)

# where are the diffs by visible row?
from collections import Counter
byrow = Counter(y // 8 for y, x, e, dcd in
                [(y, x, nes_idx[y][x], decoded[y][x]) for y in range(216) for x in range(256)
                 if nes_idx[y][x] != decoded[y][x]])
print("diffs by visible row:", dict(sorted(byrow.items())))