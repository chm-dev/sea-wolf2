import re
src = open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\src\nes\gfx_display_title.c", encoding="utf-8").read()
m = re.search(r"gd_title_chr\[(\d+)\] = \{([^}]*)\}", src)
tiles = [int(x) for x in m.group(2).split(",")]
nm = re.search(r"gd_title_map\[960\] = \{([^}]*)\}", src)
namemap = [int(x) for x in nm.group(1).split(",")]
# nametable row 13 (visible 12) -> index 13*32+c
row = 13
for c in range(32):
    t = namemap[row*32 + c]
    tb = tiles[t*16:(t+1)*16]
    # render 8x8
    print(c, t, "".join(chr(35) if (tb[y] >> (7-x)) & 1 else "." for y in range(8) for x in range(8)).replace("", "")[:16])
