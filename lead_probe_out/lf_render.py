import re, sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")

SRC = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\src\nes\gfx_display_title.c"
src = open(SRC, encoding="utf-8").read()

def arr(name, pat):
    m = re.search(pat, src)
    return [int(x) for x in m.group(1).split(",")]

tiles = arr("chr", r"gd_title_chr\[\d+\] = \{([^}]*)\}")
namemap = arr("map", r"gd_title_map\[960\] = \{([^}]*)\}")
pal = arr("pal", r"gd_title_pal\[16\] = \{([^}]*)\}")
attrv = arr("attr", r"gd_title_attr\[64\] = \{([^}]*)\}")

def cellpal(cy, cx):
    ar, ac = cy // 2, cx // 2
    a = attrv[ar * 8 + ac]
    q = {0: a & 3, 1: (a >> 2) & 3, 2: (a >> 4) & 3, 3: (a >> 6) & 3}[(cy % 2) * 2 + (cx % 2)]
    return pal[q * 4:q * 4 + 4]

# Render NT rows 13..18 (visible 12..17) as pixel art: '#' where the pixel
# differs from the cell's dominant colour, '.' otherwise.
def render_nt(rows):
    out = []
    for row in rows:
        # dominant colour per cell for this row band
        for y in range(8):
            line = ""
            for c in range(32):
                t = namemap[row * 32 + c]
                tb = tiles[t * 16:(t + 1) * 16]
                cy = (row * 8) // 16
                cx = c // 2
                p = cellpal(cy, cx)
                # dominant local colour in this 8x8 tile
                from collections import Counter
                cnt = Counter()
                for yy in range(8):
                    for xx in range(8):
                        b0 = (tb[yy] >> (7 - xx)) & 1
                        b1 = (tb[8 + yy] >> (7 - xx)) & 1
                        cnt[p[b0 + 2 * b1]] += 1
                bg = cnt.most_common(1)[0][0]
                for xx in range(8):
                    b0 = (tb[y] >> (7 - xx)) & 1
                    b1 = (tb[8 + y] >> (7 - xx)) & 1
                    line += "#" if p[b0 + 2 * b1] != bg else "."
            out.append(f"vis{row-1:2d} y{y} {line}")
        out.append("")
    return "\n".join(out)

print("=== EMITTED nametable, NT rows 13-18 (visible 12-17) ===")
print(render_nt(range(13, 19)))

# Compact block map: one char per cell, '#' if tile has >1 colour
print("=== block map (cell has foreground) ===")
for row in range(13, 19):
    line = ""
    for c in range(32):
        t = namemap[row * 32 + c]
        tb = tiles[t * 16:(t + 1) * 16]
        uniform = len(set(tb[0:8])) == 1 and len(set(tb[8:16])) == 1
        line += "." if uniform else "#"
    print(f"NT{row:2d} {line}")