import re
src = open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\src\nes\gfx_display_title.c", encoding="utf-8").read()
m = re.search(r"gd_title_chr\[(\d+)\] = \{([^}]*)\}", src)
tiles = [int(x) for x in m.group(2).split(",")]
nm = re.search(r"gd_title_map\[960\] = \{([^}]*)\}", src)
namemap = [int(x) for x in nm.group(1).split(",")]
pals = re.search(r"gd_title_pal\[16\] = \{([^}]*)\}", src)
pal = [int(x) for x in pals.group(1).split(",")]
attr = re.search(r"gd_title_attr\[64\] = \{([^}]*)\}", src)
attrv = [int(x) for x in attr.group(1).split(",")]
def cellpal(cy, cx):
    ar, ac = cy//2, cx//2
    a = attrv[ar*8+ac]
    q = {0: a & 3, 1: (a >> 2) & 3, 2: (a >> 4) & 3, 3: (a >> 6) & 3}[(cy%2)*2 + (cx%2)]
    return pal[q*4:q*4+4]
for row in (13, 14, 15, 16):
    for y in range(8):
        line = ""
        for c in range(32):
            t = namemap[row*32+c]
            tb = tiles[t*16:(t+1)*16]
            cy = (row*8)//16
            cx = c//2
            p = cellpal(cy, cx)
            for x in range(8):
                b0 = (tb[y] >> (7-x)) & 1
                b1 = (tb[8+y] >> (7-x)) & 1
                idx = b0 + 2*b1
                line += "#" if p[idx] == 8 else " "
        print(f"{row*8+y:3d} {line}")
    print()
